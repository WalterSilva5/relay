"""Lembrete de encerramento do dia (18h, a cada 10 min, até confirmar)."""
from datetime import datetime, timedelta

import pytest

from relay import config, day_closing
from relay.db.models import init_db


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)
    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    config.save_config({})
    a = config.create_workspace("Trabalho")
    b = config.create_workspace("Pessoal")
    config.set_active_workspace(a["id"])
    yield a["id"], b["id"], tmp_path
    m._engine = None
    m._SessionLocal = None


def test_status_inicial_aberto(ambiente):
    a, _, _ = ambiente
    st = day_closing.status(a)
    assert st["closed"] is False
    assert st["startHour"] == 18
    assert st["intervalMin"] == 10


def test_encerrar_vale_so_para_o_workspace(ambiente):
    a, b, _ = ambiente
    day_closing.close(a)
    assert day_closing.status(a)["closed"] is True
    assert day_closing.status(b)["closed"] is False


def test_notifica_apos_18h_e_respeita_10_min(ambiente, monkeypatch):
    chamadas = []
    monkeypatch.setattr(day_closing.shutil, "which", lambda nome: "/usr/bin/notify-send")
    monkeypatch.setattr(day_closing.subprocess, "run",
                        lambda *args, **kwargs: chamadas.append(args) or None)

    hoje = datetime.now()
    antes = hoje.replace(hour=17, minute=59, second=0, microsecond=0)
    assert day_closing.notify_due(antes)["sent"] is False
    assert chamadas == []

    inicio = hoje.replace(hour=18, minute=0, second=0, microsecond=0)
    assert day_closing.notify_due(inicio)["sent"] is True
    assert len(chamadas) == 1

    # dentro dos 10 minutos: silêncio
    assert day_closing.notify_due(inicio + timedelta(minutes=9))["sent"] is False
    assert len(chamadas) == 1

    # passados 10 minutos: lembra de novo
    assert day_closing.notify_due(inicio + timedelta(minutes=10))["sent"] is True
    assert len(chamadas) == 2


def test_dia_encerrado_para_os_lembretes(ambiente, monkeypatch):
    a, _, _ = ambiente
    monkeypatch.setattr(day_closing.shutil, "which", lambda nome: None)
    inicio = datetime.now().replace(hour=18, minute=5, second=0, microsecond=0)
    assert day_closing.notify_due(inicio)["sent"] is True
    day_closing.close(a)
    assert day_closing.notify_due(inicio + timedelta(minutes=30))["sent"] is False


def test_api_encerra_e_consulta(ambiente):
    from fastapi.testclient import TestClient

    from relay.api.app import app

    a, _, _ = ambiente
    with TestClient(app) as c:
        r = c.get("/api/day-closing")
        assert r.status_code == 200
        assert r.json()["closed"] is False
        assert c.post("/api/day-closing", json={"note": "fechando"}).status_code == 200
        assert c.get("/api/day-closing").json()["closed"] is True
