"""Rotina agendada: config válida, execução única por dia e ações."""
import json
from datetime import datetime

import pytest

from relay import config, daily_routine
from relay.db.models import init_db


@pytest.fixture
def rotina(tmp_path, monkeypatch):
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
    yield ws["id"], tmp_path
    m._engine = None
    m._SessionLocal = None


def test_config_valida_horarios(rotina):
    assert daily_routine.get_config() == {"enabled": True, "reports": "08:15", "pdf": "16:45"}
    cfg = daily_routine.set_config(reports="25:00", pdf="07:30")
    assert cfg["reports"] == "08:15"  # inválido mantém o padrão
    assert cfg["pdf"] == "07:30"
    cfg = daily_routine.set_config(enabled=False)
    assert cfg["enabled"] is False


def test_roda_uma_vez_por_acao_no_dia(rotina, monkeypatch):
    ws_id, tmp_path = rotina
    chamadas = []
    monkeypatch.setattr(daily_routine, "_executar", lambda nome: chamadas.append(nome) or {"ok": nome})
    daily_routine.set_config(enabled=True, reports="00:00", pdf="00:00")

    executados = daily_routine.run_due(now=datetime(2026, 12, 9, 9, 0))
    assert [e["action"] for e in executados] == ["reports", "pdf"]
    assert chamadas == ["reports", "pdf"]

    # segunda passada no mesmo dia não repete
    assert daily_routine.run_due(now=datetime(2026, 12, 9, 10, 0)) == []
    assert chamadas == ["reports", "pdf"]

    estado = json.loads((tmp_path / "workspaces" / ws_id / "daily_routine.json").read_text())
    assert estado["date"] == "2026-12-09"
    assert set(estado["done"]) == {"reports", "pdf"}


def test_respeita_horario_e_desligado(rotina, monkeypatch):
    daily_routine.set_config(enabled=False, reports="00:00", pdf="00:00")
    monkeypatch.setattr(daily_routine, "_executar", lambda nome: {"ok": nome})
    assert daily_routine.run_due(now=datetime(2026, 12, 9, 9, 0)) == []

    daily_routine.set_config(enabled=True, reports="08:15", pdf="16:45")
    # 09:00: só o de 08:15 venceu
    executados = daily_routine.run_due(now=datetime(2026, 12, 9, 9, 0))
    assert [e["action"] for e in executados] == ["reports"]
    # 17:00: fecha o PDF
    executados = daily_routine.run_due(now=datetime(2026, 12, 9, 17, 0))
    assert [e["action"] for e in executados] == ["pdf"]


def test_acao_pdf_gera_arquivo(rotina, monkeypatch, tmp_path):
    from relay.db.models import Project, get_session

    s = get_session()
    try:
        s.add(Project(name="Projeto PDF", key="PDFX"))
        s.commit()
    finally:
        s.close()

    monkeypatch.setenv("RELAY_PDF_EXPORT_DIR", str(tmp_path / "saida"))
    import relay.metrics_pdf as metrics_pdf

    monkeypatch.setattr(metrics_pdf, "build_metrics_pdf", lambda *a, **k: b"%PDF-fake")

    resultado = daily_routine._executar("pdf")
    arquivos = list((tmp_path / "saida").glob("metricas-PDFX-*.pdf"))
    assert arquivos, resultado
    assert arquivos[0].read_bytes() == b"%PDF-fake"
