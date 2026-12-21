"""Sincronização na rede: snapshot com backup, senha/HMAC e descoberta UDP."""
import base64
import io
import json
import socket
import threading
import time
import zipfile
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from relay import config, lan_sync
from relay.db.models import Project, get_session, init_db


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "workspaces")
    config.save_config({})
    ws = config.create_workspace("Maestro")
    config.set_active_workspace(ws["id"])
    db_path = config.get_workspace_db_path(ws["id"])
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)
    yield tmp_path, ws["id"], db_path
    m._engine = None
    m._SessionLocal = None


def _add_project(nome: str):
    s = get_session()
    try:
        p = Project(name=nome, key=nome[:4].upper())
        s.add(p)
        s.commit()
    finally:
        s.close()


def _projetos():
    s = get_session()
    try:
        return sorted(p.name for p in s.query(Project).all())
    finally:
        s.close()


def test_snapshot_inclui_maestro_e_exclui_segredos(env):
    tmp_path, ws_id, _ = env
    _add_project("Principal")
    pasta = config.WORKSPACES_DIR / ws_id
    (pasta / "settings.json").write_text(json.dumps({"reminders": {"enabled": True}}))
    (pasta / "day_closing.json").write_text(json.dumps({"date": "2026-12-21"}))
    (pasta / "ai.json").write_text(json.dumps({"api_key": "SEGREDO"}))
    (pasta / "recordings").mkdir()
    (pasta / "recordings" / "a.wav").write_bytes(b"RIFF")
    (pasta / "exports").mkdir()
    (pasta / "exports" / "x.pdf").write_bytes(b"%PDF")

    snap = lan_sync.build_snapshot(ws_id)
    assert snap["protocol"] == lan_sync.SYNC_PROTOCOL
    assert set(snap["files"]) == {"maestro.db", "settings.json", "day_closing.json"}
    assert "ai.json" not in snap["files"]
    assert "SEGREDO" not in json.dumps(snap)
    assert snap["workspace"]["id"] == ws_id


def test_apply_substitui_com_backup_e_reinicializa(env):
    tmp_path, ws_id, _ = env
    _add_project("Antes")
    snap = lan_sync.build_snapshot(ws_id)
    _add_project("Depois")
    assert _projetos() == ["Antes", "Depois"]

    resultado = lan_sync.apply_snapshot(
        {**snap, "instanceId": "peer-1", "sourceName": "Notebook"},
        ws_id=ws_id, peer_id="peer-1", peer_name="Notebook", direction="pull",
    )
    assert resultado["ok"] is True
    assert resultado["backup"].endswith(".zip")
    assert _projetos() == ["Antes"]  # espelho: voltou ao estado do snapshot

    backup = Path(lan_sync.backups_dir()) / resultado["backup"]
    assert backup.exists()
    with zipfile.ZipFile(backup) as z:
        assert "maestro.db" in z.namelist()
        assert z.read("maestro.db").startswith(b"SQLite format 3")

    # estado local registra o sync e o último "upstream"
    estado = json.loads((config.WORKSPACES_DIR / ws_id / "sync_state.json").read_text())
    assert estado["lastPeerId"] == "peer-1"
    assert estado["peers"]["peer-1"]["direction"] == "pull"
    assert lan_sync.local_status(ws_id)["lastSyncAt"]


def test_apply_rejeita_pacotes_invalidos(env):
    _, ws_id, _ = env
    with pytest.raises(ValueError, match="maestro.db"):
        lan_sync.apply_snapshot({"files": {"settings.json": base64.b64encode(b"{}").decode()}}, ws_id=ws_id)
    with pytest.raises(ValueError, match="não permitido"):
        lan_sync.apply_snapshot({"files": {"evil": base64.b64encode(b"x").decode()}}, ws_id=ws_id)
    with pytest.raises(ValueError, match="corrompido|inválido"):
        lan_sync.apply_snapshot({"files": {"maestro.db": base64.b64encode(b"nao e sqlite").decode()}}, ws_id=ws_id)


def test_sem_senha_nao_sincroniza(env):
    from relay.sync_server import sync_app

    assert lan_sync.has_password() is False
    info = lan_sync.sync_info()
    assert info["hasPassword"] is False and info["auth"] is None
    c = TestClient(sync_app)
    assert c.get("/sync/info").json()["hasPassword"] is False
    assert c.get("/sync/snapshot").status_code == 403
    ok, status, msg = lan_sync.verify_request("GET", "/sync/snapshot", {}, b"")
    assert not ok and status == 403 and "senha" in msg.lower()


def test_senha_hmac_assinatura_e_replay(env):
    from relay.sync_server import sync_app

    r = lan_sync.set_password("segredo123")
    assert r["hasPassword"] is True
    info = lan_sync.sync_info()
    assert info["hasPassword"] is True
    assert info["auth"]["salt"] and info["auth"]["iterations"] > 0
    assert "key" not in json.dumps(info)

    c = TestClient(sync_app)
    h = lan_sync.sign_headers("segredo123", info, "GET", "/sync/snapshot")
    r = c.get("/sync/snapshot", headers=h)
    assert r.status_code == 200 and "maestro.db" in r.json()["files"]
    # replay do mesmo nonce é recusado
    assert c.get("/sync/snapshot", headers=h).status_code == 401
    # senha errada é recusada
    h_errada = lan_sync.sign_headers("errada", info, "GET", "/sync/snapshot")
    assert c.get("/sync/snapshot", headers=h_errada).status_code == 401
    # timestamp expirado é recusado
    auth = info["auth"]
    key = lan_sync._derive_key("segredo123", auth["salt"], auth["iterations"])
    h_velho = lan_sync._sign_payload(key, "GET", "/sync/snapshot", ts=int(time.time()) - 1000)
    assert c.get("/sync/snapshot", headers=h_velho).status_code == 401
    # POST /sync/apply assinado funciona
    snap = lan_sync.build_snapshot()
    corpo = json.dumps(snap).encode()
    h_post = lan_sync.sign_headers("segredo123", info, "POST", "/sync/apply", corpo)
    r = c.post("/sync/apply", content=corpo, headers={**h_post, "Content-Type": "application/json"})
    assert r.status_code == 200 and r.json()["ok"] is True
    # remover senha volta a bloquear
    lan_sync.clear_password()
    assert c.get("/sync/snapshot").status_code == 403


def test_pull_e_push_pela_rede(env):
    tmp_path, ws_id, _ = env
    _add_project("Via Rede")
    lan_sync.set_password("abc12345")
    from relay.sync_server import sync_app

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    porta = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(sync_app, host="127.0.0.1", port=porta, log_level="error"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    try:
        limite = time.time() + 5
        while not server.started and time.time() < limite:
            time.sleep(0.05)
        peer = {"id": "self-peer", "ip": "127.0.0.1", "syncPort": porta, "name": "Peer"}
        res_pull = lan_sync.pull_from_peer(peer, "abc12345")
        assert res_pull["ok"] is True and res_pull["direction"] == "pull"
        assert res_pull["backup"].endswith(".zip")
        assert _projetos() == ["Via Rede"]
        with pytest.raises(lan_sync.SyncError):
            lan_sync.pull_from_peer(peer, "senhaerrada")

        _add_project("Enviado")
        res_push = lan_sync.push_to_peer(peer, "abc12345")
        assert res_push["ok"] is True and res_push["direction"] == "push"
        assert res_push["backup"].endswith(".zip")
        assert _projetos() == ["Enviado", "Via Rede"]
    finally:
        server.should_exit = True
        th.join(timeout=5)


def test_descoberta_registra_peer_e_expira(env):
    lan_sync._PEERS.clear()
    meu = lan_sync.instance_id()
    lan_sync.register_beacon({"relay_sync": 1, "instanceId": meu, "name": "eu"}, "10.0.0.1")
    assert lan_sync.peer_list() == []

    beacon = {
        "relay_sync": 1, "instanceId": "peer-2", "name": "Notebook",
        "syncPort": 9779, "hasPassword": True,
        "workspace": {"id": "gav", "name": "GAV"},
        "updatedAt": "2026-12-21T12:00:00Z", "lastSyncAt": None,
    }
    agora = time.time()
    lan_sync.register_beacon(beacon, "10.0.0.22", now=agora)
    peers = lan_sync.peer_list(now=agora + 1)
    assert len(peers) == 1
    p = peers[0]
    assert p["name"] == "Notebook" and p["ip"] == "10.0.0.22" and p["hasPassword"] is True
    assert p["workspaceName"] == "GAV"
    assert p["updatedAt"] == "2026-12-21T12:00:00Z"
    # último sync comigo aparece depois de registrar
    lan_sync._record_sync("peer-2", "Notebook", "push", "2026-12-21T12:05:00Z")
    p2 = next(x for x in lan_sync.peer_list(now=agora + 2) if x["id"] == "peer-2")
    assert p2["lastSyncWithMeAt"] and p2["lastSyncDirection"] == "push"
    # some depois do TTL sem beacon
    assert lan_sync.peer_list(now=agora + lan_sync.DISCOVERY_TTL_S + 5) == []


def test_api_local_status_senha_e_peers(env, monkeypatch):
    from relay.api.app import app

    c = TestClient(app)
    st = c.get("/api/sync/status").json()
    assert st["hasPassword"] is False
    assert st["workspace"]["id"] == env[1]
    assert c.put("/api/sync/password", json={"password": "123"}).status_code == 400
    st = c.put("/api/sync/password", json={"password": "segredo"}).json()
    assert st["hasPassword"] is True
    peers = c.get("/api/sync/peers").json()
    assert peers["peers"] == [] and peers["local"]["hasPassword"] is True

    lan_sync._PEERS.clear()
    lan_sync.register_beacon({
        "relay_sync": 1, "instanceId": "peer-x", "name": "Notebook",
        "syncPort": 9779, "hasPassword": True,
        "workspace": {"id": "w", "name": "W"}, "updatedAt": "2026-12-21T12:00:00Z",
    }, "10.0.0.9")
    peers = c.get("/api/sync/peers").json()["peers"]
    assert len(peers) == 1 and peers[0]["ip"] == "10.0.0.9"

    chamadas = []
    monkeypatch.setattr(lan_sync, "pull_from_peer", lambda peer, pwd: chamadas.append(("pull", peer["id"], pwd)) or {"ok": True, "direction": "pull"})
    monkeypatch.setattr(lan_sync, "push_to_peer", lambda peer, pwd: chamadas.append(("push", peer["id"], pwd)) or {"ok": True, "direction": "push"})
    assert c.post("/api/sync/pull", json={"peerId": "peer-x", "password": ""}).status_code == 400
    assert c.post("/api/sync/pull", json={"peerId": "nao-existe", "password": "x"}).status_code == 404
    assert c.post("/api/sync/pull", json={"peerId": "peer-x", "password": "segredo"}).json()["ok"] is True
    assert c.post("/api/sync/push", json={"peerId": "peer-x", "password": "segredo"}).json()["ok"] is True
    assert chamadas == [("pull", "peer-x", "segredo"), ("push", "peer-x", "segredo")]
    assert c.delete("/api/sync/password").json()["hasPassword"] is False


def test_descoberta_udp_responde_ao_discover(env):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    porta = sock.getsockname()[1]
    sock.close()
    lan_sync._DISCOVERY_STOP.clear()
    lan_sync.start_discovery(porta)
    try:
        cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        cliente.settimeout(3)
        # o listener pode demorar um instante para subir
        for _ in range(10):
            cliente.sendto(json.dumps({"relay_sync": 1, "discover": True}).encode(),
                           ("127.0.0.1", porta))
            try:
                data, _ = cliente.recvfrom(8192)
                break
            except socket.timeout:
                data = None
        assert data is not None
        beacon = json.loads(data)
        assert beacon["relay_sync"] == 1
        assert beacon["instanceId"] == lan_sync.instance_id()
        assert beacon["hasPassword"] in (True, False)
        cliente.close()
    finally:
        lan_sync._DISCOVERY_STOP.set()
        if lan_sync._DISCOVERY_THREAD:
            lan_sync._DISCOVERY_THREAD.join(timeout=3)
