import json
import shutil
from pathlib import Path

from relay.db.models import DATA_DIR

_CONFIG_FILE = DATA_DIR / "config.json"
WORKSPACES_DIR = DATA_DIR / "workspaces"


def load_config() -> dict:
    if _CONFIG_FILE.exists():
        try:
            return json.loads(_CONFIG_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_config(cfg: dict):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _CONFIG_FILE.write_text(json.dumps(cfg, indent=2))


# ---------------------------------------------------------------------------
# Projeto ativo (por workspace — os projetos vivem no banco do workspace)
# ---------------------------------------------------------------------------

def get_active_project_id():
    ws = get_active_workspace_id()
    pid = load_config().get("active_project_by_ws", {}).get(ws)
    try:
        return int(pid) if pid is not None else None
    except (TypeError, ValueError):
        return None


def set_active_project_id(project_id):
    cfg = load_config()
    by_ws = cfg.setdefault("active_project_by_ws", {})
    ws = get_active_workspace_id()
    if project_id is None:
        by_ws.pop(ws, None)
    else:
        by_ws[ws] = int(project_id)
    save_config(cfg)


# ---------------------------------------------------------------------------
# Coach proativo (dicas do agente ao longo do dia)
# ---------------------------------------------------------------------------

_COACH_DEFAULTS = {"enabled": True, "interval_min": 90}


def get_theme_name() -> str:
    """Tema salvo. Antes o tema não era persistido e voltava ao claro sempre."""
    nome = (load_config().get("settings", {}).get("theme") or "").strip()
    return nome or "light"


def set_theme_name(nome: str) -> None:
    cfg = load_config()
    cfg.setdefault("settings", {})["theme"] = nome
    save_config(cfg)


def get_coach_config() -> dict:
    cfg = load_config().get("settings", {}).get("coach", {})
    return {
        "enabled": bool(cfg.get("enabled", _COACH_DEFAULTS["enabled"])),
        "interval_min": int(cfg.get("interval_min", _COACH_DEFAULTS["interval_min"])),
    }


def set_coach_config(enabled: bool | None = None, interval_min: int | None = None):
    cfg = load_config()
    settings = cfg.setdefault("settings", {})
    coach = settings.setdefault("coach", {})
    if enabled is not None:
        coach["enabled"] = bool(enabled)
    if interval_min is not None:
        coach["interval_min"] = max(15, int(interval_min))  # nunca menos que 15 min
    save_config(cfg)


_MEETING_CONTEXT_DEFAULTS = {"cards": 12, "overdue": 8, "dailies": 5, "deliveries": 8}
_MEETING_CONTEXT_MAX = 50


def get_meeting_context_limits() -> dict:
    """Quantos itens do projeto entram no contexto da reunião."""
    cfg = load_config().get("settings", {}).get("meetings", {}).get("context", {})
    saida = dict(_MEETING_CONTEXT_DEFAULTS)
    for chave, padrao in _MEETING_CONTEXT_DEFAULTS.items():
        try:
            saida[chave] = max(1, min(_MEETING_CONTEXT_MAX, int(cfg.get(chave, padrao))))
        except (TypeError, ValueError):
            saida[chave] = padrao
    return saida


def set_meeting_context_limits(**valores) -> dict:
    cfg = load_config()
    ctx = cfg.setdefault("settings", {}).setdefault("meetings", {}).setdefault("context", {})
    for chave, valor in valores.items():
        if chave in _MEETING_CONTEXT_DEFAULTS and valor is not None:
            ctx[chave] = max(1, min(_MEETING_CONTEXT_MAX, int(valor)))
    save_config(cfg)
    return get_meeting_context_limits()


_CHAT_COMPACT_DEFAULTS = {"enabled": True, "interval_min": 30}


def get_chat_compact_config() -> dict:
    cfg = load_config().get("settings", {}).get("chat_compact", {})
    return {
        "enabled": bool(cfg.get("enabled", _CHAT_COMPACT_DEFAULTS["enabled"])),
        "interval_min": int(cfg.get("interval_min", _CHAT_COMPACT_DEFAULTS["interval_min"])),
    }


def set_chat_compact_config(enabled: bool | None = None, interval_min: int | None = None):
    cfg = load_config()
    settings = cfg.setdefault("settings", {})
    chat = settings.setdefault("chat_compact", {})
    if enabled is not None:
        chat["enabled"] = bool(enabled)
    if interval_min is not None:
        chat["interval_min"] = max(5, int(interval_min))
    save_config(cfg)


# ---------------------------------------------------------------------------
# Workspace helpers
# ---------------------------------------------------------------------------

def _ensure_workspaces():
    """Ensure workspaces dir and at least one workspace exist."""
    WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    ws_list = cfg.get("workspaces", [])

    if not ws_list:
        # First run or migration: create default workspace
        default_dir = WORKSPACES_DIR / "default"
        default_dir.mkdir(parents=True, exist_ok=True)

        # Migrate existing DB if present
        old_db = DATA_DIR / "maestro.db"
        new_db = default_dir / "maestro.db"
        if old_db.exists() and not new_db.exists():
            shutil.move(str(old_db), str(new_db))

        ws_list = [{"id": "default", "name": "Default", "icon": "A"}]
        cfg["workspaces"] = ws_list
        cfg["active_workspace"] = "default"
        save_config(cfg)

    return cfg


def list_workspaces() -> list[dict]:
    cfg = _ensure_workspaces()
    return cfg.get("workspaces", [])


def get_active_workspace_id() -> str:
    cfg = _ensure_workspaces()
    return cfg.get("active_workspace", "default")


def get_workspace_db_path(ws_id: str) -> str:
    ws_dir = WORKSPACES_DIR / ws_id
    ws_dir.mkdir(parents=True, exist_ok=True)
    return str(ws_dir / "maestro.db")


def set_active_workspace(ws_id: str):
    cfg = load_config()
    cfg["active_workspace"] = ws_id
    save_config(cfg)


def create_workspace(name: str, icon: str = "W", description: str = "", color: str = "") -> dict:
    cfg = _ensure_workspaces()
    ws_list = cfg.get("workspaces", [])

    # Generate ID from name
    ws_id = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")
    if not ws_id:
        ws_id = f"ws-{len(ws_list)}"
    # Ensure unique
    existing_ids = {w["id"] for w in ws_list}
    base_id = ws_id
    counter = 1
    while ws_id in existing_ids:
        ws_id = f"{base_id}-{counter}"
        counter += 1

    ws_dir = WORKSPACES_DIR / ws_id
    ws_dir.mkdir(parents=True, exist_ok=True)

    ws = {"id": ws_id, "name": name, "icon": icon, "description": description, "color": color}
    ws_list.append(ws)
    cfg["workspaces"] = ws_list
    save_config(cfg)
    return ws


def update_workspace(ws_id: str, *, name: str | None = None, icon: str | None = None,
                     description: str | None = None, color: str | None = None):
    cfg = load_config()
    for ws in cfg.get("workspaces", []):
        if ws["id"] == ws_id:
            if name is not None:
                ws["name"] = name
            if icon is not None:
                ws["icon"] = icon
            if description is not None:
                ws["description"] = description
            if color is not None:
                ws["color"] = color
            break
    save_config(cfg)


def rename_workspace(ws_id: str, new_name: str, new_icon: str | None = None):
    update_workspace(ws_id, name=new_name, icon=new_icon)


# ---------------------------------------------------------------------------
# Idioma da aplicação
# ---------------------------------------------------------------------------

def get_language() -> str:
    return load_config().get("language", "pt")


def set_language(code: str):
    cfg = load_config()
    cfg["language"] = code
    save_config(cfg)


# ---------------------------------------------------------------------------
# AI providers — POR WORKSPACE
# ---------------------------------------------------------------------------
# Cada workspace tem a sua própria configuração de IA (`<workspace>/ai.json`).
# Assim o workspace do trabalho pode usar a assinatura/API key da empresa e o
# pessoal a sua, sem que uma vaze para a outra (e sem "monitorar" a pessoal).
# Workspace novo NÃO herda a configuração global: nasce com os provedores
# padrão (sem chave), para nenhuma chave de outro workspace vazar.

def _workspace_ai_file(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    ws_dir = WORKSPACES_DIR / ws
    ws_dir.mkdir(parents=True, exist_ok=True)
    return ws_dir / "ai.json"


def _default_ai_payload() -> dict:
    """Semente de um workspace novo: provedores padrão, nenhuma chave.

    Não copia a config global (era assim que a chave do trabalho aparecia em
    workspace pessoal recém-criado). A configuração é explicitamente por
    workspace.
    """
    providers: list[dict] = []
    try:
        # import tardio: providers importa config (evita ciclo)
        from relay.ai.providers import merge_missing_defaults

        providers = merge_missing_defaults([])
    except Exception:  # noqa: BLE001
        pass
    for p in providers:
        # nunca carrega segredo de outro lugar
        p["api_key"] = ""
    active = providers[0]["id"] if providers else None
    return {"providers": providers, "active": active}


def _limpar_global_uma_vez() -> None:
    """Remove as chaves de IA da config global (agora tudo é por workspace).

    Sem isso, a config global continuaria guardando a chave do trabalho — e
    qualquer rotina que a lesse (ou um workspace antigo) poderia reexpor.
    """
    cfg = load_config()
    if "ai_providers" not in cfg and "active_ai_provider" not in cfg:
        return
    cfg.pop("ai_providers", None)
    cfg.pop("active_ai_provider", None)
    cfg.setdefault("settings", {})["ai_por_workspace"] = True
    save_config(cfg)


def _load_workspace_ai(ws_id: str | None = None) -> dict:
    arquivo = _workspace_ai_file(ws_id)
    if arquivo.exists():
        try:
            dados = json.loads(arquivo.read_text())
            if isinstance(dados, dict):
                dados.setdefault("providers", [])
                dados.setdefault("active", None)
                _limpar_global_uma_vez()
                return dados
        except (json.JSONDecodeError, OSError):
            pass
    dados = _default_ai_payload()
    try:
        arquivo.write_text(json.dumps(dados, indent=2))
        import os

        os.chmod(arquivo, 0o600)
    except OSError:
        pass
    _limpar_global_uma_vez()
    return dados


def _save_workspace_ai(dados: dict, ws_id: str | None = None) -> None:
    arquivo = _workspace_ai_file(ws_id)
    arquivo.write_text(json.dumps(dados, indent=2))
    try:
        # Contém chaves de API: só o dono lê/escreve.
        import os

        os.chmod(arquivo, 0o600)
    except OSError:
        pass


def list_ai_providers() -> list[dict]:
    return _load_workspace_ai().get("providers", [])


def get_active_ai_provider() -> dict | None:
    dados = _load_workspace_ai()
    active_id = dados.get("active")
    for p in dados.get("providers", []):
        if p.get("id") == active_id:
            return p
    providers = dados.get("providers", [])
    return providers[0] if providers else None


def _invalidate_ai_caches():
    """Descarta modelos/agentes em cache quando o provedor muda (import tardio
    para evitar dependência circular com o pacote ai)."""
    try:
        from relay.ai.providers import clear_model_cache
        clear_model_cache()
        from relay.ai.agent import clear_agent_cache
        clear_agent_cache()
    except Exception:  # noqa: BLE001
        pass


def save_ai_providers(providers: list[dict], active_id: str | None = None):
    dados = _load_workspace_ai()
    dados["providers"] = providers
    if active_id is not None:
        dados["active"] = active_id
    elif dados.get("active") not in {p.get("id") for p in providers}:
        dados["active"] = providers[0]["id"] if providers else None
    _save_workspace_ai(dados)
    _invalidate_ai_caches()


def set_active_ai_provider(provider_id: str):
    dados = _load_workspace_ai()
    dados["active"] = provider_id
    _save_workspace_ai(dados)
    _invalidate_ai_caches()


# ---------------------------------------------------------------------------
# Teto diário de tokens (evita surpresa na fatura e mostra controle)
# ---------------------------------------------------------------------------
# P2: por workspace (em `<workspace>/settings.json`), com migração do global.
# Leitura mantém compat: workspace → global → padrão.

def _workspace_settings_file(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    pasta = WORKSPACES_DIR / ws
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "settings.json"


def _load_workspace_settings(ws_id: str | None = None) -> dict:
    arquivo = _workspace_settings_file(ws_id)
    if arquivo.exists():
        try:
            dados = json.loads(arquivo.read_text())
            if isinstance(dados, dict):
                return dados
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _save_workspace_settings(dados: dict, ws_id: str | None = None) -> None:
    _workspace_settings_file(ws_id).write_text(
        json.dumps(dados, indent=2, ensure_ascii=False))


def _migrate_global_settings_once(ws_id: str | None = None) -> None:
    """Migra ai_budget/daily_routine do global para o workspace (uma vez).

    Só copia o que o workspace ainda não tem; nunca sobrescreve o workspace.
    Mantém o global intacto para leitura de fallback.
    """
    try:
        ws_dados = _load_workspace_settings(ws_id)
        global_cfg = load_config().get("settings", {}) or {}
        mudou = False
        for chave in ("ai_budget", "daily_routine"):
            if chave not in ws_dados and chave in global_cfg:
                ws_dados[chave] = global_cfg[chave]
                mudou = True
        if mudou:
            _save_workspace_settings(ws_dados, ws_id)
    except Exception:  # noqa: BLE001
        pass


def get_ai_budget(ws_id: str | None = None) -> dict:
    _migrate_global_settings_once(ws_id)
    ws = _load_workspace_settings(ws_id).get("ai_budget", {}) or {}
    if not ws:
        ws = load_config().get("settings", {}).get("ai_budget", {}) or {}
    return {
        "dailyTokens": max(0, int(ws.get("daily_tokens") or 0)),
        "warnPct": min(99, max(10, int(ws.get("warn_pct") or 80))),
    }


def set_ai_budget(daily_tokens: int | None = None, warn_pct: int | None = None,
                  ws_id: str | None = None) -> dict:
    atual = get_ai_budget(ws_id)
    novo = {
        "daily_tokens": max(0, int(daily_tokens)) if daily_tokens is not None else atual["dailyTokens"],
        "warn_pct": min(99, max(10, int(warn_pct))) if warn_pct is not None else atual["warnPct"],
    }
    dados = _load_workspace_settings(ws_id)
    dados["ai_budget"] = novo
    _save_workspace_settings(dados, ws_id)
    return get_ai_budget(ws_id)


def get_daily_routine_settings(ws_id: str | None = None) -> dict:
    """Rotina do dia por workspace (migra do global na primeira leitura)."""
    from relay.daily_routine import DEFAULTS, _valido_hhmm

    _migrate_global_settings_once(ws_id)
    cfg = _load_workspace_settings(ws_id).get("daily_routine", {}) or {}
    if not cfg:
        cfg = load_config().get("settings", {}).get("daily_routine", {}) or {}
    return {
        "enabled": bool(cfg.get("enabled", DEFAULTS["enabled"])),
        "reports": _valido_hhmm(cfg.get("reports"), DEFAULTS["reports"]),
        "pdf": _valido_hhmm(cfg.get("pdf"), DEFAULTS["pdf"]),
    }


def set_daily_routine_settings(enabled: bool | None = None,
                               reports: str | None = None,
                               pdf: str | None = None,
                               ws_id: str | None = None) -> dict:
    from relay.daily_routine import DEFAULTS, _valido_hhmm

    atual = get_daily_routine_settings(ws_id)
    novo = {
        "enabled": atual["enabled"] if enabled is None else bool(enabled),
        "reports": _valido_hhmm(reports, atual["reports"]) if reports is not None else atual["reports"],
        "pdf": _valido_hhmm(pdf, atual["pdf"]) if pdf is not None else atual["pdf"],
    }
    dados = _load_workspace_settings(ws_id)
    dados["daily_routine"] = novo
    _save_workspace_settings(dados, ws_id)
    return novo


def get_reminders_settings(ws_id: str | None = None) -> dict:
    """Lembretes por horário do workspace (padrões quando ainda não salvos)."""
    from relay.reminders import normalizar_config

    salvo = _load_workspace_settings(ws_id).get("reminders")
    return normalizar_config(salvo)


def set_reminders_settings(cfg: dict, ws_id: str | None = None) -> dict:
    from relay.reminders import normalizar_config

    novo = normalizar_config(cfg)
    dados = _load_workspace_settings(ws_id)
    dados["reminders"] = novo
    _save_workspace_settings(dados, ws_id)
    return novo


def delete_workspace(ws_id: str) -> bool:
    cfg = load_config()
    ws_list = cfg.get("workspaces", [])
    if len(ws_list) <= 1:
        return False
    cfg["workspaces"] = [w for w in ws_list if w["id"] != ws_id]
    if cfg.get("active_workspace") == ws_id:
        cfg["active_workspace"] = cfg["workspaces"][0]["id"]
    save_config(cfg)

    ws_dir = WORKSPACES_DIR / ws_id
    if ws_dir.exists():
        shutil.rmtree(ws_dir)
    return True
