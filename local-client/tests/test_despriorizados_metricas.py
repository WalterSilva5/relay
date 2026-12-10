"""Despriorizados no To do ficam fora das métricas quando o filtro está ligado."""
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
    pid = client.post("/api/projects", json={"name": "Despriorizados", "key": "DPR"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    label = client.post("/api/labels", json={"name": "despriorizado"}).json()

    def _task(titulo):
        return client.post("/api/tasks", json={
            "projectId": pid, "columnId": cols["A fazer"], "title": titulo,
        }).json()

    normal = _task("normal")
    parado = _task("parado no backlog")
    andou = _task("despriorizado que saiu do backlog")
    for t in (parado, andou):
        assert client.post(f"/api/labels/{label['id']}/tasks/{t['id']}").status_code == 200

    assert client.post(f"/api/tasks/{andou['code']}/move", json={
        "columnId": cols["Fazendo"], "note": "voltou ao fluxo",
    }).status_code == 200
    return pid, cols, normal, parado, andou


def test_filtro_remove_so_os_parados_no_backlog(client):
    pid, cols, *_ = _cenario(client)

    # sem o filtro: os três contam
    d = client.get(f"/api/projects/{pid}/metrics/dimensions").json()
    assert d["cards"] == 3

    # com o filtro: só o despriorizado que continua no To do sai
    d = client.get(f"/api/projects/{pid}/metrics/dimensions",
                   params={"excludeDeprioritized": "true"}).json()
    assert d["cards"] == 2


def test_pdf_usa_o_mesmo_filtro(client):
    pid, *_ = _cenario(client)
    from relay.db.models import Project, get_session
    from relay.metrics_pdf import collect_metrics

    s = get_session()
    try:
        projeto = s.query(Project).filter(Project.id == pid).first()
        assert collect_metrics(s, projeto)["total"] == 3
        assert collect_metrics(s, projeto, exclude_deprioritized=True)["total"] == 2
    finally:
        s.close()
