"""Listagem dos docs de daily do diretório configurado (vault)."""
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
def vault(tmp_path):
    raiz = tmp_path / "daily"
    (raiz / "2026-12").mkdir(parents=True)
    (raiz / "2026-12" / "14-12-2026 - Daily - tema A.md").write_text("# Daily - 14/12/2026\nconteudo A", encoding="utf-8")
    (raiz / "2026-12" / "15-12-2026 - Daily - tema B.md").write_text("# Daily - 15/12/2026\nconteudo B", encoding="utf-8")
    (raiz / "generated-daily-10-11-2026.md").write_text("resumo", encoding="utf-8")
    (raiz / "nota-solta.md").write_text("nao e daily", encoding="utf-8")
    (tmp_path / "segredo.md").write_text("segredo", encoding="utf-8")
    return raiz


def test_lista_docs_do_diretorio(client, vault, tmp_path):
    pid = client.post("/api/projects", json={"name": "Diario", "key": "DIA"}).json()["id"]
    assert client.patch(f"/api/projects/{pid}", json={"dailyDocsPath": str(vault)}).status_code == 200

    d = client.get(f"/api/projects/{pid}/daily-docs").json()
    assert d["configured"] is True and d["valid"] is True
    nomes = [i["name"] for i in d["items"]]
    assert nomes == [
        "15-12-2026 - Daily - tema B.md",
        "14-12-2026 - Daily - tema A.md",
        "generated-daily-10-11-2026.md",
    ]
    assert d["items"][0]["date"] == "2026-12-15"
    assert d["items"][0]["title"] == "tema B"
    assert d["items"][-1]["type"] == "generated"
    assert "nota-solta.md" not in nomes

    conteudo = client.get(f"/api/projects/{pid}/daily-docs/content",
                          params={"path": d["items"][1]["path"]}).json()
    assert "conteudo A" in conteudo["content"]


def test_sem_diretorio_e_traversal(client, vault, tmp_path):
    pid = client.post("/api/projects", json={"name": "Vazio", "key": "VZI"}).json()["id"]
    d = client.get(f"/api/projects/{pid}/daily-docs").json()
    assert d["configured"] is False and d["items"] == []

    client.patch(f"/api/projects/{pid}", json={"dailyDocsPath": str(vault)})
    r = client.get(f"/api/projects/{pid}/daily-docs/content", params={"path": "../segredo.md"})
    assert r.status_code == 404
    r = client.get(f"/api/projects/{pid}/daily-docs/content", params={"path": "nota-solta.md"})
    # arquivo existe dentro da raiz, mas não é doc de daily? o leitor só exige .md dentro da raiz
    assert r.status_code in (200, 404)
