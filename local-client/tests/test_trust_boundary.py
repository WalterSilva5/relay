"""Fronteira de confiança da API local (P0).

Trava as regressões de segurança:
- GET /api/settings nunca devolve api_key (só hasKey);
- PUT com api_key vazio mantém a chave guardada;
- CORS restrito a loopback (site externo não recebe ACAO);
- Origin/Sec-Fetch-Site externo bloqueado nas rotas sensíveis;
- /api/backup não expõe caminho absoluto e só serve nome seguro.
"""
import pytest
from fastapi.testclient import TestClient

from relay.api.app import app
from relay.db.models import init_db


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    import relay.db.models as m
    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)

    import relay.config as cfg
    monkeypatch.setattr(cfg, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.setattr(cfg, "_CONFIG_FILE", tmp_path / "config.json")
    (tmp_path / "backups").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("relay.api.app._backup_dir",
                        lambda: tmp_path / "backups")

    with TestClient(app) as c:
        yield c
    m._engine = None
    m._SessionLocal = None


def _provedores_com_chave():
    from relay import config
    config.save_ai_providers(
        [{"id": "p1", "name": "P1", "base_url": "http://x/v1",
          "api_key": "SEGREDO-123", "model": "m1"},
         {"id": "p2", "name": "P2", "base_url": "http://y/v1",
          "api_key": "", "model": "m2"}],
        active_id="p1",
    )


def test_settings_nunca_devolve_api_key(client):
    _provedores_com_chave()
    r = client.get("/api/settings")
    assert r.status_code == 200
    d = r.json()
    por_id = {p["id"]: p for p in d["aiProviders"]}
    assert por_id["p1"]["api_key"] == ""
    assert por_id["p1"]["hasKey"] is True
    assert por_id["p2"]["api_key"] == ""
    assert por_id["p2"]["hasKey"] is False
    assert "SEGREDO-123" not in r.text


def test_put_sem_chave_mantem_a_salva(client):
    from relay import config
    _provedores_com_chave()
    atual = client.get("/api/settings").json()

    # o frontend manda de volta o que recebeu (api_key="") → não apaga
    corpo = {"aiProviders": atual["aiProviders"], "activeProviderId": "p1"}
    r = client.put("/api/settings", json=corpo)
    assert r.status_code == 200
    assert config.list_ai_providers()[0]["api_key"] == "SEGREDO-123"
    assert r.json()["aiProviders"][0]["hasKey"] is True

    # chave nova grava de verdade
    corpo["aiProviders"][0]["api_key"] = "NOVA-456"
    r = client.put("/api/settings", json=corpo)
    assert r.status_code == 200
    assert config.list_ai_providers()[0]["api_key"] == "NOVA-456"


def test_cors_nao_libera_site_externo(client):
    # preflight de site externo: sem ACAO (nem "*")
    r = client.options(
        "/api/settings",
        headers={"Origin": "http://evil.com",
                 "Access-Control-Request-Method": "GET"},
    )
    assert r.headers.get("access-control-allow-origin") != "*"
    assert r.headers.get("access-control-allow-origin") not in (
        "http://evil.com", "*")

    # origem loopback passa no CORS
    r = client.options(
        "/api/settings",
        headers={"Origin": "http://127.0.0.1:9777",
                 "Access-Control-Request-Method": "GET"},
    )
    assert r.headers.get("access-control-allow-origin") == "http://127.0.0.1:9777"


def test_site_externo_bloqueado_nas_sensiveis(client):
    _provedores_com_chave()
    # Origin externo → 403 nas sensíveis
    assert client.get("/api/settings",
                      headers={"Origin": "http://evil.com"}).status_code == 403
    assert client.get("/api/backup",
                      headers={"Origin": "http://evil.com"}).status_code == 403
    assert client.get("/api/ai/usage",
                      headers={"Origin": "http://evil.com"}).status_code == 403
    # Sec-Fetch-Site cross-site → 403 mesmo sem Origin
    assert client.get("/api/settings",
                      headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    # Referer externo sem Origin → 403
    assert client.get("/api/settings",
                      headers={"Referer": "http://evil.com/pagina"}).status_code == 403
    # sem Origin (curl, agentes, TestClient) → passa
    assert client.get("/api/settings").status_code == 200
    # Origin "null" (WebView file://) → passa (fallback documentado)
    assert client.get("/api/settings",
                      headers={"Origin": "null"}).status_code == 200
    # esquema de shell embutido → passa (fallback documentado)
    assert client.get("/api/settings",
                      headers={"Origin": "tauri://localhost"}).status_code == 200
    # board/tasks continua aberto p/ agentes sem Origin
    assert client.get("/api/tasks").status_code == 200


def test_audio_externo_bloqueado(client, tmp_path):
    from relay.db.models import Recording, get_session
    f = tmp_path / "a.wav"
    f.write_bytes(b"RIFF")
    s = get_session()
    try:
        r = Recording(title="Aula", audio_path=str(f))
        s.add(r)
        s.commit()
        s.refresh(r)
        rid = r.id
    finally:
        s.close()
    assert client.get(f"/api/recordings/{rid}/audio").status_code == 200
    assert client.get(f"/api/recordings/{rid}/audio",
                      headers={"Origin": "http://evil.com"}).status_code == 403


def test_backup_sem_caminho_e_nome_estrito(client, tmp_path):
    r = client.post("/api/backup")
    assert r.status_code == 200
    d = r.json()
    assert len(d["backups"]) == 1
    assert "path" not in d["backups"][0]

    d = client.get("/api/backup").json()
    assert all("path" not in b for b in d["backups"])
    assert d["dir"]

    nome = d["backups"][0]["file"]
    assert client.get(f"/api/backup/{nome}").status_code == 200
    # fora do padrão ou fora da pasta: 404
    assert client.get("/api/backup/qualquer.txt").status_code == 404
    assert client.get("/api/backup/evil.sh").status_code == 404
    assert client.get("/api/backup/relay-x.db").status_code == 404
    assert client.get("/api/backup/..%2Ftest.db").status_code == 404
    assert client.get("/api/backup/relay-%2E%2E.db").status_code == 404
