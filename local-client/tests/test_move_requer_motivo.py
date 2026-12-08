"""Mudança de coluna exige motivação.

Regra de governança do board: nenhum card muda de coluna sem justificativa
registrada. O texto vira comentário ``MOVE`` no card e entra no activity_log.
Isso impede movimento em massa silencioso (humano ou agente): cada card precisa
do seu próprio motivo.
"""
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


def _projeto_com_card(client):
    pid = client.post("/api/projects", json={"name": "Move Gate", "key": "MVG"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    origem = cols["A fazer"]
    destino = cols["Fazendo"]
    task = client.post(
        "/api/tasks",
        json={"projectId": pid, "columnId": origem, "title": "card de teste"},
    ).json()
    return pid, cols, task, origem, destino


def test_move_sem_motivo_e_bloqueado(client):
    pid, cols, task, origem, destino = _projeto_com_card(client)

    r = client.post(f"/api/tasks/{task['code']}/move", json={"columnId": destino})
    assert r.status_code == 422
    assert "motivação" in r.json()["detail"]["message"].lower()

    # O card não saiu do lugar.
    detalhe = client.get(f"/api/tasks/{task['code']}").json()
    assert detalhe["columnId"] == origem

    # E nenhum comentário de movimento foi criado.
    comentarios = client.get("/api/comments", params={"taskId": task["id"]}).json()
    assert not [c for c in comentarios if c["type"] == "MOVE"]


def test_move_com_motivo_registra_comentario_e_log(client):
    pid, cols, task, origem, destino = _projeto_com_card(client)
    motivo = "testes de paridade verdes; PR aprovado"

    r = client.post(f"/api/tasks/{task['code']}/move", json={"columnId": destino, "note": motivo})
    assert r.status_code == 200, r.text
    assert r.json()["columnId"] == destino

    comentarios = client.get("/api/comments", params={"taskId": task["id"]}).json()
    moves = [c for c in comentarios if c["type"] == "MOVE"]
    assert len(moves) == 1
    assert moves[0]["body"] == motivo

    hist = client.get(f"/api/tasks/{task['code']}/history").json()
    # O motivo aparece no comentário e no detalhe do movimento no log.
    assert any(motivo in (item.get("body") or "") for item in hist["timeline"])
    moves_log = [item for item in hist["timeline"] if item.get("action") == "moved"]
    assert moves_log and motivo in moves_log[-1]["detail"]


def test_move_com_motivo_em_branco_e_bloqueado(client):
    pid, cols, task, origem, destino = _projeto_com_card(client)
    r = client.post(f"/api/tasks/{task['code']}/move", json={"columnId": destino, "note": "   "})
    assert r.status_code == 422
    detalhe = client.get(f"/api/tasks/{task['code']}").json()
    assert detalhe["columnId"] == origem
