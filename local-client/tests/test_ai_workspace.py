"""Configuração de IA isolada por workspace (trabalho x pessoal)."""
import json

import pytest

from relay import config


@pytest.fixture
def cfg_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    config.save_config({})
    yield tmp_path
    config._invalidate_ai_caches()


def test_cada_workspace_tem_provedores_proprios(cfg_tmp):
    a = config.create_workspace("Trabalho")
    b = config.create_workspace("Pessoal")

    config.set_active_workspace(a["id"])
    config.save_ai_providers(
        [{"id": "empresa", "name": "Empresa", "base_url": "http://x/v1", "api_key": "k1", "model": "m1"}],
        active_id="empresa",
    )

    config.set_active_workspace(b["id"])
    config.save_ai_providers(
        [{"id": "pessoal", "name": "Pessoal", "base_url": "http://y/v1", "api_key": "k2", "model": "m2"}],
        active_id="pessoal",
    )

    # volta ao trabalho: continua a configuração da empresa
    config.set_active_workspace(a["id"])
    assert [p["id"] for p in config.list_ai_providers()] == ["empresa"]
    assert config.get_active_ai_provider()["api_key"] == "k1"

    config.set_active_workspace(b["id"])
    assert [p["id"] for p in config.list_ai_providers()] == ["pessoal"]
    assert config.get_active_ai_provider()["api_key"] == "k2"

    # arquivos separados no disco
    a_file = cfg_tmp / "workspaces" / a["id"] / "ai.json"
    b_file = cfg_tmp / "workspaces" / b["id"] / "ai.json"
    assert a_file.exists() and b_file.exists()
    assert json.loads(a_file.read_text())["providers"][0]["id"] == "empresa"
    assert json.loads(b_file.read_text())["providers"][0]["id"] == "pessoal"


def test_workspace_novo_nao_herda_chaves(cfg_tmp):
    # Config global antiga (antes da separação por workspace) com chave
    global_cfg = config.load_config()
    global_cfg["ai_providers"] = [
        {"id": "antigo", "name": "Antigo", "base_url": "http://old/v1", "api_key": "k-do-trabalho", "model": "m"}
    ]
    global_cfg["active_ai_provider"] = "antigo"
    config.save_config(global_cfg)

    ws = config.create_workspace("Novo")
    config.set_active_workspace(ws["id"])

    ids = [p["id"] for p in config.list_ai_providers()]
    # não herda o provedor (nem a chave) de outro workspace
    assert "antigo" not in ids
    assert all(not p.get("api_key") for p in config.list_ai_providers())
    # mas recebe os provedores padrão, inclusive Claude Code (assinatura)
    assert "claude-code" in ids

    # a config global deixa de guardar a chave
    global_depois = config.load_config()
    assert "ai_providers" not in global_depois
    assert "active_ai_provider" not in global_depois
