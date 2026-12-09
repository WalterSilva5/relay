"""Rotina de início do dia: roda uma vez por workspace/dia e é idempotente."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from relay import config
from relay.api.app import app
from relay.db.models import init_db


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)

    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    config.save_config({})
    ws = config.create_workspace("Rotina")
    config.set_active_workspace(ws["id"])

    with TestClient(app) as c:
        yield c, ws["id"], tmp_path
    m._engine = None
    m._SessionLocal = None


def _projeto_com_movimento(client):
    pid = client.post("/api/projects", json={"name": "Rotina", "key": "ROT"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    t = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["A fazer"], "title": "rotina do dia",
    }).json()
    client.post(f"/api/tasks/{t['code']}/move", json={
        "columnId": cols["Fazendo"], "note": "iniciando",
    })
    return pid


def test_roda_uma_vez_por_dia_e_marca_estado(ambiente):
    client, ws_id, tmp_path = ambiente
    _projeto_com_movimento(client)

    from relay.daily_startup import run, status

    primeiro = run(force=True)
    assert primeiro["skipped"] is False
    assert primeiro["ranToday"] is True

    estado = json.loads((tmp_path / "workspaces" / ws_id / "daily_startup.json").read_text())
    assert estado["date"] == date.today().isoformat()
    assert len(estado["projects"]) >= 1

    # segunda execução no mesmo dia não refaz
    segundo = run()
    assert segundo["skipped"] is True
    assert status()["ranToday"] is True


def test_api_dispara_e_consulta(ambiente):
    client, ws_id, _ = ambiente
    _projeto_com_movimento(client)

    r = client.get("/api/daily-startup/status")
    assert r.status_code == 200
    assert r.json()["workspace"] == ws_id
