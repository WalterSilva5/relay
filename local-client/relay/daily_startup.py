"""Rotina de início do dia: gera os relatórios do dia automaticamente.

Na primeira abertura do dia (ou ao trocar de workspace), o Relay:
1. gera o **resumo de ontem** de cada projeto (`daily_briefing`);
2. garante o **acompanhamento geral do dia** de cada projeto (`followup`).

Roda em thread separada para não atrasar a abertura da janela. O estado fica em
`<workspace>/daily_startup.json`, então reiniciar o app no mesmo dia não gasta
IA de novo (a menos que o usuário peça "gerar agora", que força).
"""
from __future__ import annotations

import json
import threading
from datetime import date, timedelta
from pathlib import Path

from relay.config import WORKSPACES_DIR, get_active_workspace_id

_LOCK = threading.Lock()
_thread: threading.Thread | None = None


def _state_file(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    pasta = WORKSPACES_DIR / ws
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "daily_startup.json"


def _hoje() -> str:
    return date.today().isoformat()


def _ontem() -> date:
    return date.today() - timedelta(days=1)


def _load_state(ws_id: str | None = None) -> dict:
    arquivo = _state_file(ws_id)
    if arquivo.exists():
        try:
            dados = json.loads(arquivo.read_text())
            if isinstance(dados, dict):
                return dados
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _save_state(dados: dict, ws_id: str | None = None) -> None:
    try:
        _state_file(ws_id).write_text(json.dumps(dados, ensure_ascii=False, indent=2))
    except OSError:
        pass


def status(ws_id: str | None = None) -> dict:
    """Estado da rotina de hoje (para a UI mostrar o que já foi gerado)."""
    dados = _load_state(ws_id)
    hoje = _hoje()
    rodou = dados.get("date") == hoje
    return {
        "workspace": ws_id or get_active_workspace_id(),
        "date": hoje,
        "ranToday": rodou,
        "at": dados.get("at") if rodou else None,
        "projects": dados.get("projects", {}) if rodou else {},
        "running": bool(_thread and _thread.is_alive()),
    }


def run(*, force: bool = False, ws_id: str | None = None) -> dict:
    """Executa a rotina para o workspace ativo. Idempotente no dia."""
    with _LOCK:
        estado = _load_state(ws_id)
        hoje = _hoje()
        if estado.get("date") == hoje and not force:
            return {"skipped": True, **status(ws_id)}

        from relay.db.models import Project, get_session

        sessao = get_session()
        resultados: dict = {}
        ontem = _ontem()
        try:
            projetos = sessao.query(Project).order_by(Project.id).all()
            for projeto in projetos:
                info = {"briefing": None, "followup": None, "errors": []}
                try:
                    from relay.daily_briefing import generate as gerar_briefing

                    b = gerar_briefing(sessao, projeto, ontem)
                    info["briefing"] = {"engine": b["engine"], "chars": len(b["summary"] or "")}
                except Exception as e:  # noqa: BLE001
                    info["errors"].append(f"briefing: {e}")
                try:
                    from relay.followup import get_followup

                    f = get_followup(sessao, projeto.id)
                    info["followup"] = {"engine": f.get("engine"), "chars": len(f.get("summary") or "")}
                except Exception as e:  # noqa: BLE001
                    info["errors"].append(f"followup: {e}")
                resultados[str(projeto.id)] = info
        finally:
            sessao.close()

        novo = {"date": hoje, "at": __import__("datetime").datetime.utcnow().isoformat(),
                "workspace": ws_id or get_active_workspace_id(), "projects": resultados}
        _save_state(novo, ws_id)
        return {"skipped": False, **status(ws_id)}


def start_async(*, force: bool = False, ws_id: str | None = None) -> dict:
    """Dispara a rotina em background (não bloqueia a abertura do app)."""
    global _thread
    if _thread and _thread.is_alive():
        return {"started": False, "reason": "já em andamento", **status(ws_id)}

    def alvo():
        try:
            run(force=force, ws_id=ws_id)
        except Exception:  # noqa: BLE001
            pass

    _thread = threading.Thread(target=alvo, daemon=True, name="relay-daily-startup")
    _thread.start()
    return {"started": True, **status(ws_id)}


def start_if_needed(*, delay: float = 4.0) -> dict:
    """Chamado nos entrypoints: espera o app abrir e roda uma vez por dia."""
    global _thread
    estado = status()
    if estado["ranToday"]:
        return {"started": False, "reason": "já rodou hoje", **estado}
    if _thread and _thread.is_alive():
        return {"started": False, "reason": "já em andamento", **estado}

    def alvo():
        import time

        time.sleep(max(0.0, delay))
        try:
            run()
        except Exception:  # noqa: BLE001
            pass

    _thread = threading.Thread(target=alvo, daemon=True, name="relay-daily-startup")
    _thread.start()
    return {"started": True, **estado}
