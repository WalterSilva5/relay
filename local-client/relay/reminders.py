"""Lembretes por horário, focados nos TODOs do dia.

Configuração por workspace (em `settings.json` → chave `reminders`): lista de
lembretes com horário `HH:MM`, título, mensagem e on/off. Os padrões cobrem o
dia de trabalho (planejar, almoço/registrar a manhã, finalizar e planejar
amanhã) e podem ser editados em Configurações.

Duas camadas, como nos lembretes de fechamento:
- thread do sidecar envia a notificação do sistema (`notify-send`) uma vez por
  lembrete/dia, com o resumo dos TODOs abertos;
- a UI consulta `GET /api/reminders/due` e mostra o card no app até dispensar
  (`POST /api/reminders/{id}/dismiss`).

O estado do dia fica em `<workspace>/reminders_state.json` (notificados e
dispensados), então reiniciar o app não repete o que já foi enviado.
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import threading
from datetime import date, datetime
from pathlib import Path

from relay import config
from relay.config import get_active_workspace_id

JANELA_MIN = 120          # o lembrete vale por até 2h depois do horário
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_LOCK = threading.Lock()
_thread: threading.Thread | None = None

DEFAULTS = [
    {
        "id": "inicio-dia",
        "time": "09:00",
        "title": "Planejar o dia",
        "message": "Revise o plano de hoje e escolha as prioridades dos TODOs antes de começar.",
        "enabled": True,
    },
    {
        "id": "almoco",
        "time": "12:00",
        "title": "Pausa para o almoço",
        "message": "Pare para almoçar, registre o período da manhã e veja os TODOs da tarde.",
        "enabled": True,
    },
    {
        "id": "fechamento",
        "time": "17:00",
        "title": "Começar a finalização do dia",
        "message": "Revise os pontos do dia, confira os TODOs em aberto e planeje os passos de amanhã.",
        "enabled": True,
    },
]


def _time_valido(valor: str | None) -> bool:
    return bool(_HHMM.match((valor or "").strip()))


def _slug_id(valor: str | None, time: str, indice: int, usados: set) -> str:
    bruto = re.sub(r"[^a-zA-Z0-9_-]+", "-", (valor or "").strip()).strip("-").lower()
    if not bruto:
        bruto = f"lembrete-{time.replace(':', '')}-{indice + 1}"
    base = bruto
    n = 2
    while bruto in usados:
        bruto = f"{base}-{n}"
        n += 1
    usados.add(bruto)
    return bruto


def normalizar_config(cfg: dict | None) -> dict:
    """Normaliza a config: garante ids únicos, horários válidos e limites."""
    if not isinstance(cfg, dict):
        return {"enabled": True, "items": copy.deepcopy(DEFAULTS)}
    bruto = cfg.get("items")
    if not isinstance(bruto, list):
        bruto = copy.deepcopy(DEFAULTS)
    itens = []
    usados: set[str] = set()
    for i, item in enumerate(bruto):
        if not isinstance(item, dict):
            continue
        hora = str(item.get("time") or "").strip()[:5]
        if not _time_valido(hora):
            continue
        rid = _slug_id(item.get("id"), hora, i, usados)
        itens.append({
            "id": rid,
            "time": hora,
            "title": str(item.get("title") or "Lembrete").strip()[:120] or "Lembrete",
            "message": str(item.get("message") or "").strip()[:500],
            "enabled": bool(item.get("enabled", True)),
        })
    return {"enabled": bool(cfg.get("enabled", True)), "items": itens}


def get_config(ws_id: str | None = None) -> dict:
    try:
        return config.get_reminders_settings(ws_id)
    except Exception:  # noqa: BLE001
        return normalizar_config(None)


def set_config(cfg: dict, ws_id: str | None = None) -> dict:
    return config.set_reminders_settings(cfg, ws_id)


def _state_file(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    pasta = config.WORKSPACES_DIR / ws
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "reminders_state.json"


def _hoje() -> str:
    return date.today().isoformat()


def _state(ws_id: str | None = None) -> dict:
    arquivo = _state_file(ws_id)
    if arquivo.exists():
        try:
            dados = json.loads(arquivo.read_text())
            if isinstance(dados, dict) and dados.get("date") == _hoje():
                return dados
        except (json.JSONDecodeError, OSError):
            pass
    return {"date": _hoje(), "notified": {}, "dismissed": {}}


def _save_state(dados: dict, ws_id: str | None = None) -> None:
    try:
        _state_file(ws_id).write_text(json.dumps(dados, ensure_ascii=False, indent=2))
    except OSError:
        pass


def _minutos(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _na_janela(hora: str, now: datetime, janela: int = JANELA_MIN) -> bool:
    """O lembrete está ativo do horário até `janela` minutos depois."""
    agora = now.hour * 60 + now.minute
    agendado = _minutos(hora)
    return agendado <= agora <= agendado + janela


def todo_context(session, now: datetime | None = None) -> dict:
    """Resumo dos TODOs de hoje/atrasados para o lembrete e o card no app."""
    from relay.today import listar

    now = now or datetime.now()
    dados = listar(session, now.date().isoformat())
    itens = dados.get("items") or []
    abertos = [i for i in itens if not i.get("done")]
    anteriores = dados.get("pendingPrevious") or []
    agora_hm = now.strftime("%H:%M")
    atrasados_hoje = [
        i for i in abertos
        if (i.get("time") or "") and (i.get("time") or "") <= agora_hm
    ]
    return {
        "open": len(abertos),
        "done": len([i for i in itens if i.get("done")]),
        "overdue": len(anteriores) + len(atrasados_hoje),
        "items": abertos[:5],
        "overdueItems": (anteriores[:3] + atrasados_hoje[:3])[:5],
    }


def _corta(texto: str, maximo: int = 48) -> str:
    s = " ".join((texto or "").split())
    return s if len(s) <= maximo else s[: maximo - 1] + "…"


def resumo_todos(todos: dict) -> str:
    abertos = int(todos.get("open") or 0)
    vencidos = int(todos.get("overdue") or 0)
    if not abertos:
        return "Sem TODOs abertos para hoje."
    partes = [f"TODOs abertos hoje: {abertos}"]
    if vencidos:
        partes.append(f"({vencidos} vencido(s))")
    if todos.get("items"):
        item = todos["items"][0]
        codigo = item.get("code") or f"#{item.get('id')}"
        partes.append(f"Próximo: {codigo} {_corta(item.get('text') or '')}")
    return " · ".join(partes)


def _notificar_sistema(titulo: str, corpo: str) -> bool:
    comando = shutil.which("notify-send")
    if not comando:
        return False
    try:
        subprocess.run(
            [comando, "-a", "Relay", "-u", "normal", "-i", "dialog-information",
             f"Relay — {titulo}", corpo],
            capture_output=True,
            timeout=10,
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def notify_due(now: datetime | None = None, ws_id: str | None = None,
               notify=None) -> list[dict]:
    """Envia a notificação do sistema para lembretes na janela (uma vez/dia)."""
    now = now or datetime.now()
    enviados: list[dict] = []
    with _LOCK:
        cfg = get_config(ws_id)
        if not cfg.get("enabled"):
            return []
        estado = _state(ws_id)
        notificados = estado.setdefault("notified", {})

        from relay.db.models import get_session

        sessao = get_session()
        try:
            todos = todo_context(sessao, now)
        except Exception:  # noqa: BLE001
            todos = {"open": 0, "done": 0, "overdue": 0, "items": [], "overdueItems": []}
        finally:
            sessao.close()

        resumo = resumo_todos(todos)
        mudou = False
        for item in cfg.get("items") or []:
            if not item.get("enabled", True):
                continue
            rid = item["id"]
            if rid in notificados:
                continue
            if not _na_janela(item["time"], now):
                continue
            corpo = f"{item.get('message') or ''}\n{resumo}".strip()
            if notify is not None:
                notify(item.get("title") or "Lembrete", corpo)
            else:
                _notificar_sistema(item.get("title") or "Lembrete", corpo)
            notificados[rid] = now.isoformat(timespec="seconds")
            enviados.append({**item, "body": corpo})
            mudou = True
        if mudou:
            _save_state(estado, ws_id)
    return enviados


def due(now: datetime | None = None, ws_id: str | None = None) -> dict:
    """Lembretes ativos agora (para o card no app) + resumo dos TODOs."""
    from relay.db.models import get_session

    now = now or datetime.now()
    cfg = get_config(ws_id)
    estado = _state(ws_id)
    dispensados = estado.get("dismissed") or {}
    itens = []
    if cfg.get("enabled"):
        for item in cfg.get("items") or []:
            if not item.get("enabled", True):
                continue
            if item["id"] in dispensados:
                continue
            if _na_janela(item["time"], now):
                itens.append(item)

    sessao = get_session()
    try:
        todos = todo_context(sessao, now)
    except Exception:  # noqa: BLE001
        todos = {"open": 0, "done": 0, "overdue": 0, "items": [], "overdueItems": []}
    finally:
        sessao.close()
    return {"items": itens, "todos": todos}


def dismiss(reminder_id: str, now: datetime | None = None,
            ws_id: str | None = None) -> dict:
    """Dispensa o lembrete pelo resto do dia."""
    now = now or datetime.now()
    with _LOCK:
        estado = _state(ws_id)
        estado.setdefault("dismissed", {})[str(reminder_id)] = now.isoformat(timespec="seconds")
        _save_state(estado, ws_id)
    return {"ok": True, "id": reminder_id}


def start_scheduler(delay: float = 20.0, intervalo: float = 30.0) -> None:
    global _thread
    if _thread and _thread.is_alive():
        return

    def loop():
        import time

        time.sleep(max(0.0, delay))
        while True:
            try:
                notify_due()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(max(15.0, intervalo))

    _thread = threading.Thread(target=loop, daemon=True, name="relay-reminders")
    _thread.start()
