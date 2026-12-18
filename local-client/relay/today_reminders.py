"""Lembretes dos itens do plano "Para Hoje".

Thread do sidecar: a cada ~45s verifica os itens de hoje com horário já
chegado, ainda não feitos e ainda não lembrados, e envia notificação do
sistema (`notify-send`). O aviso dentro do app é do componente
`TodayReminders` (polling de `/api/today/due`).
"""
from __future__ import annotations

import threading
from datetime import datetime

_LOCK = threading.Lock()
_thread: threading.Thread | None = None


def check(now: datetime | None = None) -> list[dict]:
    """Verifica e notifica os itens vencidos. Devolve os notificados."""
    from relay.db.models import get_session
    from relay.today import lembrar_pendentes

    with _LOCK:
        sessao = get_session()
        try:
            return lembrar_pendentes(sessao, now)
        except Exception:  # noqa: BLE001
            return []
        finally:
            sessao.close()


def start_scheduler(delay: float = 30.0, intervalo: float = 45.0) -> None:
    global _thread
    if _thread and _thread.is_alive():
        return

    def loop():
        import time

        time.sleep(max(0.0, delay))
        while True:
            try:
                check()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(max(15.0, intervalo))

    _thread = threading.Thread(target=loop, daemon=True, name="relay-today-reminders")
    _thread.start()
