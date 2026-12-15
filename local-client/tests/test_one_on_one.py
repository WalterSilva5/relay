"""Módulo 1:1: pessoas, encontros, checklists e documentos por pessoa."""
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


@pytest.fixture
def docs(tmp_path):
    pasta = tmp_path / "um-a-um" / "jeferson"
    pasta.mkdir(parents=True)
    (pasta / "rascunho-pdi-jeferson-12-2026.md").write_text(
        "# PDI\nMetas: Genexus e simplificação.", encoding="utf-8"
    )
    return pasta


def _pessoa(client, docs, lider=True):
    r = client.post("/api/people", json={
        "name": "Jeferson", "role": "Desenvolvedor", "isLeader": lider,
        "docDir": str(docs),
    })
    assert r.status_code == 200, r.text
    return r.json()


def test_pessoa_e_diretorio_por_pessoa(client, docs):
    p = _pessoa(client, docs)
    assert p["docDirValid"] is True
    assert [x["name"] for x in client.get("/api/people").json()] == ["Jeferson"]

    # documento do diretório aparece e pode ser lido
    lista = client.get(f"/api/people/{p['id']}/docs").json()
    assert lista["valid"] is True
    assert any(i["name"].startswith("rascunho-pdi") for i in lista["items"])
    texto = client.get(f"/api/people/{p['id']}/docs/rascunho-pdi-jeferson-12-2026.md").json()
    assert "Genexus" in texto["content"]
    # traversal não escapa do diretório
    assert client.get(f"/api/people/{p['id']}/docs/..%2f..%2fetc%2fpasswd").status_code == 404


def test_diretorio_invalido_e_rejeitado(client, tmp_path):
    r = client.post("/api/people", json={"name": "X", "docDir": str(tmp_path / "nao-existe")})
    assert r.status_code == 400


def test_encontro_com_checklist_padrao(client, docs):
    p = _pessoa(client, docs)
    r = client.post(f"/api/people/{p['id']}/one-on-ones", json={"date": "2026-12-12"})
    assert r.status_code == 200
    m = r.json()
    assert m["mode"] == "LEAD"  # pessoa marcada como liderada por você
    assert len(m["checklist"]) >= 10
    assert all("done" in item for item in m["checklist"])

    # marca um item e salva notas
    checklist = [dict(x) for x in m["checklist"]]
    checklist[0]["done"] = True
    r = client.patch(f"/api/one-on-ones/{m['id']}", json={
        "checklist": checklist, "notes": "Foco em PDI e Genexus.",
    })
    assert r.status_code == 200
    assert r.json()["checklist"][0]["done"] is True
    assert r.json()["notes"].startswith("Foco")


def test_plano_e_analise_geram_documentos(client, docs, monkeypatch):
    import relay.api.ext_one_on_one as ext

    p = _pessoa(client, docs)
    m = client.post(f"/api/people/{p['id']}/one-on-ones", json={"date": "2026-12-12"}).json()

    monkeypatch.setattr(ext, "gerar_plano", lambda pessoa, encontro, docs, **k: "# Plano — 1:1 com Jeferson\n6 blocos")
    r = client.post(f"/api/one-on-ones/{m['id']}/plan")
    assert r.status_code == 200, r.text
    assert "6 blocos" in r.json()["plan"]
    plano = docs / f"plano-1-1-jeferson-{date.fromisoformat(m['date']).strftime('%m-%Y')}.md"
    assert plano.exists() and "6 blocos" in plano.read_text()

    client.patch(f"/api/one-on-ones/{m['id']}", json={"notes": "Conversa sobre PDI e metas."})
    monkeypatch.setattr(ext, "gerar_analise", lambda pessoa, encontro, docs, material, **k: "# Análise\nAcordos: metas 2027")
    r = client.post(f"/api/one-on-ones/{m['id']}/analyze", json={})
    assert r.status_code == 200, r.text
    assert "Acordos" in r.json()["analysis"]
    analise = docs / f"analise-1-1-jeferson-{date.fromisoformat(m['date']).strftime('%m-%Y')}.md"
    assert analise.exists()


def test_analise_sem_material_e_rejeitada(client, docs):
    p = _pessoa(client, docs)
    m = client.post(f"/api/people/{p['id']}/one-on-ones", json={"date": "2026-12-12"}).json()
    r = client.post(f"/api/one-on-ones/{m['id']}/analyze", json={})
    assert r.status_code == 400


def test_gravacao_1a1_anexa_ao_encontro(client, docs):
    from relay.db.models import Recording, get_session

    p = _pessoa(client, docs)
    s = get_session()
    try:
        r = Recording(
            title="1:1 Jeferson", kind="one_on_one", person_id=p["id"],
            transcript="fala do jeferson", markdown="# Análise\nAcordos",
        )
        s.add(r)
        s.commit()
        s.refresh(r)
        rec_id = r.id
    finally:
        s.close()

    d = client.get(f"/api/recordings/{rec_id}").json()
    assert d["contextMode"] == "one_on_one"
    assert d["personName"] == "Jeferson"

    r1 = client.post(f"/api/recordings/{rec_id}/to-one-on-one")
    assert r1.status_code == 200, r1.text
    encontro = client.get(f"/api/one-on-ones/{r1.json()['oneOnOneId']}").json()
    assert encontro["transcript"] == "fala do jeferson"
    assert "Acordos" in encontro["analysis"]

    # idempotente: mesma gravação cai no mesmo encontro do dia
    r2 = client.post(f"/api/recordings/{rec_id}/to-one-on-one")
    assert r2.json()["oneOnOneId"] == r1.json()["oneOnOneId"]


def test_gravacao_sem_pessoa_nao_anexa(client):
    from relay.db.models import Recording, get_session

    s = get_session()
    try:
        r = Recording(title="workshop", kind="meeting", transcript="x")
        s.add(r)
        s.commit()
        s.refresh(r)
        rec_id = r.id
    finally:
        s.close()
    assert client.post(f"/api/recordings/{rec_id}/to-one-on-one").status_code == 400
