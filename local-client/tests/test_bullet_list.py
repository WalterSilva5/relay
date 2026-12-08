"""Bullet list de registro: geração, rodapé do daily e time no weekly."""
from __future__ import annotations

import io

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


@pytest.fixture(autouse=True)
def sem_ia(monkeypatch):
    """Força o resumo por regras: determinístico e rápido (sem LLM)."""
    import relay.bullet_list as b

    def indisponivel(*a, **k):
        raise RuntimeError("sem provedor nos testes")

    monkeypatch.setattr(b, "_via_llm", indisponivel)


@pytest.fixture
def projeto(client):
    pid = client.post("/api/projects", json={"name": "Bullets", "key": "BLT"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    return pid, cols


def _task(client, pid, col, title, **kw):
    body = {"projectId": pid, "columnId": col, "title": title}
    body.update(kw)
    r = client.post("/api/tasks", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_gera_bullet_do_dia(client, projeto):
    """Heurística cita concluídos/movidos do dia (determinístico)."""
    pid, cols = projeto
    feita = _task(client, pid, cols["A fazer"], "corrigir login")
    assert client.post(f"/api/tasks/{feita['code']}/move",
                       json={"columnId": cols["Feito"], "note": "movimento de teste"}).status_code == 200
    _task(client, pid, cols["A fazer"], "começar checkout")

    r = client.post("/api/bullet-list", json={
        "projectId": pid, "inputs": {"foco": "fechar o caixa"},
    })
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["engine"] == "heuristic"
    assert d["hasContent"] is True
    texto = "\n".join(f"{k}: {' | '.join(v)}" for k, v in d["groups"].items())
    assert feita["code"] in texto
    assert "fechar o caixa" in texto


def test_sem_provedor_cai_no_heuristic(client, projeto, monkeypatch):
    import relay.bullet_list as b

    def indisponivel(*a, **k):
        raise RuntimeError("sem provedor nos testes")

    monkeypatch.setattr(b, "_via_llm", indisponivel)
    pid, cols = projeto
    feita = _task(client, pid, cols["A fazer"], "corrigir login")
    assert client.post(f"/api/tasks/{feita['code']}/move",
                       json={"columnId": cols["Feito"], "note": "movimento de teste"}).status_code == 200

    r = client.post("/api/bullet-list", json={"projectId": pid})
    assert r.status_code == 200, r.text
    assert r.json()["engine"] == "heuristic"
    grupos = r.json()["groups"]
    assert any(feita["code"] in l for ls in grupos.values() for l in ls)


def test_time_vai_para_analise_semanal(client, projeto):
    """inputs.time salva TEAM e aparece no markdown semanal."""
    pid, cols = projeto
    _task(client, pid, cols["Feito"], "pronta")

    r = client.post("/api/bullet-list", json={
        "projectId": pid, "inputs": {"time": "Moises travado no DBA"},
    })
    assert r.status_code == 200, r.text
    assert r.json()["teamNoteSaved"] is True

    r = client.get(f"/api/projects/{pid}/team/weekly/export")
    assert r.status_code == 200, r.text
    assert "Comentários sobre o time" in r.text
    assert "Moises travado no DBA" in r.text


def test_time_exige_projeto(client):
    """Sem projeto não há onde salvar o comentário de time (avisa, não quebra)."""
    r = client.post("/api/bullet-list", json={"inputs": {"time": "algo"}})
    assert r.status_code == 200, r.text
    assert r.json()["teamNoteSaved"] is False


def test_daily_export_traz_bullet_no_rodape(client, projeto):
    pid, cols = projeto
    feita = _task(client, pid, cols["A fazer"], "corrigir login")
    assert client.post(f"/api/tasks/{feita['code']}/move",
                       json={"columnId": cols["Feito"], "note": "movimento de teste"}).status_code == 200
    client.post(f"/api/projects/{pid}/daily",
                json={"body": "foco no caixa", "kind": "WORK"})

    from datetime import date
    r = client.get(f"/api/projects/{pid}/daily/export",
                   params={"date": date.today().isoformat()})
    assert r.status_code == 200, r.text
    assert "## Bullet list do dia" in r.text
    assert feita["code"] in r.text


def test_kind_team_aceito_no_daily(client, projeto):
    pid, _cols = projeto
    r = client.post(f"/api/projects/{pid}/daily",
                    json={"body": "time bem", "kind": "TEAM"})
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "TEAM"


def test_bullet_projeto_inexistente(tmp_path):
    from relay.db.models import init_db as _init
    import relay.db.models as m

    db_path = str(tmp_path / "t404.db")
    _init(db_path)
    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    _init(db_path)
    try:
        with TestClient(app) as c:
            assert c.post("/api/bullet-list", json={"projectId": 9999}).status_code == 404
    finally:
        m._engine = None
        m._SessionLocal = None
