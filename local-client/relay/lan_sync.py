"""Sincronização do maestro (workspace) entre computadores da mesma rede.

Modelo escolhido: **espelho com backup automático**. Cada PC pode fornecer ou
receber o snapshot do workspace ativo; o destino substitui seus dados pelo
snapshot recebido depois de gravar um backup .zip do estado anterior. Não há
merge de edições simultâneas — é replicação de snapshot, bidirecional, de
qualquer um para qualquer um.

Segurança:
- o computador que fornece/fornece destino precisa ter uma senha de
  sincronização definida localmente (`sync.json`, chmod 600); sem senha os
  endpoints protegidos recusam qualquer sincronização;
- a requisição é assinada com HMAC-SHA256 usando uma chave derivada da senha
  (PBKDF2) e as informações públicas de `GET /sync/info`; nada de senha em
  texto claro na rede;
- timestamp (tolerância 5 min) + nonce impedem replay simples.

Descoberta:
- beacons UDP em broadcast (porta 45879) anunciam o Relay, o workspace ativo,
  se há senha e quando os dados foram atualizados por último; os peers são
  expirados se sumirem por 30s.

O pacote sincronizado inclui `maestro.db` (via backup consistente do SQLite)
e os arquivos de configuração/estado do workspace, excluindo credenciais de IA
(`ai.json`), gravações/áudio, exports e metadados locais (`sync_state.json`).

O servidor de sync roda numa porta separada (9779, bound 0.0.0.0) com um app
FastAPI que só expõe /sync/*; a API local continua restrita ao loopback.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from relay import config
from relay.config import get_active_workspace_id

SYNC_PROTOCOL = 1
SYNC_PORT = int(os.environ.get("RELAY_SYNC_PORT", "9779"))
DISCOVERY_PORT = int(os.environ.get("RELAY_SYNC_DISCOVERY_PORT", "45879"))
DISCOVERY_INTERVAL_S = 5.0
DISCOVERY_TTL_S = 30.0
PBKDF2_ITER = 120_000
MAX_FILE_BYTES = 250 * 1024 * 1024
MAX_TOTAL_BYTES = 400 * 1024 * 1024
TS_TOLERANCE_S = 300

# Arquivos que formam o "workspace inteiro sem segredos".
SYNC_FILES = (
    "maestro.db",
    "settings.json",
    "day_closing.json",
    "day_closing_history.json",
    "daily_routine.json",
    "daily_startup.json",
    "reminders_state.json",
)
_EXCLUDED_DIRS = ("recordings", "exports")
_EXCLUDED_FILES = ("ai.json", "sync_state.json")

_LOCK = threading.RLock()
_NONCES: dict[str, float] = {}
_NONCES_LOCK = threading.Lock()
_PEERS: dict[str, dict] = {}
_PEERS_LOCK = threading.Lock()
_DISCOVERY_THREAD: threading.Thread | None = None
_DISCOVERY_STOP = threading.Event()
_SERVER_THREAD: threading.Thread | None = None


class SyncError(Exception):
    """Erro de sincronização com mensagem amigável para a UI."""


def _now_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time(), timezone.utc).isoformat().replace("+00:00", "Z")


def _data_dir() -> Path:
    # Diretório dos dados globais (~/.relay); acompanha _CONFIG_FILE em testes.
    return Path(config._CONFIG_FILE).parent


def _sync_config_file() -> Path:
    return _data_dir() / "sync.json"


def _backup_dir() -> Path:
    return _data_dir() / "sync-backups"


def _ws_dir(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    pasta = config.WORKSPACES_DIR / ws
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _sync_state_file(ws_id: str | None = None) -> Path:
    return _ws_dir(ws_id) / "sync_state.json"


def _load_sync_config() -> dict:
    arquivo = _sync_config_file()
    dados = {}
    if arquivo.exists():
        try:
            dados = json.loads(arquivo.read_text())
            if not isinstance(dados, dict):
                dados = {}
        except (json.JSONDecodeError, OSError):
            dados = {}
    if not dados.get("instanceId"):
        dados["instanceId"] = uuid.uuid4().hex
        _save_sync_config(dados)
    return dados


def _save_sync_config(dados: dict) -> None:
    arquivo = _sync_config_file()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2))
    try:
        os.chmod(arquivo, 0o600)
    except OSError:
        pass


def instance_id() -> str:
    return _load_sync_config()["instanceId"]


def instance_name() -> str:
    return socket.gethostname() or "Relay"


# ---------------------------------------------------------------------------
# Senha e assinatura das requisições
# ---------------------------------------------------------------------------


def _derive_key(password: str, salt_hex: str, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256", str(password).encode("utf-8"),
        bytes.fromhex(salt_hex), int(iterations),
    )


def has_password() -> bool:
    return bool(_load_sync_config().get("key"))


def set_password(password: str) -> dict:
    pwd = str(password or "")
    if len(pwd) < 4:
        raise ValueError("A senha de sincronização deve ter pelo menos 4 caracteres")
    salt = secrets.token_bytes(16).hex()
    key = _derive_key(pwd, salt, PBKDF2_ITER)
    cfg = _load_sync_config()
    cfg.update({
        "salt": salt,
        "iterations": PBKDF2_ITER,
        "key": key.hex(),
        "passwordSetAt": _now_iso(),
    })
    _save_sync_config(cfg)
    return local_status()


def clear_password() -> dict:
    cfg = _load_sync_config()
    for chave in ("salt", "iterations", "key", "passwordSetAt"):
        cfg.pop(chave, None)
    _save_sync_config(cfg)
    return local_status()


def auth_public() -> dict | None:
    cfg = _load_sync_config()
    if not cfg.get("key"):
        return None
    return {
        "algo": "pbkdf2-sha256+hmac-sha256",
        "salt": cfg.get("salt"),
        "iterations": int(cfg.get("iterations") or PBKDF2_ITER),
    }


def _sign_payload(key: bytes, method: str, path: str, body: bytes = b"",
                  ts: int | None = None, nonce: str | None = None) -> dict:
    ts_txt = str(int(ts if ts is not None else time.time()))
    nonce = nonce or secrets.token_hex(12)
    body_hash = hashlib.sha256(body or b"").hexdigest()
    msg = f"{method.upper()}\n{path}\n{ts_txt}\n{nonce}\n{body_hash}".encode("utf-8")
    assinatura = hmac.new(key, msg, hashlib.sha256).hexdigest()
    return {
        "X-Relay-Sync-Ts": ts_txt,
        "X-Relay-Sync-Nonce": nonce,
        "X-Relay-Sync-Signature": assinatura,
    }


def sign_headers(password: str, info: dict, method: str, path: str,
                 body: bytes = b"") -> dict:
    auth = info.get("auth") or {}
    salt = auth.get("salt")
    iterations = int(auth.get("iterations") or PBKDF2_ITER)
    if not salt:
        raise SyncError("Computador remoto não tem senha de sincronização configurada.")
    key = _derive_key(password, salt, iterations)
    return _sign_payload(key, method, path, body)


def _header(headers, nome: str) -> str:
    alvo = nome.lower()
    for k, v in (headers or {}).items():
        if str(k).lower() == alvo:
            return str(v or "")
    return ""


def verify_request(method: str, path: str, headers, body: bytes = b"",
                   now: float | None = None) -> tuple[bool, int, str]:
    """Verifica a assinatura HMAC de uma requisição recebida no sync server."""
    cfg = _load_sync_config()
    key_hex = cfg.get("key")
    if not key_hex:
        return False, 403, "Senha de sincronização não definida neste computador"
    try:
        key = bytes.fromhex(key_hex)
    except ValueError:
        return False, 403, "Senha de sincronização inválida"
    ts_txt = _header(headers, "X-Relay-Sync-Ts")
    nonce = _header(headers, "X-Relay-Sync-Nonce")
    assinatura = _header(headers, "X-Relay-Sync-Signature")
    if not ts_txt or not nonce or not assinatura:
        return False, 401, "Requisição de sincronização sem assinatura"
    try:
        ts = int(ts_txt)
    except ValueError:
        return False, 401, "Timestamp inválido"
    agora = time.time() if now is None else now
    if abs(agora - ts) > TS_TOLERANCE_S:
        return False, 401, "Requisição de sincronização expirada"
    esperado = _sign_payload(key, method, path, body, ts=ts, nonce=nonce)
    if not hmac.compare_digest(assinatura, esperado["X-Relay-Sync-Signature"]):
        return False, 401, "Senha de sincronização incorreta"
    with _NONCES_LOCK:
        # limpa nonces antigos
        for n, t in list(_NONCES.items()):
            if agora - t > TS_TOLERANCE_S * 2:
                _NONCES.pop(n, None)
        if nonce in _NONCES:
            return False, 401, "Requisição de sincronização repetida"
        _NONCES[nonce] = agora
    return True, 200, "ok"


# ---------------------------------------------------------------------------
# Estado local de sincronização
# ---------------------------------------------------------------------------


def _sync_state(ws_id: str | None = None) -> dict:
    arquivo = _sync_state_file(ws_id)
    if arquivo.exists():
        try:
            dados = json.loads(arquivo.read_text())
            if isinstance(dados, dict):
                return dados
        except (json.JSONDecodeError, OSError):
            pass
    return {"peers": {}}


def _record_sync(peer_id: str, peer_name: str, direction: str,
                 peer_updated_at: str | None = None,
                 ws_id: str | None = None) -> dict:
    estado = _sync_state(ws_id)
    agora = _now_iso()
    estado["lastSyncAt"] = agora
    estado["lastPeerId"] = peer_id
    estado["lastPeerName"] = peer_name
    estado["lastDirection"] = direction
    peers = estado.setdefault("peers", {})
    peers[peer_id] = {
        "name": peer_name,
        "lastSyncAt": agora,
        "direction": direction,
        "peerUpdatedAt": peer_updated_at,
    }
    try:
        _sync_state_file(ws_id).write_text(json.dumps(estado, ensure_ascii=False, indent=2))
    except OSError:
        pass
    return estado


def _ws_name(ws_id: str) -> str:
    try:
        for w in config.list_workspaces():
            if w.get("id") == ws_id:
                return w.get("name") or ws_id
    except Exception:  # noqa: BLE001
        pass
    return ws_id


def workspace_updated_at(ws_id: str | None = None) -> str | None:
    """Último instante em que algum arquivo sincronizado do workspace mudou."""
    pasta = _ws_dir(ws_id)
    mtimes = []
    for nome in SYNC_FILES:
        p = pasta / nome
        try:
            if p.is_file():
                mtimes.append(p.stat().st_mtime)
        except OSError:
            pass
    return _now_iso(max(mtimes)) if mtimes else None


def workspace_info(ws_id: str | None = None) -> dict:
    ws = ws_id or get_active_workspace_id()
    return {"id": ws, "name": _ws_name(ws), "updatedAt": workspace_updated_at(ws)}


def _last_sync_summary(ws_id: str | None = None) -> dict:
    estado = _sync_state(ws_id)
    return {
        "lastSyncAt": estado.get("lastSyncAt"),
        "lastPeerId": estado.get("lastPeerId"),
        "lastPeerName": estado.get("lastPeerName"),
        "lastDirection": estado.get("lastDirection"),
    }


def local_status(ws_id: str | None = None) -> dict:
    cfg = _load_sync_config()
    return {
        "instanceId": cfg["instanceId"],
        "name": instance_name(),
        "hasPassword": bool(cfg.get("key")),
        "passwordSetAt": cfg.get("passwordSetAt"),
        "syncPort": SYNC_PORT,
        "discoveryPort": DISCOVERY_PORT,
        "workspace": workspace_info(ws_id),
        "updatedAt": workspace_updated_at(ws_id),
        **_last_sync_summary(ws_id),
    }


def sync_info() -> dict:
    """Metadados públicos do sync server (sem segredos)."""
    cfg = _load_sync_config()
    ws = workspace_info()
    return {
        "protocol": SYNC_PROTOCOL,
        "instanceId": cfg["instanceId"],
        "name": instance_name(),
        "syncPort": SYNC_PORT,
        "hasPassword": bool(cfg.get("key")),
        "auth": auth_public(),
        "workspace": ws,
        "updatedAt": ws.get("updatedAt"),
        "lastSyncAt": _sync_state().get("lastSyncAt"),
    }


# ---------------------------------------------------------------------------
# Snapshot / aplicação (espelho com backup)
# ---------------------------------------------------------------------------


def _db_bytes_consistent(db_path: Path) -> bytes:
    """Cópia consistente do SQLite (inclui WAL) via API de backup."""
    fd, tmp = tempfile.mkstemp(suffix=".db", prefix="relay-sync-")
    os.close(fd)
    try:
        src = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=15)
        try:
            dst = sqlite3.connect(tmp)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        return Path(tmp).read_bytes()
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def build_snapshot(ws_id: str | None = None) -> dict:
    """Monta o pacote do workspace ativo (banco + configs, sem segredos)."""
    with _LOCK:
        pasta = _ws_dir(ws_id)
        arquivos: dict[str, str] = {}
        db = pasta / "maestro.db"
        if db.is_file():
            arquivos["maestro.db"] = base64.b64encode(_db_bytes_consistent(db)).decode()
        for nome in SYNC_FILES:
            if nome == "maestro.db":
                continue
            p = pasta / nome
            if p.is_file():
                try:
                    if p.stat().st_size <= MAX_FILE_BYTES:
                        arquivos[nome] = base64.b64encode(p.read_bytes()).decode()
                except OSError:
                    pass
        return {
            "protocol": SYNC_PROTOCOL,
            "instanceId": instance_id(),
            "sourceName": instance_name(),
            "workspace": workspace_info(ws_id),
            "createdAt": _now_iso(),
            "updatedAt": workspace_updated_at(ws_id),
            "files": arquivos,
        }


def _validate_db(raw: bytes) -> None:
    fd, tmp = tempfile.mkstemp(suffix=".db", prefix="relay-sync-check-")
    os.close(fd)
    try:
        Path(tmp).write_bytes(raw)
        con = sqlite3.connect(tmp)
        try:
            integridade = con.execute("PRAGMA integrity_check").fetchone()
            if not integridade or str(integridade[0]).lower() != "ok":
                raise ValueError("Banco recebido está corrompido")
            tabelas = {
                r[0] for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if not {"projects", "todos", "tasks"} <= tabelas:
                raise ValueError("Banco recebido não parece ser um maestro do Relay")
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        raise ValueError(f"Banco recebido inválido: {e}")
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _backup_workspace(ws_id: str | None = None) -> str:
    """Zip do estado atual do workspace antes de sobrescrever. Devolve o nome."""
    pasta = _ws_dir(ws_id)
    destino_dir = _backup_dir()
    destino_dir.mkdir(parents=True, exist_ok=True)
    ws = ws_id or get_active_workspace_id()
    base = re.sub(r"[^a-zA-Z0-9_-]+", "-", ws)[:40] or "workspace"
    agora = datetime.now().strftime("%Y%m%d-%H%M%S")
    nome = f"{base}-{agora}.zip"
    caminho = destino_dir / nome
    n = 2
    while caminho.exists():
        nome = f"{base}-{agora}-{n}.zip"
        caminho = destino_dir / nome
        n += 1
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        db = pasta / "maestro.db"
        if db.is_file():
            z.writestr("maestro.db", _db_bytes_consistent(db))
        for arquivo in SYNC_FILES:
            if arquivo == "maestro.db":
                continue
            p = pasta / arquivo
            if p.is_file():
                z.write(p, arquivo)
    return nome


def backups_dir() -> Path:
    return _backup_dir()


def apply_snapshot(payload: dict, ws_id: str | None = None,
                   peer_id: str | None = None, peer_name: str | None = None,
                   direction: str = "apply") -> dict:
    """Substitui o workspace local pelo snapshot, com backup automático."""
    if not isinstance(payload, dict):
        raise ValueError("Pacote de sincronização inválido")
    arquivos = payload.get("files")
    if not isinstance(arquivos, dict):
        raise ValueError("Pacote de sincronização sem maestro.db")
    desconhecidos = [n for n in arquivos if n not in SYNC_FILES]
    if desconhecidos:
        raise ValueError(f"Arquivo não permitido no pacote: {desconhecidos[0]}")
    if "maestro.db" not in arquivos:
        raise ValueError("Pacote de sincronização sem maestro.db")

    decodificados: dict[str, bytes] = {}
    total = 0
    for nome, b64 in arquivos.items():
        try:
            bruto = base64.b64decode(str(b64), validate=True)
        except Exception:
            raise ValueError(f"Arquivo corrompido no pacote: {nome}")
        if len(bruto) > MAX_FILE_BYTES:
            raise ValueError(f"Arquivo grande demais: {nome}")
        total += len(bruto)
        if total > MAX_TOTAL_BYTES:
            raise ValueError("Pacote de sincronização grande demais")
        decodificados[nome] = bruto
    _validate_db(decodificados["maestro.db"])

    with _LOCK:
        backup = _backup_workspace(ws_id)
        pasta = _ws_dir(ws_id)

        # Fecha o engine atual antes de trocar o arquivo do banco.
        import relay.db.models as m

        if m._engine is not None:
            try:
                m._engine.dispose()
            except Exception:  # noqa: BLE001
                pass
        m._engine = None
        m._SessionLocal = None

        for nome in SYNC_FILES:
            p = pasta / nome
            if nome in decodificados:
                tmp = pasta / f".{nome}.sync-tmp"
                tmp.write_bytes(decodificados[nome])
                os.replace(tmp, p)
            elif p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        for sufixo in ("-wal", "-shm"):
            p = pasta / f"maestro.db{sufixo}"
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

        # Reinicializa o banco novo no processo atual.
        from relay.db.models import switch_db

        switch_db(str(pasta / "maestro.db"))

        origem_id = str(payload.get("instanceId") or peer_id or "desconhecido")
        origem_nome = str(payload.get("sourceName") or peer_name or "Outro computador")
        _record_sync(
            origem_id, origem_nome, direction,
            payload.get("updatedAt") or workspace_updated_at(ws_id), ws_id,
        )
        return {
            "ok": True,
            "direction": direction,
            "peer": {"id": origem_id, "name": origem_nome},
            "backup": backup,
            "files": sorted(decodificados.keys()),
            "workspace": workspace_info(ws_id),
            "updatedAt": workspace_updated_at(ws_id),
            "syncedAt": _now_iso(),
        }


# ---------------------------------------------------------------------------
# Cliente HTTP para outros computadores
# ---------------------------------------------------------------------------


def _http_json(url: str, method: str = "GET", body: bytes | None = None,
               headers: dict | None = None, timeout: float = 30.0) -> dict:
    cabecalhos = {"Accept": "application/json"}
    if body is not None:
        cabecalhos["Content-Type"] = "application/json"
    cabecalhos.update(headers or {})
    req = urllib.request.Request(url, data=body, method=method, headers=cabecalhos)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read().decode("utf-8")
            return json.loads(data) if data else {}
    except urllib.error.HTTPError as e:
        detalhe = ""
        try:
            detalhe = json.loads(e.read().decode("utf-8")).get("detail", "")
        except Exception:  # noqa: BLE001
            pass
        if e.code == 403 and not detalhe:
            detalhe = "sem senha de sincronização definida"
        raise SyncError(detalhe or f"Erro HTTP {e.code} no computador remoto")
    except Exception as e:  # noqa: BLE001
        raise SyncError(f"Não foi possível conectar ao computador remoto: {e}")


def _peer_url(peer: dict, path: str) -> str:
    ip = str(peer.get("ip") or "").strip()
    porta = int(peer.get("syncPort") or SYNC_PORT)
    if not ip:
        raise SyncError("Computador sem endereço na rede")
    return f"http://{ip}:{porta}{path}"


def fetch_peer_info(ip: str, port: int = SYNC_PORT, timeout: float = 5.0) -> dict:
    return _http_json(f"http://{ip}:{int(port)}/sync/info", timeout=timeout)


def _peer_meta(peer: dict) -> tuple[str, str]:
    return (str(peer.get("id") or peer.get("instanceId") or peer.get("ip") or "peer"),
            str(peer.get("name") or peer.get("ip") or "Outro computador"))


def pull_from_peer(peer: dict, password: str) -> dict:
    """Puxa o snapshot do peer e aplica no workspace local (com backup)."""
    ip = peer.get("ip")
    porta = int(peer.get("syncPort") or SYNC_PORT)
    info = fetch_peer_info(ip, porta)
    if info.get("protocol") != SYNC_PROTOCOL:
        raise SyncError("Versão de protocolo de sincronização incompatível")
    if not info.get("hasPassword"):
        raise SyncError("Este computador não definiu senha de sincronização — não pode ser sincronizado.")
    headers = sign_headers(password, info, "GET", "/sync/snapshot")
    pacote = _http_json(f"http://{ip}:{porta}/sync/snapshot", headers=headers, timeout=120)
    if pacote.get("protocol") != SYNC_PROTOCOL:
        raise SyncError("Pacote de sincronização incompatível")
    resultado = apply_snapshot(
        pacote, direction="pull",
        peer_id=info.get("instanceId"), peer_name=info.get("name"),
    )
    return {**resultado, "peer": {"id": info.get("instanceId"), "name": info.get("name"),
                                  "ip": ip, "syncPort": porta}}


def push_to_peer(peer: dict, password: str) -> dict:
    """Envia o snapshot local para o peer; ele substitui com backup."""
    ip = peer.get("ip")
    porta = int(peer.get("syncPort") or SYNC_PORT)
    info = fetch_peer_info(ip, porta)
    if info.get("protocol") != SYNC_PROTOCOL:
        raise SyncError("Versão de protocolo de sincronização incompatível")
    if not info.get("hasPassword"):
        raise SyncError("Este computador não definiu senha de sincronização — não pode ser sincronizado.")
    pacote = build_snapshot()
    corpo = json.dumps(pacote).encode("utf-8")
    headers = sign_headers(password, info, "POST", "/sync/apply", corpo)
    resultado = _http_json(f"http://{ip}:{porta}/sync/apply", method="POST",
                           body=corpo, headers=headers, timeout=120)
    pid, pnome = _peer_meta({"id": info.get("instanceId"), "name": info.get("name"), "ip": ip})
    _record_sync(pid, pnome, "push", resultado.get("updatedAt"))
    return {**resultado, "direction": "push",
            "peer": {"id": pid, "name": pnome, "ip": ip, "syncPort": porta}}


# ---------------------------------------------------------------------------
# Descoberta na rede (UDP broadcast)
# ---------------------------------------------------------------------------


def _beacon_payload(discover: bool = False) -> dict:
    cfg = _load_sync_config()
    ws = workspace_info()
    base = {
        "relay_sync": SYNC_PROTOCOL,
        "instanceId": cfg["instanceId"],
        "name": instance_name(),
        "syncPort": SYNC_PORT,
        "hasPassword": bool(cfg.get("key")),
        "workspace": ws,
        "updatedAt": ws.get("updatedAt"),
        "lastSyncAt": _sync_state().get("lastSyncAt"),
    }
    if discover:
        base["discover"] = True
    return base


def register_beacon(payload: dict, ip: str, now: float | None = None) -> dict | None:
    """Registra/atualiza um peer a partir de um beacon recebido."""
    if not isinstance(payload, dict) or payload.get("relay_sync") != SYNC_PROTOCOL:
        return None
    pid = str(payload.get("instanceId") or "")
    if not pid or pid == instance_id():
        return None
    ts = now if now is not None else time.time()
    ws = payload.get("workspace") or {}
    peer = {
        "id": pid,
        "name": str(payload.get("name") or ip),
        "ip": ip,
        "syncPort": int(payload.get("syncPort") or SYNC_PORT),
        "hasPassword": bool(payload.get("hasPassword")),
        "workspaceId": ws.get("id"),
        "workspaceName": ws.get("name"),
        "updatedAt": payload.get("updatedAt") or ws.get("updatedAt"),
        "lastSyncAt": payload.get("lastSyncAt"),
        "lastSeenAt": _now_iso(ts),
        "_seenTs": ts,
    }
    with _PEERS_LOCK:
        _PEERS[pid] = peer
    return peer


def _prune_peers(now: float | None = None) -> None:
    ts = now if now is not None else time.time()
    with _PEERS_LOCK:
        for pid, peer in list(_PEERS.items()):
            if ts - float(peer.get("_seenTs") or 0) > DISCOVERY_TTL_S:
                _PEERS.pop(pid, None)


def peer_list(now: float | None = None) -> list[dict]:
    _prune_peers(now)
    estado = _sync_state()
    sync_peers = estado.get("peers") or {}
    with _PEERS_LOCK:
        base = [dict(p) for p in _PEERS.values()]
    saida = []
    for p in base:
        p.pop("_seenTs", None)
        local = sync_peers.get(p["id"]) or {}
        p["lastSyncAt"] = local.get("lastSyncAt") or p.get("lastSyncAt")
        p["lastSyncDirection"] = local.get("direction")
        p["lastSyncWithMeAt"] = local.get("lastSyncAt")
        saida.append(p)
    saida.sort(key=lambda x: (x.get("name") or "").lower())
    return saida


def _send_beacon(sock: socket.socket, addr: tuple[str, int], discover: bool = False) -> None:
    try:
        sock.sendto(json.dumps(_beacon_payload(discover=discover)).encode("utf-8"), addr)
    except OSError:
        pass


def _discovery_loop(port: int) -> None:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except OSError:
            pass
        sock.bind(("0.0.0.0", port))
        sock.settimeout(1.0)
    except OSError:
        return
    ultimo = 0.0
    try:
        while not _DISCOVERY_STOP.is_set():
            agora = time.monotonic()
            if agora - ultimo >= DISCOVERY_INTERVAL_S:
                _send_beacon(sock, ("255.255.255.255", port), discover=agora < 1)
                with _PEERS_LOCK:
                    ips = {p.get("ip") for p in _PEERS.values() if p.get("ip")}
                for ip in ips:
                    _send_beacon(sock, (ip, port))
                ultimo = agora
            try:
                data, addr = sock.recvfrom(8192)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                payload = json.loads(data.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if not isinstance(payload, dict) or payload.get("relay_sync") != SYNC_PROTOCOL:
                continue
            if payload.get("instanceId") == instance_id():
                continue
            if payload.get("discover"):
                _send_beacon(sock, addr)
                continue
            register_beacon(payload, addr[0])
    finally:
        try:
            sock.close()
        except OSError:
            pass


def start_discovery(port: int | None = None) -> None:
    global _DISCOVERY_THREAD
    if _DISCOVERY_THREAD and _DISCOVERY_THREAD.is_alive():
        return
    p = int(port or DISCOVERY_PORT)
    _DISCOVERY_STOP.clear()
    _DISCOVERY_THREAD = threading.Thread(
        target=_discovery_loop, args=(p,), daemon=True, name="relay-sync-discovery",
    )
    _DISCOVERY_THREAD.start()


def start_sync_server(port: int | None = None) -> None:
    global _SERVER_THREAD
    if _SERVER_THREAD and _SERVER_THREAD.is_alive():
        return
    p = int(port or SYNC_PORT)

    def loop():
        try:
            import uvicorn

            from relay.sync_server import sync_app

            uvicorn.run(sync_app, host="0.0.0.0", port=p,
                        log_level="warning", access_log=False)
        except Exception:  # noqa: BLE001
            pass

    _SERVER_THREAD = threading.Thread(target=loop, daemon=True, name="relay-sync-server")
    _SERVER_THREAD.start()


def start_sync_services() -> None:
    """Sobe o servidor de sync (0.0.0.0:9779) e a descoberta UDP."""
    if os.environ.get("RELAY_SYNC_DISABLED") == "1":
        return
    try:
        start_sync_server()
        start_discovery()
    except Exception:  # noqa: BLE001
        pass
