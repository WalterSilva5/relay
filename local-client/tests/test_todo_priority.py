"""Numeração de prioridade dos TODOs: obrigatória e com empate permitido."""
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


def test_todo_novo_recebe_proximo_numero(client):
    a = client.post("/api/todos", json={"text": "primeiro"}).json()
    b = client.post("/api/todos", json={"text": "segundo"}).json()
    assert a["priorityNum"] == 1
    assert b["priorityNum"] == 2


def test_mesmo_numero_pode_repetir_e_ordena_por_ele(client):
    a = client.post("/api/todos", json={"text": "a", "priorityNum": 2}).json()
    b = client.post("/api/todos", json={"text": "b", "priorityNum": 1}).json()
    c = client.post("/api/todos", json={"text": "c", "priorityNum": 2}).json()
    assert [x["priorityNum"] for x in (a, b, c)] == [2, 1, 2]
    lista = client.get("/api/todos").json()
    assert [x["text"] for x in lista] == ["b", "a", "c"]
    # empate continua permitido ao editar
    editado = client.patch(f"/api/todos/{a['id']}", json={"priorityNum": 1}).json()
    assert editado["priorityNum"] == 1
    lista = client.get("/api/todos").json()
    assert [x["text"] for x in lista[:2]] == ["a", "b"]
    assert [x["priorityNum"] for x in lista[:2]] == [1, 1]


def test_numero_invalido_e_rejeitado(client):
    assert client.post("/api/todos", json={"text": "x", "priorityNum": 0}).status_code == 400
    td = client.post("/api/todos", json={"text": "y"}).json()
    assert client.patch(f"/api/todos/{td['id']}", json={"priorityNum": 0}).status_code == 400
    assert client.patch(f"/api/todos/{td['id']}", json={"priorityNum": -3}).status_code == 400


def test_itens_do_para_hoje_tambem_tem_numeracao(client):
    # criação direta de item do dia (o plano usa o mesmo criar_itens)
    a = client.post("/api/today/items", json={"text": "um", "time": "09:00"}).json()
    b = client.post("/api/today/items", json={"text": "dois", "time": "10:00"}).json()
    assert a["priorityNum"] == 1
    assert b["priorityNum"] == 2
    editado = client.patch(f"/api/today/items/{b['id']}", json={"priorityNum": 1}).json()
    assert editado["priorityNum"] == 1
    # mesma prioridade permitida no Para Hoje
    itens = client.get("/api/today/items").json()["items"]
    assert {i["priorityNum"] for i in itens} == {1}
    # e aparece no TODO correspondente
    lista = client.get("/api/todos").json()
    assert all("priorityNum" in x for x in lista)
