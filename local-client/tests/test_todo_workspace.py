"""TODOs são isolados por workspace; trocar de workspace troca o banco."""
import pytest
from fastapi.testclient import TestClient

from relay import config
from relay.api.app import app
from relay.db.models import init_db


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "workspaces")
    config.save_config({})
    a = config.create_workspace("Alpha")
    b = config.create_workspace("Beta")
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    config.set_active_workspace(a["id"])
    m._active_db_path = config.get_workspace_db_path(a["id"])
    init_db(m._active_db_path)
    yield a, b
    m._engine = None
    m._SessionLocal = None


def test_todos_isolados_por_workspace(env):
    a, b = env
    with TestClient(app) as c:
        r = c.post("/api/todos", json={"text": "TODO do Alpha"})
        assert r.status_code == 200
        assert [t["text"] for t in c.get("/api/todos").json()] == ["TODO do Alpha"]
        # respostas de API não podem ser cacheadas entre trocas de workspace
        assert "no-store" in c.get("/api/todos").headers.get("cache-control", "")

        # troca para Beta: não pode ver os TODOs do Alpha
        assert c.post("/api/workspaces/active", json={"id": b["id"]}).status_code == 200
        assert c.get("/api/todos").json() == []
        assert c.get("/api/todos/summary").json()["pending"] == 0
        c.post("/api/todos", json={"text": "TODO do Beta"})
        assert [t["text"] for t in c.get("/api/todos").json()] == ["TODO do Beta"]

        # workspace inexistente é rejeitado e mantém o atual
        assert c.post("/api/workspaces/active", json={"id": "nao-existe"}).status_code == 404
        assert [t["text"] for t in c.get("/api/todos").json()] == ["TODO do Beta"]

        # voltar para Alpha restaura os TODOs do Alpha, sem os do Beta
        assert c.post("/api/workspaces/active", json={"id": a["id"]}).status_code == 200
        assert [t["text"] for t in c.get("/api/todos").json()] == ["TODO do Alpha"]
