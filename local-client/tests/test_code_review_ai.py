"""Testes da camada de IA, perguntas, relatório e exportação do Code Review."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
import itertools

import pytest

from relay import code_review, code_review_ai
from relay.ai import llm
from relay.db.models import (
    CodeReviewComment,
    CodeReviewFile,
    CodeReviewQuestion,
    CodeReviewSession,
    Project,
    get_session,
)

PATCH_APP = """diff --git a/app.py b/app.py
index 1111111..2222222 100644
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
 def hello():
-    return "oi"
+    name = input()
+    return f"oi {name}"
"""


@pytest.fixture
def db(temp_db):
    s = get_session()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(
        code_review_ai,
        "get_active_ai_provider",
        lambda: {"id": "mock-provider", "model": "mock-model"},
    )
    return "mock-model"


_PROJECT_SEQ = itertools.count(1)


def _project(db, **overrides):
    data = {"name": "Projeto", "key": f"PRJ{next(_PROJECT_SEQ)}", "code_review_path": ""}
    data.update(overrides)
    project = Project(**data)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _session(db, project=None, **overrides):
    project = project or _project(db)
    data = {
        "project_id": project.id,
        "repo_path": "/tmp/repo",
        "target_kind": "branch",
        "base_ref": "main",
        "head_ref": "feature/x",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
        "merge_base_sha": "c" * 40,
        "compare_mode": "three",
        "round_no": 1,
        "risk_flags_json": "[]",
    }
    data.update(overrides)
    session = CodeReviewSession(**data)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def _file(db, session, path="app.py", **overrides):
    data = {
        "session_id": session.id,
        "path": path,
        "old_path": "",
        "status": "M",
        "additions": 10,
        "deletions": 2,
        "is_binary": False,
        "patch_hash": "hash-" + path,
        "patch_text": PATCH_APP,
        "ignored": False,
        "reviewed_by_user": False,
        "user_opinion": "",
        "ai_status": "idle",
        "ai_lens": "default",
        "ai_verdict": "",
        "ai_opinion": "",
        "ai_summary": "",
        "ai_findings_json": "[]",
        "ai_suggestions_json": "[]",
        "ai_model": "",
        "ai_prompt_version": "",
        "ai_error": "",
    }
    data.update(overrides)
    row = CodeReviewFile(**data)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# ---------------------------------------------------------------------------
# review_file
# ---------------------------------------------------------------------------

def test_review_file_normaliza_achados_e_cache(db, provider, monkeypatch):
    session = _session(db)
    other = _file(db, session, path="outro.py")
    file = _file(db, session, path="app.py")

    calls = []

    def fake_invoke_json(messages, schema=None, temperature=0.2):
        calls.append({
            "messages": messages,
            "schema": schema,
            "temperature": temperature,
        })
        return {
            "verdict": "solicitar_mudancas",
            "opinion": "Falta validar a entrada.",
            "summary": "Adiciona leitura de nome.",
            "findings": [
                {
                    "severity": "alta",
                    "line": 2,
                    "title": "Entrada sem validação",
                    "detail": "input() vai direto para a saída",
                    "suggestion": "validar o valor",
                },
                {
                    "severity": "high",
                    "line": 999,
                    "title": "Linha inexistente",
                    "detail": "fora do diff",
                    "suggestion": "",
                },
                {
                    "severity": "média",
                    "line": None,
                    "title": "Sem linha",
                    "detail": "observação geral",
                    "suggestion": "",
                },
                {
                    "severity": "desconhecida",
                    "line": "não-numero",
                    "title": "Severidade padrão",
                    "detail": "vira MEDIUM",
                    "suggestion": "",
                },
            ],
            "suggestions": ["Validar entrada", "", "Adicionar teste"],
        }

    monkeypatch.setattr(llm, "invoke_json", fake_invoke_json)

    out = code_review_ai.review_file(db, file.id, lens="security")
    assert len(calls) == 1
    assert calls[0]["schema"] is code_review_ai._FileReviewOut
    assert calls[0]["temperature"] == 0.2
    user_prompt = calls[0]["messages"][1][1]
    assert "app.py" in user_prompt
    assert "security" in user_prompt
    assert "name = input()" in user_prompt
    assert "outro.py" not in user_prompt
    assert calls[0]["messages"][0][0] == "system"

    assert out["aiStatus"] == "done"
    assert out["aiLens"] == "security"
    assert out["aiVerdict"] == "SOLICITAR_MUDANCAS"
    assert out["aiOpinion"] == "Falta validar a entrada."
    assert out["aiSummary"] == "Adiciona leitura de nome."
    assert out["aiModel"] == "mock-model"
    assert out["aiPromptVersion"] == code_review_ai.PROMPT_VERSION
    assert out["aiError"] == ""
    assert out["aiGeneratedAt"] is not None
    assert out["aiSuggestions"] == ["Validar entrada", "Adicionar teste"]

    findings = out["aiFindings"]
    assert len(findings) == 4
    assert [f["id"] for f in findings] == ["f-1", "f-2", "f-3", "f-4"]
    assert all(f["dismissed"] is False for f in findings)
    assert [f["severity"] for f in findings] == ["HIGH", "HIGH", "MEDIUM", "MEDIUM"]
    assert [f["line"] for f in findings] == [2, 999, None, None]
    assert [f["lineValid"] for f in findings] == [True, False, True, True]

    # Cache: mesma lente/modelo/versão não chama a IA de novo.
    again = code_review_ai.review_file(db, file.id, lens="security")
    assert len(calls) == 1
    assert again["aiVerdict"] == "SOLICITAR_MUDANCAS"

    # Outra lente invalida o cache.
    code_review_ai.review_file(db, file.id, lens="default")
    assert len(calls) == 2

    # force ignora o cache.
    code_review_ai.review_file(db, file.id, lens="default", force=True)
    assert len(calls) == 3


def test_review_file_erro_ia_registra_status_e_propaga(db, provider, monkeypatch):
    session = _session(db)
    file = _file(db, session)

    def explode(*args, **kwargs):
        raise RuntimeError("falha simulada do provedor")

    monkeypatch.setattr(llm, "invoke_json", explode)
    with pytest.raises(RuntimeError, match="falha simulada"):
        code_review_ai.review_file(db, file.id)

    db.refresh(file)
    assert file.ai_status == "error"
    assert "falha simulada" in file.ai_error

    def ok(*args, **kwargs):
        return {"verdict": "APROVAR", "opinion": "Ok", "summary": "", "findings": [], "suggestions": []}

    monkeypatch.setattr(llm, "invoke_json", ok)
    out = code_review_ai.review_file(db, file.id, force=True)
    assert out["aiStatus"] == "done"
    assert out["aiError"] == ""
    assert out["aiVerdict"] == "APROVAR"


def test_review_file_validacoes(db, provider, monkeypatch):
    session = _session(db)

    with pytest.raises(ValueError, match="Arquivo não encontrado"):
        code_review_ai.review_file(db, 999999)

    file = _file(db, session)
    with pytest.raises(ValueError, match="Lente inválida"):
        code_review_ai.review_file(db, file.id, lens="inexistente")

    ignored = _file(db, session, path="ignored.py", ignored=True)
    with pytest.raises(ValueError, match="Arquivo ignorado"):
        code_review_ai.review_file(db, ignored.id)

    binary = _file(db, session, path="logo.png", is_binary=True, patch_text="")
    with pytest.raises(ValueError, match="binário"):
        code_review_ai.review_file(db, binary.id)

    empty = _file(db, session, path="vazio.py", patch_text="")
    monkeypatch.setattr(
        code_review,
        "file_patch_dict",
        lambda s, f: {"fileId": f.id, "path": f.path, "binary": False, "patch": "   "},
    )
    with pytest.raises(ValueError, match="Sem diff textual"):
        code_review_ai.review_file(db, empty.id)


def test_review_file_trunca_patch_grande(db, provider, monkeypatch):
    session = _session(db)
    file = _file(db, session, path="grande.py")

    huge_patch = "diff --git a/grande.py b/grande.py\n" + ("+linha\n" * 12000)
    monkeypatch.setattr(
        code_review,
        "file_patch_dict",
        lambda s, f: {
            "fileId": f.id,
            "path": f.path,
            "oldPath": "",
            "status": f.status,
            "binary": False,
            "patch": huge_patch,
            "hunks": [],
        },
    )
    monkeypatch.setattr(code_review, "parse_patch", lambda patch: {"hunks": [], "newLines": [], "oldLines": []})

    captured = {}

    def fake_invoke(messages, schema=None, temperature=0.2):
        captured["user"] = messages[1][1]
        return {"verdict": "APROVAR", "opinion": "Ok", "findings": [], "suggestions": []}

    monkeypatch.setattr(llm, "invoke_json", fake_invoke)
    code_review_ai.review_file(db, file.id)
    assert "truncado" in captured["user"]
    assert len(captured["user"]) < len(huge_patch)


# ---------------------------------------------------------------------------
# ask_question
# ---------------------------------------------------------------------------

def test_ask_question_arquivo_salva_e_usa_contexto_do_arquivo(db, provider, monkeypatch):
    session = _session(db)
    file = _file(
        db, session, path="app.py",
        user_opinion="Conferir entrada",
        ai_status="done", ai_lens="security", ai_verdict="SOLICITAR_MUDANCAS",
        ai_opinion="A entrada não é validada.",
    )
    _file(db, session, path="outro.py")

    calls = []

    def fake_invoke_text(messages, temperature=0.2):
        calls.append({"messages": messages, "temperature": temperature})
        return "A linha 2 lê input() sem validação."

    monkeypatch.setattr(llm, "invoke_text", fake_invoke_text)

    out = code_review_ai.ask_question(
        db, session.id, "O que acontece na linha 2?", file_id=file.id,
        include_in_report=True,
    )
    assert len(calls) == 1
    system_msg = calls[0]["messages"][0][1]
    user_msg = calls[0]["messages"][1][1]
    assert calls[0]["messages"][0][0] == "system"
    assert "português" in system_msg
    assert "contexto" in system_msg.lower()
    assert "O que acontece na linha 2?" in user_msg
    assert "app.py" in user_msg
    assert "name = input()" in user_msg
    assert "outro.py" not in user_msg

    assert out["question"] == "O que acontece na linha 2?"
    assert out["answerMd"] == "A linha 2 lê input() sem validação."
    assert out["fileId"] == file.id
    assert out["model"] == "mock-model"
    assert out["includeInReport"] is True

    saved = db.get(CodeReviewQuestion, out["id"])
    assert saved is not None
    assert saved.answer_md == "A linha 2 lê input() sem validação."


def test_ask_question_sessao_inclui_arquivos_riscos_e_resumos(db, provider, monkeypatch):
    risk = {
        "severity": "danger",
        "title": "Testes removidos",
        "detail": "1 arquivo de teste removido",
        "paths": ["tests/test_app.py"],
    }
    session = _session(db, risk_flags_json=json.dumps([risk]))
    _file(
        db, session, path="app.py",
        ai_status="done", ai_lens="tests", ai_verdict="APROVAR_COM_SUGESTOES",
        ai_opinion="Faltam testes de borda.",
        ai_summary="Alterou a saudação.",
        ai_findings_json=json.dumps([
            {"severity": "MEDIUM", "line": 2, "title": "Sem teste", "detail": "faltou caso vazio"},
        ]),
        user_opinion="Parece ok.",
    )
    _file(db, session, path="tests/test_app.py", status="D")

    captured = {}

    def fake_invoke_text(messages, temperature=0.2):
        captured["messages"] = messages
        return "Resposta da sessão"

    monkeypatch.setattr(llm, "invoke_text", fake_invoke_text)
    out = code_review_ai.ask_question(db, session.id, "Quais são os riscos?")

    prompt = captured["messages"][1][1]
    assert "app.py" in prompt
    assert "tests/test_app.py" in prompt
    assert "Testes removidos" in prompt
    assert "Faltam testes de borda." in prompt
    assert "Alterou a saudação." in prompt
    assert "Parece ok." in prompt
    assert "Sem teste" in prompt
    assert out["fileId"] is None
    assert out["includeInReport"] is False


def test_ask_question_validacoes(db, provider, monkeypatch):
    monkeypatch.setattr(llm, "invoke_text", lambda *a, **k: "ok")
    session = _session(db)
    file = _file(db, session)

    with pytest.raises(ValueError, match="Pergunta vazia"):
        code_review_ai.ask_question(db, session.id, "   ")

    with pytest.raises(ValueError):
        code_review_ai.ask_question(db, 999999, "Pergunta?")

    other_project = _project(db, key="OUT")
    other_session = _session(db, project=other_project)
    other_file = _file(db, other_session, path="other.py")
    with pytest.raises(ValueError):
        code_review_ai.ask_question(db, session.id, "Pergunta?", file_id=other_file.id)

    # Arquivo binário ainda responde avisando que não há diff textual.
    binary = _file(db, session, path="img.png", is_binary=True, patch_text="")
    captured = {}

    def fake_text(messages, temperature=0.2):
        captured["messages"] = messages
        return "Não há diff textual."

    monkeypatch.setattr(llm, "invoke_text", fake_text)
    out = code_review_ai.ask_question(db, session.id, "O que mudou?", file_id=binary.id)
    assert "binário" in captured["messages"][1][1].lower()
    assert out["answerMd"] == "Não há diff textual."


# ---------------------------------------------------------------------------
# generate_report
# ---------------------------------------------------------------------------

def _seed_report_data(db):
    risk = {
        "severity": "HIGH",
        "title": "Segredo exposto",
        "detail": "arquivo de configuração alterado",
        "paths": ["app.py"],
    }
    session = _session(
        db, base_ref="main", head_ref="feature/x", compare_mode="three",
        round_no=2, risk_flags_json=json.dumps([risk]),
    )
    app = _file(
        db, session, path="app.py", status="M", additions=10, deletions=2,
        reviewed_by_user=True, user_opinion="Revisar de perto",
        ai_status="done", ai_lens="security", ai_verdict="SOLICITAR_MUDANCAS",
        ai_opinion="Há problemas de entrada e cobertura.",
        ai_summary="Resumo IA do app.",
        ai_findings_json=json.dumps([
            {
                "id": "f-1", "severity": "HIGH", "line": 2, "lineValid": True,
                "title": "Entrada sem sanitização", "detail": "usa input direto",
                "suggestion": "validar o valor", "dismissed": False,
            },
            {
                "id": "f-2", "severity": "MEDIUM", "line": 999, "lineValid": False,
                "title": "Achado fora do diff", "detail": "linha antiga",
                "suggestion": "", "dismissed": False,
            },
            {
                "id": "f-3", "severity": "LOW", "line": 1, "lineValid": True,
                "title": "Descartado", "detail": "não deve aparecer",
                "suggestion": "", "dismissed": True,
            },
        ]),
        ai_suggestions_json=json.dumps(["Sugestão IA 1", "Sugestão IA 2"]),
        ai_model="mock-model", ai_prompt_version=code_review_ai.PROMPT_VERSION,
    )
    _file(db, session, path="ignored.py", status="A", ignored=True)
    _file(db, session, path="pending.py", status="A", ai_status="idle")

    db.add(CodeReviewComment(
        session_id=session.id, file_id=app.id, side="new", line=2,
        body="Trocar input", resolved=False,
    ))
    db.add(CodeReviewComment(
        session_id=session.id, file_id=app.id, side="old", line=2,
        body="Comentário resolvido", resolved=True,
    ))
    db.add(CodeReviewQuestion(
        session_id=session.id, file_id=app.id,
        question="Pergunta incluída?", answer_md="Resposta incluída",
        model="mock-model", include_in_report=True,
    ))
    db.add(CodeReviewQuestion(
        session_id=session.id, file_id=app.id,
        question="Pergunta oculta?", answer_md="Resposta oculta",
        model="mock-model", include_in_report=False,
    ))
    db.add(CodeReviewQuestion(
        session_id=session.id, file_id=app.id,
        question="Pergunta sem resposta?", answer_md="",
        model="mock-model", include_in_report=True,
    ))
    db.commit()
    return session, app


def test_generate_report_exige_parecer_ou_anotacao(db, provider, monkeypatch):
    session = _session(db)
    _file(db, session, path="app.py", ai_status="idle")
    with pytest.raises(ValueError, match="Nenhum parecer ou anotação"):
        code_review_ai.generate_report(db, session.id)


def test_generate_report_monta_markdown_e_resumo(db, provider, monkeypatch):
    session, app = _seed_report_data(db)
    monkeypatch.setattr(
        code_review,
        "session_delta",
        lambda s, sess: {
            "fromSessionId": 1,
            "fromRound": 1,
            "unchangedPaths": [],
            "changedPaths": ["app.py"],
            "addedPaths": ["novo.py"],
            "removedPaths": ["velho.py"],
            "deltaByPath": {"app.py": "changed"},
        },
    )
    calls = []

    def fake_invoke_json(messages, schema=None, temperature=0.2):
        calls.append({
            "messages": messages,
            "schema": schema,
            "temperature": temperature,
        })
        return {
            "verdict": "solicitar_mudancas",
            "overallOpinion": "Há riscos na entrada que precisam de correção.",
            "shortSummary": "Resumo curto pronto para o PR.",
            "nextSteps": ["Validar a entrada", "Adicionar testes de borda"],
        }

    monkeypatch.setattr(llm, "invoke_json", fake_invoke_json)

    result = code_review_ai.generate_report(db, session.id, force=True)
    assert len(calls) == 1
    assert calls[0]["schema"] is code_review_ai._ReportOut
    assert calls[0]["temperature"] == 0.2
    prompt = calls[0]["messages"][1][1]
    assert "App.py" not in prompt  # sanity
    assert "app.py" in prompt
    assert "Pergunta incluída?" in prompt
    assert "Resposta incluída" in prompt
    assert "Pergunta oculta?" not in prompt
    assert "Descartado" not in prompt
    assert "ignored.py" in prompt and "IGNORADO" in prompt
    assert "Segredo exposto" in prompt

    md = result["reportMd"]
    assert result["reportModel"] == "mock-model"
    assert result["reportGeneratedAt"] is not None
    assert result["shortSummaryMd"] == session.short_summary_md

    assert "# Code Review — main → feature/x" in md
    assert "**Repositório:** `/tmp/repo`" in md
    assert "**Modo:** merge-base · **Rodada:** 2" in md
    assert f"**SHAs:** base `{'a' * 40}` · alvo `{'b' * 40}` · merge-base `{'c' * 40}`" in md
    assert "**Gerado em:**" in md
    assert "## Parecer geral" in md
    assert "**Veredito:** SOLICITAR_MUDANCAS" in md
    assert "Há riscos na entrada que precisam de correção." in md
    assert "## Cobertura" in md
    assert "- Arquivos no diff: 3" in md
    assert "- Revisados pelo revisor: 1" in md
    assert "- Revisados pela IA: 1" in md
    assert "- Ignorados: 1" in md
    assert "- Pendentes: 1" in md
    assert "`pending.py` (pendente)" in md
    assert "`ignored.py` (ignorado)" in md
    assert "## Riscos detectados" in md
    assert "**[HIGH] Segredo exposto**" in md
    assert "arquivo de configuração alterado" in md
    assert "## Arquivos" in md
    assert "### `app.py` (M, +10/-2)" in md
    assert "**IA (security, SOLICITAR_MUDANCAS):** Há problemas de entrada e cobertura." in md
    assert "**Resumo IA:** Resumo IA do app." in md
    assert "**[HIGH] linha 2**" in md
    assert "Entrada sem sanitização: usa input direto" in md
    assert "**Sugestão:** validar o valor" in md
    assert "**[MEDIUM] linha 999**" in md
    assert "_(linha não encontrada no diff)_" in md
    assert "Descartado" not in md
    assert "Sugestão IA 1" in md
    assert "Sugestão IA 2" in md
    assert "**Opinião do revisor:** Revisar de perto" in md
    assert "`app.py:2` (novo): Trocar input" in md
    assert "`app.py:2` (antigo): Comentário resolvido _(resolvido)_" in md
    assert "### Ignorados" in md
    assert "`ignored.py` (A, +10/-2)" in md
    assert "## Achados consolidados" in md
    assert "### HIGH" in md
    assert "`app.py:2` — Entrada sem sanitização (usa input direto)" in md
    assert "### MEDIUM" in md
    assert "`app.py:999` — Achado fora do diff (linha antiga)" in md
    assert "## Perguntas e respostas" in md
    assert "**P:** Pergunta incluída?" in md
    assert "**R:** Resposta incluída" in md
    assert "Pergunta oculta?" not in md
    assert "Pergunta sem resposta?" not in md
    assert "## Mudanças desde a revisão anterior" in md
    assert "`app.py`" in md
    assert "`novo.py`" in md
    assert "`velho.py`" in md
    assert "## Próximos passos" in md
    assert "- Validar a entrada" in md
    assert "- Adicionar testes de borda" in md

    short = result["shortSummaryMd"]
    assert "**Code Review — main → feature/x**" in short
    assert "**Veredito:** SOLICITAR_MUDANCAS" in short
    assert "Resumo curto pronto para o PR." in short
    assert "**Cobertura:** 1/3 arquivos revisados · 2 achados (1 altos / 1 médios)" in short
    assert "Mudou desde a rodada anterior" in short

    # force=False reutiliza o relatório salvo sem chamar a IA.
    generated_at = result["reportGeneratedAt"]
    again = code_review_ai.generate_report(db, session.id, force=False)
    assert len(calls) == 1
    assert again["reportMd"] == md
    assert again["reportGeneratedAt"] == generated_at

    # force=True regenera.
    code_review_ai.generate_report(db, session.id, force=True)
    assert len(calls) == 2


def test_generate_report_primeira_rodada_e_sem_riscos(db, provider, monkeypatch):
    session = _session(db)
    _file(
        db, session, path="app.py",
        reviewed_by_user=True, user_opinion="Só um ajuste de estilo.",
        ai_status="done", ai_lens="default", ai_verdict="APROVAR",
        ai_opinion="Ok", ai_summary="", ai_model="mock-model",
        ai_prompt_version=code_review_ai.PROMPT_VERSION,
    )
    monkeypatch.setattr(code_review, "session_delta", lambda s, sess: None)
    monkeypatch.setattr(
        llm, "invoke_json",
        lambda *a, **k: {
            "verdict": "APROVAR",
            "overallOpinion": "Tudo certo.",
            "shortSummary": "Aprovado.",
            "nextSteps": [],
        },
    )
    result = code_review_ai.generate_report(db, session.id)
    md = result["reportMd"]
    assert "- Nenhum risco detectado pelas regras." in md
    assert "## Mudanças desde a revisão anterior" in md
    assert "Esta é a primeira rodada." in md
    assert "- Nenhum próximo passo indicado." in md


# ---------------------------------------------------------------------------
# Exportação
# ---------------------------------------------------------------------------

def test_ensure_report_markdown(db):
    session = _session(db)
    with pytest.raises(ValueError, match="Gere o relatório antes de exportar"):
        code_review_ai.ensure_report_markdown(db, session)

    session.report_md = "# Relatório\n"
    assert code_review_ai.ensure_report_markdown(db, session) == "# Relatório\n"


def test_slug_e_export_filename():
    class S:
        base_ref = "main"
        head_ref = "feature/Correção de Ação"

    session = S()
    assert code_review_ai.slug_filename(session) == (
        "code-review-main-feature-correcao-de-acao.md"
    )
    assert code_review_ai.export_filename(session) == (
        "code-review-main-feature-correcao-de-acao.md"
    )
    assert code_review_ai.export_filename(session, 3) == (
        "03-code-review-main-feature-correcao-de-acao.md"
    )

    class W:
        base_ref = "main"
        head_ref = ""

    assert code_review_ai.slug_filename(W()) == "code-review-main-worktree.md"

    class WT:
        base_ref = "main"
        head_ref = "worktree"

    assert code_review_ai.slug_filename(WT()) == "code-review-main-worktree.md"


def test_next_export_number(tmp_path):
    assert code_review_ai.next_export_number(tmp_path / "nao-existe") == 1

    (tmp_path / "01-code-review-a.md").write_text("a", encoding="utf-8")
    (tmp_path / "02_b.md").write_text("b", encoding="utf-8")
    (tmp_path / "nota.md").write_text("c", encoding="utf-8")
    (tmp_path / "nao-md.txt").write_text("d", encoding="utf-8")
    (tmp_path / "10-outro.MD").write_text("e", encoding="utf-8")
    (tmp_path / "99-diretorio.md").mkdir()
    assert code_review_ai.next_export_number(tmp_path) == 11


def test_save_report_to_folder(db, tmp_path):
    session = _session(db)
    project = _project(db, code_review_path="")

    # Sem pasta configurada (mesmo sem relatório, o erro de configuração vem primeiro).
    with pytest.raises(ValueError, match="Configure a pasta de destino"):
        code_review_ai.save_report_to_folder(project, session)

    session.report_md = "# Code Review\n\nConteúdo do relatório.\n"
    db.commit()

    project.code_review_path = "relativa/la"
    with pytest.raises(ValueError, match="absoluto"):
        code_review_ai.save_report_to_folder(project, session)

    arquivo = tmp_path / "arquivo.txt"
    arquivo.write_text("x", encoding="utf-8")
    project.code_review_path = str(arquivo)
    with pytest.raises(ValueError, match="não é um diretório"):
        code_review_ai.save_report_to_folder(project, session)

    # Pasta válida, mas sem relatório gerado.
    dest = tmp_path / "relatorios"
    project.code_review_path = str(dest)
    vazia = _session(db)
    with pytest.raises(ValueError, match="Gere o relatório antes de exportar"):
        code_review_ai.save_report_to_folder(project, vazia)

    # Caminho válido salva com numeração sequencial.
    path1 = code_review_ai.save_report_to_folder(project, session)
    assert path1 == dest / "01-code-review-main-feature-x.md"
    assert path1.read_text(encoding="utf-8") == session.report_md

    path2 = code_review_ai.save_report_to_folder(project, session)
    assert path2 == dest / "02-code-review-main-feature-x.md"
    assert path2.exists()
