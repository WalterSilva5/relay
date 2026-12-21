"""Código público dos TODOs: RTD-1234XY, único, exibido e aceito pela API."""
import re

import pytest
from fastapi.testclient import TestClient

from relay.api.app import app
from relay.db.models import init_db, gerar_codigo_todo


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


PADRAO = re.compile(r"^RTD-\d{4}[A-Z]{2}$")


def test_codigo_formato_e_unico(client):
    codigos = set()
    for i in range(30):
        td = client.post("/api/todos", json={"text": f"item {i}"}).json()
        assert PADRAO.match(td["code"]), td["code"]
        assert td["code"] not in codigos
        codigos.add(td["code"])
    assert len(gerar_codigo_todo()) == 10


def test_crud_por_codigo_e_por_id_numerico(client):
    td = client.post("/api/todos", json={"text": "ajustar por codigo"}).json()
    code = td["code"]

    # GET individual por código (case-insensitive) e por id
    assert client.get(f"/api/todos/{code}").json()["id"] == td["id"]
    assert client.get(f"/api/todos/{code.lower()}").json()["id"] == td["id"]
    assert client.get(f"/api/todos/{td['id']}").json()["code"] == code

    # PATCH não muda o código
    editado = client.patch(f"/api/todos/{code}", json={"done": False, "priorityNum": 7}).json()
    assert editado["code"] == code and editado["priorityNum"] == 7

    # busca ?q encontra pelo código
    achados = client.get("/api/todos", params={"q": code}).json()
    assert [x["id"] for x in achados] == [td["id"]]

    # snooze e delete por código
    assert client.post(f"/api/todos/{code}/snooze", json={"minutes": 5}).status_code == 200
    assert client.delete(f"/api/todos/{code}").status_code == 200
    assert client.get(f"/api/todos/{code}").status_code == 404


def test_para_hoje_usa_codigo_do_todo(client):
    item = client.post("/api/today/items", json={"text": "item de hoje"}).json()
    assert PADRAO.match(item["code"])
    code = item["code"]
    atualizado = client.patch(f"/api/today/items/{code}", json={"done": True}).json()
    assert atualizado["code"] == code and atualizado["done"] is True
    # o mesmo código responde nas duas rotas (TODO e Para Hoje)
    assert client.get(f"/api/todos/{code}").json()["id"] == item["id"]
    assert client.get("/api/todos", params={"q": code}).json()[0]["code"] == code


def test_codigo_inexistente_404(client):
    assert client.get("/api/todos/RTD-0000ZZ").status_code == 404
    assert client.patch("/api/todos/RTD-0000ZZ", json={"done": True}).status_code == 404
    assert client.delete("/api/todos/RTD-0000ZZ").status_code == 404
    assert client.patch("/api/today/items/RTD-0000ZZ", json={"done": True}).status_code == 404
