"""Para Hoje: briefing de abertura, plano, itens, horários e lembretes."""
from datetime import date, datetime, timedelta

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


def test_parse_linhas_com_horario():
    from relay.today import parse_linhas

    itens = parse_linhas("14:00 Reunião com time\n- 14h Daily\nRevisar PR às 09:30\nItem sem hora")
    assert itens == [
        {"text": "Reunião com time", "time": "14:00"},
        {"text": "Daily", "time": "14:00"},
        {"text": "Revisar PR", "time": "09:30"},
        {"text": "Item sem hora", "time": ""},
    ]


def _projeto_com_pendencias(client):
    pid = client.post("/api/projects", json={"name": "Hoje", "key": "HOJ"}).json()["id"]
    cols = {c["name"]: c["id"] for c in client.get(f"/api/projects/{pid}/columns").json()}
    ontem = (date.today() - timedelta(days=1)).isoformat()
    hoje = date.today().isoformat()
    atrasada = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["Fazendo"], "title": "corrigir caixa",
        "dueDate": f"{ontem}T12:00:00",
    }).json()
    de_hoje = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["Fazendo"], "title": "revisar PR",
        "dueDate": f"{hoje}T18:00:00",
    }).json()
    andamento = client.post("/api/tasks", json={
        "projectId": pid, "columnId": cols["Fazendo"], "title": "ajustar relatório",
    }).json()
    todo = client.post("/api/todos", json={
        "text": "enviar status", "dueAt": f"{hoje}T10:00:00",
    }).json()
    return pid, atrasada, de_hoje, andamento, todo


def test_briefing_sugere_e_marca_visto(client):
    pid, atrasada, de_hoje, andamento, todo = _projeto_com_pendencias(client)

    b = client.get("/api/today/briefing", params={"projectId": pid}).json()
    assert b["shouldAsk"] is True
    assert b["questions"] and b["suggestions"]
    por_chave = {s["key"]: s for s in b["suggestions"]}
    assert por_chave[f"task:{atrasada['code']}"]["urgent"] is True
    assert "venceu" in por_chave[f"task:{atrasada['code']}"]["reason"]
    assert por_chave[f"task:{de_hoje['code']}"]["reason"] == "vence hoje"
    assert por_chave[f"task:{andamento['code']}"]["checked"] is False
    assert por_chave[f"todo:{todo['id']}"]["time"] == "10:00"

    # monta o plano: 2 sugestões + 1 item manual com horário
    itens = [
        {"text": f"{atrasada['code']} {atrasada['title']}", "source": "board",
         "taskCode": atrasada["code"], "projectId": pid},
        {"text": f"{de_hoje['code']} {de_hoje['title']}", "source": "board",
         "taskCode": de_hoje["code"], "projectId": pid},
        {"text": "Reunião com o time", "time": "14:00", "source": "manual"},
    ]
    r = client.post("/api/today/plan", json={"projectId": pid, "items": itens})
    assert r.status_code == 200, r.text
    dados = r.json()
    assert dados["created"] == 3
    assert len(dados["items"]) == 3

    # segunda leitura no mesmo dia não pergunta de novo
    b2 = client.get("/api/today/briefing", params={"projectId": pid}).json()
    assert b2["shouldAsk"] is False
    # force reabre (ex.: botão de abrir o resumo)
    b3 = client.get("/api/today/briefing", params={"projectId": pid, "force": "true"}).json()
    assert b3["shouldAsk"] is True


def test_itens_crud_horario_e_lembrete(client):
    agora = datetime.now()
    hhmm = agora.strftime("%H:%M")
    r = client.post("/api/today/items", json={"text": "Daily", "time": hhmm})
    assert r.status_code == 200
    item = r.json()
    assert item["time"] == hhmm

    # vencido agora (horário <= agora) aparece em /due
    due = client.get("/api/today/due").json()["items"]
    assert any(i["id"] == item["id"] for i in due)

    # adiar move o horário para frente e o item sai do /due
    s = client.post(f"/api/today/items/{item['id']}/snooze", json={"minutes": 10}).json()
    assert s["time"] > hhmm or s["date"] > agora.date().isoformat()
    assert all(i["id"] != item["id"] for i in client.get("/api/today/due").json()["items"])

    # concluir e listar
    p = client.patch(f"/api/today/items/{item['id']}", json={"done": True}).json()
    assert p["done"] is True
    lista = client.get("/api/today/items").json()
    assert lista["counts"]["done"] == 1
    assert client.delete(f"/api/today/items/{item['id']}").status_code == 200


def test_pendencias_de_dias_anteriores_e_trazer(client):
    ontem = (date.today() - timedelta(days=1)).isoformat()
    antigo = client.post("/api/today/items", json={
        "text": "ficou de ontem", "date": ontem,
    }).json()
    lista = client.get("/api/today/items").json()
    assert any(i["id"] == antigo["id"] for i in lista["pendingPrevious"])

    # traz para hoje via PATCH de data
    movido = client.patch(f"/api/today/items/{antigo['id']}", json={"date": date.today().isoformat()}).json()
    assert movido["date"] == date.today().isoformat()
    assert client.get("/api/today/items").json()["pendingPrevious"] == []


def test_lembrete_do_sistema_uma_vez_por_item(client):
    from relay.db.models import get_session
    from relay.today import lembrar_pendentes

    agora = datetime.now()
    hhmm = agora.strftime("%H:%M")
    criado = client.post("/api/today/items", json={"text": "Deploy", "time": hhmm}).json()

    enviados = []
    s = get_session()
    try:
        res = lembrar_pendentes(s, agora, notify=enviados.append)
        assert len(res) == 1 and "Deploy" in enviados[0]
        # segunda chamada não repete
        assert lembrar_pendentes(s, agora, notify=enviados.append) == []
    finally:
        s.close()

    # item já feito não é lembrado
    client.patch(f"/api/today/items/{criado['id']}", json={"done": True})
    s = get_session()
    try:
        assert lembrar_pendentes(s, agora, notify=enviados.append) == []
    finally:
        s.close()
