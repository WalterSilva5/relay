"""Provedor Claude Code (assinatura) via CLI — sem API key."""
import json
import os
import stat

import pytest
from pydantic import BaseModel

from relay.ai import claude_cli
from relay.ai.providers import build_chat_model


def _fake_cli(tmp_path, versao="9.9.9 (Claude Code)", erro=False):
    script = tmp_path / "claude-fake"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "if '--version' in sys.argv:\n"
        f"    print({versao!r}); raise SystemExit(0)\n"
        "prompt = ' '.join(sys.argv[1:])\n"
        f"if {erro!r}:\n"
        "    sys.stderr.write('nao autenticado'); raise SystemExit(1)\n"
        "if 'JSON Schema' in prompt:\n"
        "    resultado = json.dumps({'ok': True})\n"
        "else:\n"
        "    resultado = 'resposta do cli'\n"
        "print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': resultado,"
        " 'usage': {'input_tokens': 11, 'output_tokens': 5}, 'duration_ms': 900}))\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


def test_status_encontra_cli(tmp_path):
    st = claude_cli.status(_fake_cli(tmp_path))
    assert st["found"] is True
    assert "Claude Code" in st["version"]


def test_status_sem_cli_orienta_instalar():
    st = claude_cli.status("/caminho/que/nao/existe/claude")
    assert st["found"] is False
    assert "npm install" in st["message"]


def test_prompt_preserva_papeis():
    prompt = claude_cli.messages_to_prompt([
        ("system", "seja direto"),
        ("user", "resuma ontem"),
        ("assistant", "claro"),
        ("user", "agora em 2 linhas"),
    ])
    assert "Instruções de sistema:\nseja direto" in prompt
    assert "Usuário: resuma ontem" in prompt
    assert "Assistente: claro" in prompt


def test_imagem_gera_erro_claro():
    with pytest.raises(ValueError, match="não suporta imagens"):
        claude_cli.messages_to_prompt([
            ("user", [{"type": "text", "text": "veja"},
                      {"type": "image_url", "image_url": {"url": "data:..."}}]),
        ])


def test_build_model_invoca_cli(tmp_path, monkeypatch):
    provider = {"id": "claude-code", "kind": "claude-cli", "command": _fake_cli(tmp_path),
                "model": "sonnet"}
    modelo = build_chat_model(provider)
    assert modelo.model_name.startswith("claude-cli:")
    resp = modelo.invoke([("user", "oi")])
    assert resp.content == "resposta do cli"
    assert resp.usage_metadata["input_tokens"] == 11
    assert resp.usage_metadata["output_tokens"] == 5
    assert resp.usage_metadata["total_tokens"] == 16


def test_structured_output_pede_json(tmp_path):
    provider = {"id": "claude-code", "kind": "claude-cli", "command": _fake_cli(tmp_path)}

    class Saida(BaseModel):
        ok: bool

    modelo = build_chat_model(provider)
    saida = modelo.with_structured_output(Saida).invoke([("user", "estado")])
    assert getattr(saida, "ok", None) is True


def test_falha_do_cli_vira_erro(tmp_path):
    provider = {"id": "claude-code", "kind": "claude-cli", "command": _fake_cli(tmp_path, erro=True)}
    modelo = build_chat_model(provider)
    with pytest.raises(RuntimeError, match="nao autenticado"):
        modelo.invoke([("user", "oi")])
