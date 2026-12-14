"""Roadmap visual automático: trilhas, fases, marcos e próximos."""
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


def _cenario(client):
    pid = client.post("/api/projects", json={"name": "Roadmap", "key": "RDM"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    label = client.post("/api/labels", json={"name": "config"}).json()
    venda_lb = client.post("/api/labels", json={"name": "venda"}).json()
    dep = client.post("/api/labels", json={"name": "despriorizado"}).json()

    sprint = client.post(f"/api/projects/{pid}/sprints", json={
        "name": "Fase 1", "startDate": "2027-01-01", "endDate": "2027-01-31",
    }).json()

    def tarefa(titulo, lb_id=None, coluna="A fazer", sprint_id=None, local=False):
        t = client.post("/api/tasks", json={
            "projectId": pid, "columnId": cols[coluna], "title": titulo,
            "sprintId": sprint_id, "isLocal": local,
        }).json()
        if lb_id is not None:
            assert client.post(f"/api/labels/{lb_id}/tasks/{t['id']}").status_code == 200
        return t

    t1 = tarefa("config 1", label["id"], sprint_id=sprint["id"])
    tarefa("config 2", label["id"])
    t3 = tarefa("config 3", label["id"], sprint_id=sprint["id"])
    parada = tarefa("config despriorizada", label["id"])
    tarefa("lembrete local", label["id"], local=True)
    tarefa("venda 1", venda_lb["id"])
    # a despriorizada continua no To do, agora com a tag que a tira do cálculo
    assert client.post(f"/api/labels/{dep['id']}/tasks/{parada['id']}").status_code == 200

    assert client.post(f"/api/tasks/{t3['code']}/move", json={
        "columnId": cols["Feito"], "note": "entregue",
    }).status_code == 200

    client.post(f"/api/projects/{pid}/goals", json={
        "name": "Config pronta", "dueDate": "2027-01-20", "tag": "config",
    })
    client.patch(f"/api/projects/{pid}", json={"targetDate": "2027-02-15"})
    return pid


def test_roadmap_simplificado_do_board(client):
    pid = _cenario(client)

    d = client.get(f"/api/projects/{pid}/roadmap").json()
    assert d["overall"]["total"] == 4  # config (3) + venda (1); local e despriorizada fora
    assert d["overall"]["done"] == 1
    assert d["overall"]["pct"] == 25
    assert d["overall"]["modules"] == 2
    assert d["daysLeft"] is not None

    modulos = {m["key"]: m for m in d["modules"]}
    assert modulos["config"]["total"] == 3
    assert modulos["config"]["status"] == "testing"
    assert modulos["venda"]["status"] == "planned"

    fase = d["sprints"][0]
    assert fase["name"] == "Fase 1"
    assert fase["pct"] == 50  # 2 cards na sprint, 1 entregue
    assert fase["startDate"] == "2027-01-01"

    marcos = d["milestones"]
    assert any(m["kind"] == "goal" and m["name"] == "Config pronta" and m["pct"] == 33 for m in marcos)
    assert any(m["kind"] == "target" and m["date"] == "2027-02-15" for m in marcos)
    assert [m["date"] for m in marcos] == sorted(m["date"] for m in marcos)

    assert d["next"][0]["label"] == "config"
    assert d["generatedAt"]
