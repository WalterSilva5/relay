"""Indicador de TODOs da barra superior: contagem e urgência do mais próximo."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from relay.api.app import app
from relay.db.models import init_db


@pytest.fixture
def client(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)
    with TestClient(app) as c:
        yield c
    m._engine = None
    m._SessionLocal = None


def _todo(client, texto, quando=None):
    body = {"text": texto}
    if quando is not None:
        body["dueAt"] = quando.isoformat()
    r = client.post("/api/todos", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_sem_todos(client):
    d = client.get("/api/todos/summary").json()
    assert d["pending"] == 0
    assert d["severity"] == "none"


def test_urgencia_do_mais_proximo(client):
    agora = datetime.now()
    _todo(client, "daqui a cinco dias", agora + timedelta(days=5))
    d = client.get("/api/todos/summary").json()
    assert d["pending"] == 1 and d["severity"] == "ok"

    _todo(client, "daqui a duas horas", agora + timedelta(hours=2))
    d = client.get("/api/todos/summary").json()
    assert d["pending"] == 2 and d["severity"] == "today"
    assert d["nextTitle"] == "daqui a duas horas"

    _todo(client, "venceu", agora - timedelta(hours=1))
    d = client.get("/api/todos/summary").json()
    assert d["pending"] == 3 and d["severity"] == "overdue"
    assert d["overdue"] == 1


def test_sem_data_e_concluidos(client):
    _todo(client, "sem data")
    d = client.get("/api/todos/summary").json()
    assert d["pending"] == 1 and d["severity"] == "open"
    assert d["withoutDue"] == 1

    t = _todo(client, "vai vencer", datetime.now() + timedelta(hours=1))
    assert client.patch(f"/api/todos/{t['id']}", json={"done": True}).status_code == 200
    d = client.get("/api/todos/summary").json()
    assert d["pending"] == 1 and d["severity"] == "open"
