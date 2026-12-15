"""Agendador da rotina do dia: relatórios e PDF em horários fixos.

Configuração (Configurações → Rotina do dia): liga/desliga e horários de
"reports" (resumo de ontem + acompanhamento) e "pdf" (PDF de métricas de cada
projeto na home). O estado fica em `<workspace>/daily_routine.json`, então
reiniciar o app não repete o que já rodou no dia.

Roda numa thread do processo (o app precisa estar aberto). Cada ação produz um
artefato — é o que torna o uso de IA visível e auditável: não há chamada sem
destino.
"""
from __future__ import annotations

import json
import threading
from datetime import date, datetime
from pathlib import Path

from relay import config
from relay.config import get_active_workspace_id, load_config, save_config

DEFAULTS = {"enabled": True, "reports": "08:15", "pdf": "16:45"}
_LOCK = threading.Lock()
_thread: threading.Thread | None = None
_EM_ACAO = False
_HHMM = None


def _valido_hhmm(valor: str, padrao: str) -> str:
    global _HHMM
    if _HHMM is None:
        import re

        _HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
    return valor if _HHMM.match((valor or "").strip()) else padrao


def get_config(ws_id: str | None = None) -> dict:
    """Config da rotina (P2: por workspace, com migração do global)."""
    try:
        from relay.config import get_daily_routine_settings

        return get_daily_routine_settings(ws_id)
    except Exception:  # noqa: BLE001
        cfg = load_config().get("settings", {}).get("daily_routine", {}) or {}
        return {
            "enabled": bool(cfg.get("enabled", DEFAULTS["enabled"])),
            "reports": _valido_hhmm(cfg.get("reports"), DEFAULTS["reports"]),
            "pdf": _valido_hhmm(cfg.get("pdf"), DEFAULTS["pdf"]),
        }


def set_config(enabled: bool | None = None, reports: str | None = None,
               pdf: str | None = None, ws_id: str | None = None) -> dict:
    """Grava a config da rotina no workspace ativo (P2)."""
    try:
        from relay.config import set_daily_routine_settings

        return set_daily_routine_settings(enabled=enabled, reports=reports,
                                          pdf=pdf, ws_id=ws_id)
    except Exception:  # noqa: BLE001
        pass
    atual = get_config(ws_id)
    novo = {
        "enabled": atual["enabled"] if enabled is None else bool(enabled),
        "reports": _valido_hhmm(reports, atual["reports"]) if reports is not None else atual["reports"],
        "pdf": _valido_hhmm(pdf, atual["pdf"]) if pdf is not None else atual["pdf"],
    }
    cfg = load_config()
    cfg.setdefault("settings", {})["daily_routine"] = novo
    save_config(cfg)
    return novo


def _state_file(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    pasta = config.WORKSPACES_DIR / ws
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "daily_routine.json"


def _state(ws_id: str | None = None) -> dict:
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


def _hoje() -> str:
    return date.today().isoformat()


def status(ws_id: str | None = None) -> dict:
    cfg = get_config()
    estado = _state(ws_id)
    hoje = _hoje()
    feito = estado.get("done", {}) if estado.get("date") == hoje else {}
    return {
        "workspace": ws_id or get_active_workspace_id(),
        "date": hoje,
        "config": cfg,
        "done": feito,
        "running": bool(_EM_ACAO),
        "scheduler": bool(_thread and _thread.is_alive()),
    }


def _agora_minutos(now: datetime) -> int:
    return now.hour * 60 + now.minute


def _hhmm_minutos(valor: str) -> int:
    h, m = (valor or "00:00").split(":")
    return int(h) * 60 + int(m)


def _executar(nome: str) -> dict:
    """Executa uma ação da rotina. Cada uma devolve o que produziu."""
    if nome == "reports":
        from relay.daily_startup import run as rodar_dia

        return rodar_dia()

    if nome == "pdf":
        from relay.config import DATA_DIR  # noqa: F401 (garante import cedo)
        from relay.db.models import Project, get_session
        from relay.metrics_pdf import build_metrics_pdf

        import os

        destino = os.environ.get("RELAY_PDF_EXPORT_DIR") or str(Path.home())
        os.makedirs(destino, exist_ok=True)
        gerados: list[dict] = []
        sessao = get_session()
        try:
            projetos = sessao.query(Project).order_by(Project.id).all()
            sem_ia = False
            try:
                from relay.ai.usage import budget_status

                sem_ia = budget_status()["over"]
            except Exception:  # noqa: BLE001
                pass
            for projeto in projetos:
                try:
                    # Acompanhamento fresco entra no PDF (se o teto permitir).
                    if not sem_ia:
                        try:
                            from relay.followup import get_followup

                            get_followup(sessao, projeto.id, refresh=True)
                        except Exception:  # noqa: BLE001
                            pass
                    # excludeDeprioritized=True é o padrão da UI: o PDF da
                    # rotina mostra os mesmos números da tela (contrato único).
                    pdf = build_metrics_pdf(sessao, projeto,
                                            exclude_deprioritized=True)
                    base = f"metricas-{projeto.key}-{datetime.now().strftime('%Y-%m-%d-%H%M')}"
                    destino_arquivo = os.path.join(destino, base + ".pdf")
                    n = 2
                    while os.path.exists(destino_arquivo):
                        destino_arquivo = os.path.join(destino, f"{base}-{n}.pdf")
                        n += 1
                    with open(destino_arquivo, "wb") as f:
                        f.write(pdf)
                    gerados.append({"project": projeto.key, "path": destino_arquivo})
                except Exception as e:  # noqa: BLE001
                    gerados.append({"project": getattr(projeto, "key", "?"), "error": str(e)[:200]})
        finally:
            sessao.close()
        return {"pdfs": gerados}

    return {"error": f"ação desconhecida: {nome}"}


def run_due(now: datetime | None = None) -> list[dict]:
    """Executa as ações cujo horário já passou e que ainda não rodaram hoje."""
    cfg = get_config()
    if not cfg["enabled"]:
        return []
    global _EM_ACAO
    now = now or datetime.now()
    with _LOCK:
        _EM_ACAO = True
        estado = _state()
        hoje = now.date().isoformat()
        if estado.get("date") != hoje:
            estado = {"date": hoje, "done": {}, "results": {}}
        feito = estado.setdefault("done", {})
        resultados = estado.setdefault("results", {})
        executados = []
        for nome in ("reports", "pdf"):
            if nome in feito:
                continue
            if _agora_minutos(now) < _hhmm_minutos(cfg[nome]):
                continue
            try:
                resultado = _executar(nome)
            except Exception as e:  # noqa: BLE001
                resultado = {"error": str(e)[:300]}
            feito[nome] = now.isoformat()
            resultados[nome] = resultado
            executados.append({"action": nome, "result": resultado})
        if executados:
            _save_state(estado)
        _EM_ACAO = False
        return executados


def run_action(nome: str, force: bool = True) -> dict:
    """Executa uma ação manualmente (botão "Rodar agora")."""
    global _EM_ACAO
    with _LOCK:
        _EM_ACAO = True
        try:
            resultado = _executar(nome)
        finally:
            _EM_ACAO = False
        estado = _state()
        hoje = _hoje()
        if estado.get("date") != hoje:
            estado = {"date": hoje, "done": {}, "results": {}}
        estado.setdefault("done", {})[nome] = datetime.now().isoformat()
        estado.setdefault("results", {})[nome] = resultado
        _save_state(estado)
    return {"action": nome, "result": resultado, **status()}


def start_scheduler(delay: float = 20.0, intervalo: float = 60.0) -> None:
    """Thread do agendador (chamada nos entrypoints do app)."""
    global _thread
    if _thread and _thread.is_alive():
        return

    def loop():
        import time

        time.sleep(max(0.0, delay))
        while True:
            try:
                run_due()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(max(10.0, intervalo))

    _thread = threading.Thread(target=loop, daemon=True, name="relay-daily-routine")
    _thread.start()
