"""Lembretes por horário focados nos TODOs (config, notificação e card)."""
from datetime import date, datetime, time as dtime

import pytest
from fastapi.testclient import TestClient

from relay import reminders
from relay.api.app import app
from relay.db.models import init_db


@pytest.fixture
def client(tmp_path, monkeypatch):
    from relay import config

    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "ws")
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "cfg.json")
    config.save_config({})
    ws = config.create_workspace("T")
    config.set_active_workspace(ws["id"])

    db_path = str(tmp_path / "test.db")
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)
    with TestClient(app) as c:
        c.workspace_id = ws["id"]
        yield c
    m._engine = None
    m._SessionLocal = None


def test_padroes_cobrem_almoco_e_finalizacao(client):
    cfg = client.get("/api/settings/reminders").json()
    assert cfg["enabled"] is True
    por_id = {i["id"]: i for i in cfg["items"]}
    assert por_id["inicio-dia"]["time"] == "09:00"
    assert por_id["almoco"]["time"] == "12:00"
    assert "almoç" in por_id["almoco"]["message"].lower()
    assert "manhã" in por_id["almoco"]["message"].lower()
    assert por_id["fechamento"]["time"] == "17:00"
    msg = (por_id["fechamento"]["title"] + " " + por_id["fechamento"]["message"]).lower()
    assert "finalização" in msg and "amanhã" in msg


def test_salvar_config_valida_horario(client):
    r = client.put("/api/settings/reminders", json={
        "enabled": True,
        "items": [
            {"id": "cafe", "time": "10:30", "title": "Café", "message": "Respirar", "enabled": True},
            {"id": "x", "time": "25:99", "title": "Ruim"},
        ],
    })
    assert r.status_code == 400
    r = client.put("/api/settings/reminders", json={
        "enabled": False,
        "items": [
            {"id": "cafe", "time": "10:30", "title": "Café", "message": "Respirar", "enabled": True},
        ],
    })
    assert r.status_code == 200
    cfg = r.json()
    assert cfg["enabled"] is False
    assert cfg["items"] == [{
        "id": "cafe", "time": "10:30", "title": "Café", "message": "Respirar", "enabled": True,
    }]
    assert client.get("/api/settings/reminders").json() == cfg


def test_notificacao_uma_vez_com_resumo_de_todos(client):
    hoje = date.today().isoformat()
    td = client.post("/api/todos", json={
        "text": "Revisar o caixa", "priorityNum": 1,
        "dueAt": f"{hoje}T23:59:00", "tags": "para-hoje",
    }).json()
    enviados = []

    def fake_notify(titulo, corpo):
        enviados.append((titulo, corpo))

    ws = client.workspace_id
    manha = datetime.combine(date.today(), dtime(9, 0))
    meio_dia = datetime.combine(date.today(), dtime(12, 0))
    tarde = datetime.combine(date.today(), dtime(17, 0))

    # 09:00 -> planejar o dia (resumo dos TODOs)
    r = reminders.notify_due(now=manha, ws_id=ws, notify=fake_notify)
    assert [x["id"] for x in r] == ["inicio-dia"]
    assert len(enviados) == 1
    assert "TODOs abertos hoje: 1" in enviados[0][1]
    assert td["code"] in enviados[0][1]

    # repetir no mesmo dia não notifica de novo
    assert reminders.notify_due(now=manha, ws_id=ws, notify=fake_notify) == []
    assert reminders.notify_due(now=meio_dia, ws_id=ws, notify=fake_notify)[0]["id"] == "almoco"
    assert reminders.notify_due(now=tarde, ws_id=ws, notify=fake_notify)[0]["id"] == "fechamento"
    assert len(enviados) == 3
    assert "almoç" in enviados[1][1].lower()
    assert "amanhã" in enviados[2][1].lower()


def test_fora_da_janela_nao_dispara(client):
    ws = client.workspace_id
    enviados = []
    # 15h: o lembrete das 12h já expirou (janela de 2h) e o das 17h ainda não chegou
    assert reminders.notify_due(
        now=datetime.combine(date.today(), dtime(15, 0)),
        ws_id=ws, notify=lambda t, c: enviados.append((t, c)),
    ) == []
    assert enviados == []
    # due também não mostra nada nesse horário
    assert reminders.due(now=datetime.combine(date.today(), dtime(15, 0)), ws_id=ws)["items"] == []


def test_due_e_dismiss_pelo_app(client):
    ws = client.workspace_id
    hoje = date.today().isoformat()
    client.post("/api/todos", json={
        "text": "Item de hoje", "priorityNum": 2, "dueAt": f"{hoje}T23:59:00",
    })
    agora = datetime.now()
    hhmm = agora.strftime("%H:%M")
    client.put("/api/settings/reminders", json={
        "enabled": True,
        "items": [{"id": "teste", "time": hhmm, "title": "Teste", "message": "Olhar TODOs", "enabled": True}],
    })
    d = client.get("/api/reminders/due").json()
    assert [i["id"] for i in d["items"]] == ["teste"]
    assert d["todos"]["open"] >= 1
    assert d["todos"]["items"][0]["code"].startswith("RTD-")

    r = client.post("/api/reminders/teste/dismiss")
    assert r.status_code == 200 and r.json()["ok"] is True
    assert client.get("/api/reminders/due").json()["items"] == []


def test_config_desligada_nao_dispara_nem_lista(client):
    client.put("/api/settings/reminders", json={"enabled": False, "items": reminders.DEFAULTS})
    ws = client.workspace_id
    enviados = []
    assert reminders.notify_due(
        now=datetime.combine(date.today(), dtime(12, 0)),
        ws_id=ws, notify=lambda t, c: enviados.append((t, c)),
    ) == []
    assert enviados == []
    assert reminders.due(now=datetime.combine(date.today(), dtime(12, 0)), ws_id=ws)["items"] == []
