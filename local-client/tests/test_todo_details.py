"""Detalhes livres dos TODOs: create/patch, Para Hoje e busca."""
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


def test_detalhes_em_todo_e_para_hoje(client):
    td = client.post("/api/todos", json={
        "text": "Revisar contrato", "details": "Conferir cláusula 4 e anexar evidência",
    }).json()
    assert td["details"] == "Conferir cláusula 4 e anexar evidência"

    # busca ?q encontra pelos detalhes
    achados = client.get("/api/todos", params={"q": "cláusula 4"}).json()
    assert [x["id"] for x in achados] == [td["id"]]

    editado = client.patch(f"/api/todos/{td['code']}", json={"details": "Novo contexto completo"}).json()
    assert editado["details"] == "Novo contexto completo"
    # limpar detalhes
    assert client.patch(f"/api/todos/{td['id']}", json={"details": ""}).json()["details"] == ""

    item = client.post("/api/today/items", json={
        "text": "Item de hoje", "details": "Link útil: http://exemplo",
    }).json()
    assert item["details"] == "Link útil: http://exemplo"
    atualizado = client.patch(f"/api/today/items/{item['code']}", json={"details": "Atualizado"}).json()
    assert atualizado["details"] == "Atualizado"
    # mesmo campo no TODO correspondente
    todo = client.get(f"/api/todos/{item['code']}").json()
    assert todo["details"] == "Atualizado"
