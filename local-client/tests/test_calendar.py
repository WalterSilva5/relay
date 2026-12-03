"""Calendário de dias úteis: grade mensal, feriados, meta e ritmo."""
import pytest
from fastapi.testclient import TestClient

from relay.api.app import app
from relay.db.models import init_db
from relay.work_calendar import business_days, is_business_day, split_business_days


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


def test_dias_uteis_excluem_fim_de_semana_e_feriado():
    # dezembro/2026: 01 é terça; 25 (sexta) como feriado cai fora uma vez só
    dias = business_days(2026, 12, set())
    assert "2026-12-05" not in dias  # sábado
    assert "2026-12-06" not in dias  # domingo
    assert "2026-12-01" in dias
    com_feriado = business_days(2026, 12, {"2026-12-25"})
    assert "2026-12-25" not in com_feriado
    assert len(com_feriado) == len(dias) - 1


def test_feriado_no_fim_de_semana_nao_desconta_dois():
    dias = business_days(2026, 12, {"2026-12-05"})  # sábado
    assert len(dias) == len(business_days(2026, 12, set()))
    assert not is_business_day(__import__("datetime").date(2026, 12, 25), {"2026-12-25"})
    assert is_business_day(__import__("datetime").date(2026, 12, 24), {"2026-12-25"})


def test_split_respeita_hoje():
    dias = ["2026-12-01", "2026-12-02", "2026-12-03"]
    antes, resto = split_business_days(dias, "2026-12-02")
    assert antes == ["2026-12-01"]
    assert resto == ["2026-12-02", "2026-12-03"]


def test_mes_invalido_erro_400(client):
    assert client.get("/api/calendar", params={"month": "2026-13"}).status_code == 400
    assert client.get("/api/calendar", params={"month": "hoje"}).status_code == 400


def test_grade_mensal_com_meta_feriado_e_lancamento(client):
    # meta de 160h
    r = client.put("/api/calendar/settings", json={"monthlyTargetHours": 160})
    assert r.status_code == 200
    assert r.json()["monthlyTargetSeconds"] == 160 * 3600

    # feriado 25/12
    r = client.post("/api/calendar/holidays", json={"date": "2026-12-25", "name": "Natal"})
    assert r.status_code == 201
    hid = r.json()["id"]
    # duplicado rejeita
    assert client.post("/api/calendar/holidays", json={"date": "2026-12-25"}).status_code == 400

    # lança 8h no dia 02/12 (quarta, dia útil)
    r = client.post("/api/timelogs", json={"seconds": 8 * 3600, "note": "foco", "date": "2026-12-02"})
    assert r.status_code == 200
    lid = r.json()["id"]

    d = client.get("/api/calendar", params={"month": "2026-12"}).json()
    assert d["month"] == "2026-12"
    assert d["targetSeconds"] == 160 * 3600
    assert d["workedSeconds"] == 8 * 3600
    assert d["businessDaysTotal"] == len(business_days(2026, 12, {"2026-12-25"}))
    assert d["plannedPerDaySeconds"] == d["targetSeconds"] / d["businessDaysTotal"]
    dia2 = next(x for x in d["days"] if x["date"] == "2026-12-02")
    assert dia2["seconds"] == 8 * 3600
    assert dia2["isBusinessDay"] is True
    assert len(dia2["logs"]) == 1
    dia25 = next(x for x in d["days"] if x["date"] == "2026-12-25")
    assert dia25["isHoliday"] is True and dia25["isBusinessDay"] is False

    # edita o lançamento e remove o feriado
    assert client.patch(f"/api/timelogs/{lid}", json={"seconds": 3600}).status_code == 200
    assert client.delete(f"/api/calendar/holidays/{hid}").status_code == 200
    d2 = client.get("/api/calendar", params={"month": "2026-12"}).json()
    assert d2["workedSeconds"] == 3600
    assert d2["businessDaysTotal"] == len(business_days(2026, 12, set()))


def test_data_invalida_no_lancamento(client):
    r = client.post("/api/timelogs", json={"seconds": 60, "date": "02/12/2026"})
    assert r.status_code == 400
    r = client.post("/api/timelogs", json={"seconds": 60, "date": "2026-12-32"})
    assert r.status_code == 400
