import threading

import uvicorn

_thread = None


def start_api(port: int = 9777):
    global _thread
    if _thread and _thread.is_alive():
        return
    from relay.api.app import app

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    _thread = threading.Thread(target=server.run, daemon=True)
    _thread.start()
    # Rotina de início do dia (relatórios automáticos), em background.
    try:
        from relay.daily_startup import start_if_needed

        start_if_needed()
    except Exception:  # noqa: BLE001
        pass
    # Agendador (relatórios e PDF nos horários configurados).
    try:
        from relay.daily_routine import start_scheduler

        start_scheduler()
    except Exception:  # noqa: BLE001
        pass
    try:
        from relay.day_closing import start_scheduler as start_day_closing

        start_day_closing()
    except Exception:  # noqa: BLE001
        pass
    try:
        from relay.today_reminders import start_scheduler as start_today_reminders

        start_today_reminders()
    except Exception:  # noqa: BLE001
        pass
    try:
        from relay.reminders import start_scheduler as start_reminders

        start_reminders()
    except Exception:  # noqa: BLE001
        pass
    try:
        from relay.lan_sync import start_sync_services

        start_sync_services()
    except Exception:  # noqa: BLE001
        pass
