"""Medidor local de uso de IA: registro, agregados e teto diário."""
import json
from datetime import date, datetime

import pytest

from relay import config
from relay.db.models import init_db


@pytest.fixture
def banco(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    config.save_config({})
    yield tmp_path
    m._engine = None
    m._SessionLocal = None


def _uso(feature="resumo_dia", entrada=100, saida=50, modelo="sonnet"):
    from relay.ai import usage

    usage.record(feature=feature, provider="claude-code", model=modelo,
                 input_tokens=entrada, output_tokens=saida, duration_ms=1200)


def test_registra_e_agrega(banco):
    from relay.ai import usage
    from relay.db.models import AiUsage, get_session

    _uso()
    _uso(feature="review", entrada=200, saida=100)

    s = get_session()
    try:
        assert s.query(AiUsage).count() == 2
    finally:
        s.close()

    dados = usage.resumo(dias=7)
    assert dados["today"] == 450
    assert sum(d["total"] for d in dados["days"]) == 450
    # a chamada de agora aparece na hora atual
    assert dados["hours"][datetime.now().hour] >= 450
    features = {f["feature"]: f["total"] for f in dados["features"]}
    assert features["resumo_dia"] == 150
    assert features["review"] == 300


def test_teto_diario(banco):
    from relay.ai import usage

    config.set_ai_budget(daily_tokens=300, warn_pct=50)
    _uso(entrada=100, saida=50)

    situacao = usage.budget_status()
    assert situacao["limit"] == 300
    assert situacao["used"] == 150
    assert situacao["pct"] == 50
    assert situacao["warn"] is True
    assert situacao["over"] is False

    _uso(entrada=200, saida=100)
    assert usage.budget_status()["over"] is True


def test_invoke_text_grava_telemetria(banco, monkeypatch):
    from langchain_core.messages import AIMessage

    from relay.ai import llm, usage

    class FakeModel:
        def invoke(self, messages):
            return AIMessage(content="ok", usage_metadata={
                "input_tokens": 12, "output_tokens": 7, "total_tokens": 19,
            })

    monkeypatch.setattr(llm, "get_chat_model", lambda *a, **k: FakeModel())
    monkeypatch.setattr(usage, "feature_atual", lambda *a, **k: "teste")

    assert llm.invoke_text([("user", "oi")]) == "ok"
    dados = usage.resumo()
    assert dados["today"] == 19
    assert dados["features"][0]["feature"] == "teste"
