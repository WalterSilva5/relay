"""Meta do dia: gera uma vez por dia, salva em arquivo e cacheia por workspace."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from relay import config, day_goal
from relay.api.app import app
from relay.db.models import init_db


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "workspaces")
    config.save_config({})
    ws = config.create_workspace("Alvo")
    config.set_active_workspace(ws["id"])
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = config.get_workspace_db_path(ws["id"])
    init_db(m._active_db_path)
    yield ws["id"]
    m._engine = None
    m._SessionLocal = None


def _todo(client, texto, prioridade, hora="23:59", done=False):
    hoje = date.today().isoformat()
    td = client.post("/api/todos", json={
        "text": texto, "priorityNum": prioridade, "dueAt": f"{hoje}T{hora}:00",
    }).json()
    if done:
        client.patch(f"/api/todos/{td['id']}", json={"done": True})
    return td


def test_meta_gera_uma_vez_e_salva_arquivo(env):
    ws = env
    with TestClient(app) as c:
        _todo(c, "[GX->JAVA][VM] venda: fechar os testes do módulo y", 1, "09:00")
        _todo(c, "definir as tarefas da sequência", 2)
        _todo(c, "validar os itens x", 3, "16:00")

        r1 = c.get("/api/today/goal").json()
        assert r1["cached"] is False
        assert r1["workspace"] == ws
        assert r1["objetivo"] == (
            "Fechar os testes do módulo y no início do dia, definir as tarefas "
            "da sequência e validar os itens x no decorrer do dia."
        )
        arquivo = config.WORKSPACES_DIR / ws / "day_goal.json"
        assert arquivo.exists()
        salvo = arquivo.read_text()
        assert r1["objetivo"] in salvo
        assert date.today().isoformat() in salvo

        # segunda leitura usa o arquivo e NÃO regenera
        r2 = c.get("/api/today/goal").json()
        assert r2["cached"] is True
        assert r2["objetivo"] == r1["objetivo"]
        assert r2["generatedAt"] == r1["generatedAt"]

        # mudar os TODOs não altera a meta já gerada no dia
        _todo(c, "novo item urgente", 1)
        r3 = c.get("/api/today/goal").json()
        assert r3["cached"] is True
        assert r3["objetivo"] == r1["objetivo"]

        # force/refresh regenera
        r4 = c.get("/api/today/goal", params={"refresh": "true"}).json()
        assert r4["cached"] is False
        assert "novo item urgente" in r4["objetivo"]


def test_meta_gerada_sem_todos_e_refeita_quando_surgem(env):
    ws = env
    with TestClient(app) as c:
        r1 = c.get("/api/today/goal").json()
        assert r1["cached"] is False
        assert "Nenhum TODO" in r1["objetivo"]
        _todo(c, "primeiro item real", 1)
        r2 = c.get("/api/today/goal").json()
        assert r2["cached"] is False
        assert r2["objetivo"].startswith("Primeiro item real")
        r3 = c.get("/api/today/goal").json()
        assert r3["cached"] is True and r3["generatedAt"] == r2["generatedAt"]


def test_meta_e_por_workspace(env):
    ws_a = env
    with TestClient(app) as c:
        _todo(c, "Item do Alpha", 1)
        c.get("/api/today/goal")
        b = config.create_workspace("Beta")
        assert c.post("/api/workspaces/active", json={"id": b["id"]}).status_code == 200
        r = c.get("/api/today/goal").json()
        assert r["cached"] is False
        assert r["workspace"] == b["id"]
        assert "Nenhum TODO" in r["objetivo"]
        assert (config.WORKSPACES_DIR / b["id"] / "day_goal.json").exists()
        assert (config.WORKSPACES_DIR / ws_a / "day_goal.json").exists()
