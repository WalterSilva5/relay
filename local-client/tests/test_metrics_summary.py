"""Contrato único de métricas: summary respeita flags e bate com UI/PDF/roadmap."""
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


def _board_com_fluxo(client):
    """Aplica o template (To do ... Dev Box / In Test / Rework / Verified / Accepted / Done)."""
    pid = client.post("/api/projects", json={"name": "Fluxo", "key": "FLX"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/columns/template")
    assert r.status_code == 200, r.text
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    lb_dep = client.post("/api/labels", json={"name": "despriorizado"}).json()

    def tarefa(titulo, coluna, labels=()):
        t = client.post("/api/tasks", json={
            "projectId": pid, "columnId": cols[coluna], "title": titulo,
        }).json()
        for lb in labels:
            assert client.post(f"/api/labels/{lb}/tasks/{t['id']}").status_code == 200
        return t

    tarefa("backlog normal", "To do")
    tarefa("backlog despriorizado", "To do", labels=[lb_dep["id"]])
    tarefa("em dev", "Doing")
    tarefa("dev concluido", "Dev Box")
    tarefa("em teste", "In Test")
    tarefa("verificado", "Verified")
    tarefa("feito", "Done")
    return pid, cols


def test_summary_existe_e_respeita_flags(client):
    pid, cols = _board_com_fluxo(client)[:2]

    base = client.get(f"/api/projects/{pid}/metrics/summary").json()
    assert base["overall"]["total"] == 7
    assert base["overall"]["done"] == 3  # In Test + Verified + Feito
    assert base["overall"]["tested"] == 2  # Verified + Feito
    assert base["overall"]["developed"] == 4  # Dev Box em diante
    assert base["flags"] == {"excluded": [], "excludeDeprioritized": False,
                             "developmentColumn": "Dev Box"}
    assert set(base["columnKinds"].values()) >= {"flow", "development", "delivered", "tested", "done"}

    # excludeDeprioritized tira o despriorizado do backlog
    d = client.get(f"/api/projects/{pid}/metrics/summary",
                   params={"excludeDeprioritized": "true"}).json()
    assert d["overall"]["total"] == 6
    assert d["overall"]["done"] == 3  # % sobe: mesmo entregue, menor base
    assert d["flags"]["excludeDeprioritized"] is True

    # exclude tira a coluna do cálculo
    d = client.get(f"/api/projects/{pid}/metrics/summary",
                   params={"exclude": str(cols["To do"])}).json()
    assert d["overall"]["total"] == 5
    assert d["flags"]["excluded"] == [cols["To do"]]

    # projeto inexistente
    assert client.get("/api/projects/9999/metrics/summary").status_code == 404


def test_paridade_summary_dimensions_roadmap_pdf(client):
    pid, cols = _board_com_fluxo(client)[:2]
    params = {"excludeDeprioritized": "true"}

    summary = client.get(f"/api/projects/{pid}/metrics/summary", params=params).json()
    dims = client.get(f"/api/projects/{pid}/metrics/dimensions", params=params).json()
    roadmap = client.get(f"/api/projects/{pid}/roadmap", params=params).json()

    # overall do summary == dimensions == roadmap
    assert summary["overall"]["total"] == dims["cards"] == roadmap["overall"]["total"]
    assert summary["overall"]["done"] == dims["done"] == roadmap["overall"]["done"]
    assert summary["overall"]["pct"] == dims["pct"] == roadmap["overall"]["pct"]
    assert summary["overall"]["tested"] == dims["tested"] == roadmap["overall"]["tested"]
    assert summary["overall"]["developed"] == dims["developed"] == roadmap["overall"]["developed"]

    # módulos idênticos
    assert summary["modules"] == dims["modules"]
    assert [m["key"] for m in summary["modules"]] == [m["key"] for m in roadmap["modules"]]

    # PDF usa a mesma base
    from relay.db.models import Project, get_session
    from relay.metrics_pdf import collect_metrics

    s = get_session()
    try:
        m = collect_metrics(s, s.get(Project, pid), exclude_deprioritized=True)
        assert m["total"] == summary["overall"]["total"]
        assert m["done"] == summary["overall"]["done"]
        assert m["tested"] == summary["overall"]["tested"]
        assert m["developed"] == summary["overall"]["developed"]
    finally:
        s.close()


def test_roadmap_marca_sprint_100_mas_aberta(client):
    pid = client.post("/api/projects", json={"name": "Sprint", "key": "SPR"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    sp = client.post(f"/api/projects/{pid}/sprints", json={"name": "Sprint 2"}).json()

    t = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["A fazer"], "title": "unica",
        "sprintId": sp["id"],
    }).json()
    assert client.post(f"/api/tasks/{t['code']}/move", json={
        "columnId": cols["Feito"], "note": "entregue",
    }).status_code == 200

    d = client.get(f"/api/projects/{pid}/roadmap").json()
    fase = d["sprints"][0]
    assert fase["pct"] == 100
    assert fase["status"] == "PLANEJADA"
    assert fase["attention"] == "ready_to_close"
    assert fase["formalPct"] == 100 and fase["formalDone"] == 1


def test_rotina_pdf_usa_exclude_deprioritized_por_padrao(client, tmp_path, monkeypatch):
    from relay import daily_routine

    chamadas = {}

    def fake_pdf(sessao, projeto, exclude_ids=None, exclude_deprioritized=False):
        chamadas["exclude_deprioritized"] = exclude_deprioritized
        return b"%PDF-fake"

    monkeypatch.setenv("RELAY_PDF_EXPORT_DIR", str(tmp_path / "saida"))
    monkeypatch.setattr("relay.metrics_pdf.build_metrics_pdf", fake_pdf)

    from relay.db.models import Project, get_session

    s = get_session()
    try:
        s.add(Project(name="Rotina PDF", key="RPDF"))
        s.commit()
    finally:
        s.close()

    daily_routine._executar("pdf")
    assert chamadas.get("exclude_deprioritized") is True


def test_stage_kind_for_column():
    from relay.dimensions import (
        STAGE_KINDS,
        column_kinds,
        stage_kind_for_column,
    )

    class C:
        def __init__(self, name, is_done=False, id=0):
            self.name = name
            self.is_done = is_done
            self.id = id

    assert stage_kind_for_column(C("Feito", True)) == "done"
    assert stage_kind_for_column(C("In Test")) == "delivered"
    assert stage_kind_for_column(C("Em teste")) == "delivered"
    assert stage_kind_for_column(C("Verified")) == "tested"
    assert stage_kind_for_column(C("Accepted")) == "tested"
    assert stage_kind_for_column(C("Dev Box")) == "development"
    assert stage_kind_for_column(C("Rework")) == "flow"
    assert stage_kind_for_column(C("Fazendo")) == "flow"
    assert set(STAGE_KINDS) == {"done", "tested", "delivered", "development", "flow"}
    assert column_kinds([C("In Test", id=1), C("Feito", True, id=2)]) == {
        1: "delivered", 2: "done"}
