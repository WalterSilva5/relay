"""Resumo do dia anterior por projeto (fatos + heurística/IA)."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from relay.api.app import app
from relay.db.models import init_db


@pytest.fixture
def client_db(tmp_path):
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
    pid = client.post("/api/projects", json={"name": "Briefing", "key": "BRF"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    t = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["A fazer"], "title": "fechar o caixa",
    }).json()
    assert client.post(f"/api/tasks/{t['code']}/move", json={
        "columnId": cols["Fazendo"], "note": "comecei a implementar",
    }).status_code == 200
    return pid, cols, t


def test_coleta_fatos_do_dia(client_db):
    from relay.daily_briefing import collect_facts
    from relay.db.models import Project, get_session

    pid, cols, t = _cenario(client_db)
    s = get_session()
    try:
        projeto = s.query(Project).filter(Project.id == pid).first()
        fatos = collect_facts(s, projeto, date.today())
        assert fatos["total_moves"] >= 1
        assert any(m["code"] == t["code"] for m in fatos["moved"])
        assert any(c["code"] == t["code"] for c in fatos["created"])
    finally:
        s.close()


def test_gera_e_persiste_resumo_sem_ia(client_db):
    from relay.daily_briefing import generate, get_briefings
    from relay.db.models import Project, get_session

    pid, cols, t = _cenario(client_db)
    s = get_session()
    try:
        projeto = s.query(Project).filter(Project.id == pid).first()
        b = generate(s, projeto, date.today(), use_ai=False)
        assert b["engine"] == "heuristic"
        assert t["code"] in b["summary"]
        assert "movimenta" in b["summary"].lower()

        # segunda chamada não regenera (mesmo id)
        b2 = generate(s, projeto, date.today(), use_ai=False)
        assert b2["id"] == b["id"]

        # refresh regrava
        b3 = generate(s, projeto, date.today(), use_ai=False, refresh=True)
        assert b3["id"] == b["id"]

        lista = get_briefings(s, date.today(), pid)
        assert len(lista) == 1
        assert lista[0]["projectKey"] == "BRF"
        assert lista[0]["projectName"] == "Briefing"
    finally:
        s.close()


def test_api_devolve_resumos(client_db):
    from relay.daily_briefing import generate
    from relay.db.models import Project, get_session

    pid, _, _ = _cenario(client_db)
    s = get_session()
    try:
        projeto = s.query(Project).filter(Project.id == pid).first()
        generate(s, projeto, date.today(), use_ai=False)
    finally:
        s.close()

    r = client_db.get("/api/daily-briefings", params={"date": date.today().isoformat()})
    assert r.status_code == 200
    dados = r.json()
    assert dados["date"] == date.today().isoformat()
    assert any(item["projectId"] == pid for item in dados["items"])


def test_dia_sem_movimento_nao_quebra(client_db):
    from relay.daily_briefing import collect_facts, heuristic_summary

    pid = client_db.post("/api/projects", json={"name": "Vazio", "key": "VZI"}).json()["id"]
    from relay.db.models import Project, get_session

    s = get_session()
    try:
        projeto = s.query(Project).filter(Project.id == pid).first()
        fatos = collect_facts(s, projeto, date.today() - timedelta(days=3))
        texto = heuristic_summary(fatos)
        assert "Sem movimentação" in texto
    finally:
        s.close()
