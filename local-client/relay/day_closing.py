"""Lembrete de encerramento do dia (após as 18h, a cada 10 minutos).

Regra: a partir das 18h, enquanto o dia não for **encerrado**, o app lembra a
cada 10 minutos. O usuário confirma "Encerrar o dia" no Relay (ou cancela e o
lembrete volta em 10 minutos). O estado é por workspace/dia
(`<workspace>/day_closing.json`), então reiniciar o app não reabre o ciclo.

Duas camadas:
- **notificação do sistema** (`notify-send` no Linux), enviada pela thread do
  sidecar — aparece mesmo com a janela minimizada/na bandeja;
- **diálogo no app**, que a UI abre quando está visível, para confirmar.

Sem `notify-send`, a notificação do sistema é simplesmente pulada; o diálogo
continua funcionando.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from relay import config
from relay.config import get_active_workspace_id

HORA_INICIO = 18          # a partir das 18h
INTERVALO_MIN = 10        # lembrete a cada 10 minutos
_LOCK = threading.Lock()
_thread: threading.Thread | None = None


def _state_file(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    pasta = config.WORKSPACES_DIR / ws
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "day_closing.json"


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
    return {"date": _hoje(), "closedAt": None, "lastNotify": None}


def _save(dados: dict, ws_id: str | None = None) -> None:
    try:
        _state_file(ws_id).write_text(json.dumps(dados, ensure_ascii=False, indent=2))
    except OSError:
        pass


def status(ws_id: str | None = None) -> dict:
    dados = _state(ws_id)
    review = dados.get("review") or {}
    return {
        "workspace": ws_id or get_active_workspace_id(),
        "date": _hoje(),
        "closed": bool(dados.get("closedAt")),
        "closedAt": dados.get("closedAt"),
        "lastNotify": dados.get("lastNotify"),
        "startHour": HORA_INICIO,
        "intervalMin": INTERVALO_MIN,
        "hasReview": bool((review.get("closing") or "").strip()),
        "reviewEngine": review.get("engine") or "",
    }


def save_review(ws_id: str | None = None, daily_doc: str = "",
               questions: list | None = None, answers: list | None = None,
               closing: str = "") -> dict:
    """Persiste a reflexão do fechamento (doc + perguntas + respostas + síntese)."""
    from datetime import datetime as _dt

    def _limpar_itens(itens, chaves):
        saida = []
        for item in (itens or []):
            if not isinstance(item, dict):
                continue
            saida.append({k: str(item.get(k) or "")[:2000] for k in chaves})
        return saida[:12]

    dados = _state(ws_id)
    review = dados.get("review") or {}
    if daily_doc is not None:
        review["dailyDoc"] = str(daily_doc or "")[:40000]
    if questions is not None:
        review["questions"] = _limpar_itens(questions, ("id", "topic", "question", "hint"))
    if answers is not None:
        review["answers"] = _limpar_itens(answers, ("id", "question", "answer"))
    if closing is not None:
        review["closing"] = str(closing or "")[:20000]
    review["updatedAt"] = _dt.now().isoformat(timespec="seconds")
    dados["review"] = review
    _save(dados, ws_id)
    return status(ws_id)


def close(ws_id: str | None = None, note: str = "", review: dict | None = None) -> dict:
    """Marca o dia como encerrado (para os lembretes até amanhã)."""
    dados = _state(ws_id)
    dados["closedAt"] = datetime.now().isoformat()
    if note:
        dados["note"] = note[:2000]
    if review is not None:
        atual = dados.get("review") or {}
        for chave in ("dailyDoc", "questions", "answers", "closing", "engine"):
            if review.get(chave) is not None:
                atual[chave] = review[chave]
        dados["review"] = atual
    _save(dados, ws_id)
    return status(ws_id)


def _janela(now: datetime) -> bool:
    """Só lembra entre as 18h e a meia-noite."""
    return now.hour >= HORA_INICIO


def notify_due(now: datetime | None = None, ws_id: str | None = None) -> dict:
    """Envia o lembrete do sistema se estiver na janela e o intervalo passou."""
    now = now or datetime.now()
    with _LOCK:
        dados = _state(ws_id)
        if dados.get("closedAt") or not _janela(now):
            return {"sent": False, "reason": "fora da janela ou dia encerrado"}
        ultimo = dados.get("lastNotify")
        if ultimo:
            try:
                anterior = datetime.fromisoformat(ultimo)
                if now - anterior < timedelta(minutes=INTERVALO_MIN):
                    return {"sent": False, "reason": "intervalo"}
            except ValueError:
                pass
        enviado = _notificar_sistema()
        dados["lastNotify"] = now.isoformat()
        dados.setdefault("date", _hoje())
        _save(dados, ws_id)
        return {"sent": True, "system": enviado}


def _notificar_sistema() -> bool:
    """Notificação nativa (Linux). Sem notify-send, segue só com o diálogo."""
    comando = shutil.which("notify-send")
    if not comando:
        return False
    try:
        subprocess.run(
            [
                comando,
                "-a", "Relay",
                "-u", "normal",
                "-i", "dialog-information",
                "Relay — encerrar o dia",
                "Já passou das 18h. Encerre o dia no Relay para parar os lembretes.",
            ],
            capture_output=True,
            timeout=10,
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def start_scheduler(delay: float = 25.0, intervalo: float = 60.0) -> None:
    """Thread que envia os lembretes enquanto o app estiver aberto."""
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
            time.sleep(max(20.0, intervalo))

    _thread = threading.Thread(target=loop, daemon=True, name="relay-day-closing")
    _thread.start()
