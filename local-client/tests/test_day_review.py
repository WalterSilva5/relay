"""Reflexão guiada do fechamento: perguntas a partir do doc + síntese."""
import pytest

from relay import config, day_closing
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
    ws = config.create_workspace("Trabalho")
    config.set_active_workspace(ws["id"])
    yield ws["id"]
    m._engine = None
    m._SessionLocal = None


def test_perguntas_sem_ia_caem_no_padrao(ambiente):
    from relay.day_review import gerar_perguntas

    d = gerar_perguntas("hoje fiz deploy e revisei PRs")
    assert d["engine"] == "heuristic"
    temas = [p["topic"] for p in d["questions"]]
    assert "Autocrítica" in temas and "Amanhã" in temas
    assert len(d["questions"]) == 4


def test_perguntas_vazias(ambiente):
    from relay.day_review import gerar_perguntas

    assert gerar_perguntas("   ") == {"questions": [], "engine": "empty"}


def test_sintese_sem_ia_organiza_respostas(ambiente):
    from relay.day_review import gerar_sintese

    r = gerar_sintese(
        "fiz deploy do caixa e travei no DBA",
        [{"id": "autocritica", "answer": "demorei a pedir ajuda"},
         {"id": "amanha", "answer": "MIG-1; revisar PR"}],
    )
    assert r["engine"] == "heuristic"
    assert "## Autocrítica" in r["closing"]
    assert "demorei a pedir ajuda" in r["closing"]
    assert "- MIG-1" in r["closing"]


def test_api_fluxo_completo(ambiente):
    from fastapi.testclient import TestClient

    from relay.api.app import app

    doc = "hoje: deploy do caixa; trava no DBA resolvida"
    with TestClient(app) as c:
        q = c.post("/api/day-closing/questions", json={"daily_doc": doc})
        assert q.status_code == 200
        perguntas = q.json()["questions"]
        assert len(perguntas) >= 4

        respostas = [{"id": p["id"], "question": p["question"], "answer": "ok"} for p in perguntas]
        s = c.post("/api/day-closing/review", json={"daily_doc": doc, "answers": respostas})
        assert s.status_code == 200
        assert "## " in s.json()["closing"]

        f = c.post("/api/day-closing", json={
            "daily_doc": doc, "questions": perguntas,
            "answers": respostas, "closing": s.json()["closing"],
        })
        assert f.status_code == 200
        assert f.json()["closed"] is True
        assert f.json()["hasReview"] is True

        # doc vazio é rejeitado
        assert c.post("/api/day-closing/questions", json={"daily_doc": "  "}).status_code == 400
