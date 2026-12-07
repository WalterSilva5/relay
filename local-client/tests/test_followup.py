"""Acompanhamento geral (IA): geração diária, cache do dia e refresh.

Sem provedor de IA no ambiente de teste, a geração cai no resumo por
regras (heuristic) — determinístico e rápido.
"""
from __future__ import annotations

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
    import relay.followup as F

    def indisponivel(*a, **k):
        raise RuntimeError("sem provedor nos testes")

    monkeypatch.setattr(F, "_via_llm", indisponivel)


@pytest.fixture
def projeto(client):
    pid = client.post("/api/projects", json={"name": "Acomp", "key": "ACP"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    return pid, cols


def _task(client, pid, col, title, **kw):
    body = {"projectId": pid, "columnId": col, "title": title, "assignee": "Dev"}
    body.update(kw)
    r = client.post("/api/tasks", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_get_gera_e_cacheia_no_dia(client, projeto):
    pid, cols = projeto
    _task(client, pid, cols["A fazer"], "pendente")
    _task(client, pid, cols["Fazendo"], "andamento")

    r1 = client.get(f"/api/projects/{pid}/followup")
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["cached"] is False
    assert d1["engine"] == "heuristic"
    assert "Finalizados" in d1["summary"]
    assert "Pendências" in d1["summary"]

    r2 = client.get(f"/api/projects/{pid}/followup")
    assert r2.json()["cached"] is True
    assert r2.json()["summary"] == d1["summary"]

    # uma linha por projeto/dia
    from relay.db.models import ProjectFollowup, get_session
    s = get_session()
    try:
        n = s.query(ProjectFollowup).filter(ProjectFollowup.project_id == pid).count()
        assert n == 1
    finally:
        s.close()


def test_refresh_regrava_mesmo_no_dia(client, projeto):
    pid, cols = projeto
    _task(client, pid, cols["A fazer"], "pendente")
    antes = client.get(f"/api/projects/{pid}/followup").json()["summary"]
    assert "config" not in antes

    novo = _task(client, pid, cols["Fazendo"], "novo em andamento")
    lb = client.post("/api/labels", json={"name": "config"}).json()
    assert client.post(f"/api/labels/{lb['id']}/tasks/{novo['id']}").status_code == 200
    depois = client.get(f"/api/projects/{pid}/followup", params={"refresh": "true"}).json()
    assert depois["cached"] is False
    assert depois["summary"] != antes
    assert "config" in depois["summary"]

    from relay.db.models import ProjectFollowup, get_session
    s = get_session()
    try:
        assert s.query(ProjectFollowup).filter(ProjectFollowup.project_id == pid).count() == 1
    finally:
        s.close()


def test_followup_404_para_projeto_inexistente(client):
    assert client.get("/api/projects/9999/followup").status_code == 404


def test_heuristic_menciona_parados_e_vencidos(client, projeto):
    """Resumo por regras cita os pontos de atenção (determinístico)."""
    from datetime import datetime, timedelta

    from relay.followup import get_followup
    from relay.db.models import get_session

    pid, cols = projeto
    passado = (datetime.utcnow() - timedelta(days=2)).isoformat()
    _task(client, pid, cols["Fazendo"], "travada", dueDate=passado)
    _task(client, pid, cols["A fazer"], "backlog")

    s = get_session()
    try:
        d = get_followup(s, pid, use_ai=False)
    finally:
        s.close()
    assert d["engine"] == "heuristic"
    assert "travada" in d["summary"]
    assert d["cached"] is False


def test_sem_provedor_cai_no_heuristic(client, projeto):
    """Sem IA configurada, o endpoint responde com regras (não 500)."""
    pid, cols = projeto
    _task(client, pid, cols["Feito"], "pronta")
    r = client.get(f"/api/projects/{pid}/followup")
    assert r.status_code == 200, r.text
    assert r.json()["engine"] == "heuristic"
    assert r.json()["summary"]


def test_pdf_traz_acompanhamento_no_fim(client, projeto):
    import io

    from pypdf import PdfReader

    pid, cols = projeto
    _task(client, pid, cols["Fazendo"], "andamento")

    r = client.get(f"/api/projects/{pid}/metrics/export.pdf")
    assert r.status_code == 200
    texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "Acompanhamento geral" in texto


def test_nota_manual_salva_e_vira_contexto(client, projeto):
    """PUT/GET da anotação do dia; ela entra no resumo gerado."""
    pid, cols = projeto
    _task(client, pid, cols["Fazendo"], "andamento")

    r = client.get(f"/api/projects/{pid}/followup/note")
    assert r.status_code == 200, r.text
    assert r.json()["body"] == ""

    corpo = "foco em testar o caixa hoje; trava no DBA"
    r = client.put(f"/api/projects/{pid}/followup/note", json={"body": corpo})
    assert r.status_code == 200, r.text
    assert r.json()["body"] == corpo

    r = client.get(f"/api/projects/{pid}/followup/note")
    assert r.json()["body"] == corpo

    d = client.get(f"/api/projects/{pid}/followup", params={"refresh": "true"}).json()
    assert "trava no DBA" in d["summary"]

    # uma linha por projeto/dia
    from relay.db.models import ProjectFollowupNote, get_session
    s = get_session()
    try:
        n = s.query(ProjectFollowupNote).filter(ProjectFollowupNote.project_id == pid).count()
        assert n == 1
    finally:
        s.close()

    # segunda gravação no dia atualiza, não duplica
    client.put(f"/api/projects/{pid}/followup/note", json={"body": "outra"})
    s = get_session()
    try:
        assert s.query(ProjectFollowupNote).filter(ProjectFollowupNote.project_id == pid).count() == 1
    finally:
        s.close()


def test_nota_404_para_projeto_inexistente(client):
    assert client.get("/api/projects/9999/followup/note").status_code == 404
    assert client.put("/api/projects/9999/followup/note", json={"body": "x"}).status_code == 404
