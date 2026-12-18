"""Atualização do board remoto (Azure) + PRs antes do briefing "Para Hoje"."""
from datetime import date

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


BOARD_URL = (
    "https://dev.azure.com/GrupoAvenida/VAR%203.0%20-%20Migra%C3%A7%C3%A3o%20GX"
    "/_boards/board/t/VAR%203.0%20-%20Migra%C3%A7%C3%A3o%20GX/Stories"
)


def test_parse_board_url():
    from relay.azure_sync import parse_board_url

    assert parse_board_url(BOARD_URL) == (
        "https://dev.azure.com/GrupoAvenida", "VAR 3.0 - Migração GX",
    )
    assert parse_board_url("") is None
    assert parse_board_url("https://exemplo.com") is None


def _projeto(client, com_url=True):
    pid = client.post("/api/projects", json={"name": "Remoto", "key": "REM"}).json()["id"]
    if com_url:
        assert client.patch(f"/api/projects/{pid}", json={"boardUrl": BOARD_URL}).status_code == 200
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    return pid, cols


def test_apply_items_move_cria_e_preserva_local(client):
    from relay.azure_sync import apply_items
    from relay.db.models import Project, get_session

    pid, cols = _projeto(client)
    card = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["Fazendo"], "title": "titulo antigo",
    }).json()
    local = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["Fazendo"], "title": "lembrete local", "isLocal": True,
    }).json()

    items = [
        {"id": card["number"], "fields": {
            "System.Title": "titulo novo", "System.State": "In Test",
            "System.Tags": "cliente; sprint-7",
        }},
        {"id": 9001, "fields": {"System.Title": "card novo", "System.State": "To do"}},
        {"id": local["number"], "fields": {"System.Title": "nao mexer", "System.State": "Done"}},
    ]
    s = get_session()
    try:
        projeto = s.query(Project).filter(Project.id == pid).first()
        r = apply_items(s, projeto, items)
    finally:
        s.close()

    assert r["created"] == 1 and r["updated"] == 1 and r["ignored"] == 1
    assert any(c["kind"] == "moved" and c["to"] == "In Test" for c in r["changes"])

    atual = client.get(f"/api/tasks/{card['code']}").json()
    assert atual["title"] == "titulo novo"
    assert atual["status"] == "In Test"
    assert {lb["name"] for lb in atual["labels"]} == {"cliente", "sprint-7"}

    # histórico registra o movimento vindo do Azure
    hist = client.get(f"/api/tasks/{card['code']}/history").json()
    assert any("In Test (Azure)" in str(item) for item in hist["timeline"])

    # tarefa local não foi tocada
    lembrete = client.get(f"/api/tasks/{local['code']}").json()
    assert lembrete["title"] == "lembrete local"


def test_pr_news_ignora_ja_revisado(client):
    from relay.azure_sync import pr_news
    from relay.db.models import PrReview, Project, get_session

    pid, _ = _projeto(client, com_url=False)
    prs = [
        {"pullRequestId": 77, "title": "fix caixa", "repository": {"name": "Var3.Service"}},
        {"pullRequestId": 78, "title": "novo endpoint", "repository": {"name": "Var3.Service"}},
    ]
    s = get_session()
    try:
        projeto = s.query(Project).filter(Project.id == pid).first()
        s.add(PrReview(project_id=pid, pr_number=77, verdict="APROVAR",
                       review_date=date.today(), pr_title="fix caixa"))
        s.commit()
        novos = pr_news(s, projeto, prs)
    finally:
        s.close()
    assert [p["id"] for p in novos] == [78]


def test_briefing_atualiza_remoto_antes_de_sugerir(client, monkeypatch):
    import relay.azure_sync as az

    pid, cols = _projeto(client)
    card = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["Fazendo"], "title": "vai para rework",
    }).json()

    monkeypatch.setattr(az, "fetch_work_items", lambda org, projeto, timeout=60: (True, [
        {"id": card["number"], "fields": {
            "System.Title": "vai para rework", "System.State": "Rework", "System.Tags": "",
        }},
        {"id": 9100, "fields": {"System.Title": "card novo", "System.State": "To do"}},
    ]))
    monkeypatch.setattr(az, "fetch_prs", lambda org, projeto, timeout=45: (True, [
        {"pullRequestId": 88, "title": "fix desconto",
         "repository": {"name": "Var3.Service"},
         "createdBy": {"displayName": "Ana"}},
    ]))

    b = client.get("/api/today/briefing", params={"projectId": pid}).json()
    assert b["remote"]["ok"] is True
    assert b["remote"]["updated"] >= 1 and b["remote"]["created"] == 1
    assert b["remote"]["movements"] and b["remote"]["movements"][0]["to"] == "Rework"
    chaves = {s["key"]: s for s in b["suggestions"]}
    assert f"move:{card['code']}" in chaves
    assert "Rework" in chaves[f"move:{card['code']}"]["reason"]
    assert any(k.startswith("pr:") and "fix desconto" in s["text"] for k, s in chaves.items())

    # card local foi atualizado pelo sync
    assert client.get(f"/api/tasks/{card['code']}").json()["status"] == "Rework"

    # sem refresh não consulta o remoto (monkeypatch explodiria se chamasse)
    monkeypatch.setattr(az, "fetch_work_items", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não devia chamar")))
    b2 = client.get("/api/today/briefing", params={
        "projectId": pid, "refresh": "false", "force": "true",
    }).json()
    assert b2["remote"] is None


def test_briefing_sem_url_remota_nao_quebra(client):
    pid, _ = _projeto(client, com_url=False)
    b = client.get("/api/today/briefing", params={"projectId": pid}).json()
    assert b["shouldAsk"] is True
    assert b["remote"]["configured"] is False
