"""Rotas do Code Review assistido: branches, sessões, diff, IA, comentários,
perguntas, relatório, exportação Markdown e anexo ao card/TODO."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from relay.api.app import app
from relay.db.models import get_session


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Dev Teste",
            "GIT_AUTHOR_EMAIL": "dev@example.com",
            "GIT_COMMITTER_NAME": "Dev Teste",
            "GIT_COMMITTER_EMAIL": "dev@example.com",
            "GIT_TERMINAL_PROMPT": "0",
        }
    )
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if check and proc.returncode != 0:
        raise AssertionError(f"git {args} falhou: {proc.stderr}")
    return proc


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir(parents=True)
    _git(path, "init")
    _git(path, "config", "user.email", "dev@example.com")
    _git(path, "config", "user.name", "Dev Teste")
    _git(path, "config", "commit.gpgsign", "false")
    _git(path, "checkout", "-b", "main")
    (path / "README.md").write_text("# Projeto\n\nlinha 1\nlinha 2\n", encoding="utf-8")
    (path / "src").mkdir()
    (path / "src" / "app.py").write_text(
        "def main():\n    return 1\n", encoding="utf-8"
    )
    _git(path, "add", ".")
    _git(path, "commit", "-m", "inicial")
    _git(path, "checkout", "-b", "feature")
    (path / "src" / "app.py").write_text(
        "def main():\n    return 2\n\n\ndef extra():\n    return 3\n",
        encoding="utf-8",
    )
    (path / "src" / "new_file.py").write_text("VALOR = 42\n", encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-m", "mudancas feature")
    _git(path, "checkout", "main")
    (path / "README.md").write_text(
        "# Projeto\n\nlinha 1\nlinha 2\nmain extra\n", encoding="utf-8"
    )
    _git(path, "add", "README.md")
    _git(path, "commit", "-m", "main avanca")
    _git(path, "checkout", "feature")
    return path


@pytest.fixture
def client(temp_db):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def projeto(client) -> int:
    r = client.post("/api/projects", json={"name": "Code Review", "key": "CRV"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _criar_sessao(client, pid: int, repo: Path, **kw) -> dict:
    body = {
        "repoPath": str(repo),
        "baseRef": "main",
        "headRef": "feature",
        "compareMode": "three",
        "targetKind": "branch",
    }
    body.update(kw)
    r = client.post(f"/api/projects/{pid}/code-review/sessions", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _file_id(client, pid: int, sid: int, path: str = "src/app.py") -> int:
    detail = client.get(
        f"/api/projects/{pid}/code-review/sessions/{sid}"
    ).json()
    for f in detail.get("files", []):
        if f.get("path") == path:
            return f["id"]
    raise AssertionError(f"arquivo {path} não encontrado em {detail.get('files')}")


# ---------------------------------------------------------------------------
# Branches e sessões
# ---------------------------------------------------------------------------


def test_branches_e_repo_invalido(client, projeto, repo):
    r = client.get(
        f"/api/projects/{projeto}/code-review/branches",
        params={"repo_path": str(repo)},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["repoPath"] == str(repo.resolve())
    assert data["currentBranch"] == "feature"
    assert data["suggestedBase"] == "main"
    nomes = {b["name"] for b in data["branches"]}
    assert {"main", "feature"} <= nomes
    assert any(b["isCurrent"] and b["name"] == "feature" for b in data["branches"])

    # Repo inexistente / não-git -> 400
    r = client.get(
        f"/api/projects/{projeto}/code-review/branches",
        params={"repo_path": str(repo / "nao-existe")},
    )
    assert r.status_code == 400, r.text

    # Projeto inexistente -> 404
    r = client.get(
        "/api/projects/99999/code-review/branches",
        params={"repo_path": str(repo)},
    )
    assert r.status_code == 404

    # Criar sessão com repo inválido -> 400
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions",
        json={
            "repoPath": str(repo / "nao-existe"),
            "baseRef": "main",
            "headRef": "feature",
        },
    )
    assert r.status_code == 400, r.text


def test_sessao_crud_listagem_diff_e_isolamento(client, projeto, repo):
    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    assert sess["projectId"] == projeto
    assert sess["baseRef"] == "main" and sess["headRef"] == "feature"
    assert sess["fileCount"] == len(sess["files"]) >= 1
    paths = {f["path"] for f in sess["files"]}
    assert "src/app.py" in paths and "src/new_file.py" in paths

    # Listagem resumida: sem `files`, com contadores calculados
    lst = client.get(f"/api/projects/{projeto}/code-review/sessions")
    assert lst.status_code == 200, lst.text
    itens = lst.json()
    assert [x["id"] for x in itens] == [sid]
    assert "files" not in itens[0]
    assert itens[0]["fileCount"] == sess["fileCount"]
    assert itens[0]["reviewedCount"] == 0
    assert itens[0]["ignoredCount"] == 0

    # Detalhe + diff do arquivo
    det = client.get(
        f"/api/projects/{projeto}/code-review/sessions/{sid}"
    )
    assert det.status_code == 200, det.text
    assert det.json()["id"] == sid
    fid = _file_id(client, projeto, sid)
    diff = client.get(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}/diff"
    )
    assert diff.status_code == 200, diff.text
    dj = diff.json()
    assert dj["fileId"] == fid and dj["path"] == "src/app.py"
    assert "return 2" in dj["patch"]
    assert isinstance(dj["hunks"], list) and dj["hunks"]

    # Outro projeto não enxerga sessão/arquivo
    outro = client.post(
        "/api/projects", json={"name": "Outro", "key": "OUT"}
    ).json()["id"]
    assert (
        client.get(
            f"/api/projects/{outro}/code-review/sessions/{sid}"
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/projects/{outro}/code-review/sessions/{sid}/files/{fid}/diff"
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/projects/{outro}/code-review/sessions/{sid}"
        ).status_code
        == 404
    )
    assert client.get(
        f"/api/projects/{outro}/code-review/sessions"
    ).json() == []

    # Exclusão
    r = client.delete(f"/api/projects/{projeto}/code-review/sessions/{sid}")
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert (
        client.get(
            f"/api/projects/{projeto}/code-review/sessions/{sid}"
        ).status_code
        == 404
    )


def test_revisao_incremental(client, projeto, repo):
    primeira = _criar_sessao(client, projeto, repo)
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{primeira['id']}/revision"
    )
    assert r.status_code == 201, r.text
    segunda = r.json()
    assert segunda["id"] != primeira["id"]
    assert segunda["parentSessionId"] == primeira["id"]
    assert segunda["round"] == 2
    assert segunda.get("delta") is not None
    assert segunda["delta"]["fromSessionId"] == primeira["id"]
    # Sessões do projeto listam a mais nova primeiro
    ids = [
        x["id"]
        for x in client.get(
            f"/api/projects/{projeto}/code-review/sessions"
        ).json()
    ]
    assert ids[0] == segunda["id"] and primeira["id"] in ids


# ---------------------------------------------------------------------------
# Revisão por IA e PATCH do arquivo
# ---------------------------------------------------------------------------


def test_review_arquivo_mockado(client, projeto, repo, monkeypatch):
    ai = pytest.importorskip("relay.code_review_ai")
    from relay import code_review

    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    fid = _file_id(client, projeto, sid)
    chamadas = []

    def fake_review_file(s, file_id, lens="default", force=False):
        chamadas.append((file_id, lens, force))
        f = s.get(code_review.CodeReviewFile, file_id)
        f.ai_status = "done"
        f.ai_lens = lens
        f.ai_verdict = "ok"
        f.ai_summary = "resumo"
        f.ai_findings_json = json.dumps(
            [{"id": "f1", "severity": "alta", "title": "Problema"}]
        )
        s.commit()
        return code_review.serialize_file(f)

    monkeypatch.setattr(ai, "review_file", fake_review_file)
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}/review",
        json={"lens": "default", "force": True},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["id"] == fid
    assert d["aiStatus"] == "done"
    assert d["aiFindings"][0]["id"] == "f1"
    assert chamadas == [(fid, "default", True)]

    # Lente inválida -> 400
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}/review",
        json={"lens": "lente-inexistente"},
    )
    assert r.status_code == 400, r.text


def test_review_arquivo_cache_e_force_com_llm_mockado(
    client, projeto, repo, monkeypatch
):
    ai = pytest.importorskip("relay.code_review_ai")
    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    fid = _file_id(client, projeto, sid)
    chamadas = []

    def fake_invoke_json(messages, schema=None, temperature=0.2, **kw):
        chamadas.append(schema.__name__ if schema else "")
        return {
            "verdict": "APROVAR_COM_SUGESTOES",
            "opinion": "Parecer mockado.",
            "summary": "Resumo mockado.",
            "findings": [
                {
                    "severity": "HIGH",
                    "line": 2,
                    "title": "Retorno mudou",
                    "detail": "Retorno passou de 1 para 2.",
                    "suggestion": "Confirmar chamadores.",
                }
            ],
            "suggestions": ["Cobrir com teste"],
        }

    monkeypatch.setattr(ai.llm, "invoke_json", fake_invoke_json)
    url = f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}/review"

    r = client.post(url, json={"lens": "default", "force": False})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["aiStatus"] == "done" and d["aiVerdict"] == "APROVAR_COM_SUGESTOES"
    assert d["aiFindings"][0]["id"] == "f-1"
    assert len(chamadas) == 1

    # Segunda chamada sem force usa o cache do parecer
    r = client.post(url, json={"lens": "default", "force": False})
    assert r.status_code == 200, r.text
    assert r.json()["aiSummary"] == "Resumo mockado."
    assert len(chamadas) == 1

    # Outra lente não usa o cache da lente anterior
    r = client.post(url, json={"lens": "security", "force": False})
    assert r.status_code == 200, r.text
    assert r.json()["aiLens"] == "security"
    assert len(chamadas) == 2

    # force=True revisa de novo mesmo com parecer salvo
    r = client.post(url, json={"lens": "default", "force": True})
    assert r.status_code == 200, r.text
    assert r.json()["aiLens"] == "default"
    assert len(chamadas) == 3


def test_review_arquivo_ignorado_nao_consome_ia(client, projeto, repo, monkeypatch):
    ai = pytest.importorskip("relay.code_review_ai")
    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    fid = _file_id(client, projeto, sid)
    chamadas = []
    monkeypatch.setattr(
        ai.llm, "invoke_json", lambda *a, **kw: chamadas.append(1) or {}
    )
    assert (
        client.patch(
            f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}",
            json={"ignored": True},
        ).status_code
        == 200
    )
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}/review",
        json={"lens": "default", "force": True},
    )
    assert r.status_code == 400
    assert chamadas == []


def test_patch_arquivo_flags_e_achados(client, projeto, repo):
    from relay.db import models

    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    fid = _file_id(client, projeto, sid)

    # Simula achados já gerados na revisão do arquivo
    s = get_session()
    try:
        f = s.get(models.CodeReviewFile, fid)
        f.ai_findings_json = json.dumps(
            [
                {"id": "a1", "severity": "alta", "title": "Um"},
                {"id": "a2", "severity": "baixa", "title": "Dois"},
            ]
        )
        s.commit()
    finally:
        s.close()

    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}",
        json={
            "ignored": True,
            "reviewedByUser": True,
            "userOpinion": "concordo",
            "dismissedFindingIds": ["a2"],
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ignored"] is True
    assert d["reviewedByUser"] is True
    assert d["reviewedAt"] is not None
    assert d["userOpinion"] == "concordo"
    achados = {a["id"]: a["dismissed"] for a in d["aiFindings"]}
    assert achados == {"a1": False, "a2": True}

    # Reativar achado e desmarcar revisão
    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}",
        json={"reviewedByUser": False, "dismissedFindingIds": []},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["reviewedByUser"] is False
    assert d["reviewedAt"] is None
    assert all(a["dismissed"] is False for a in d["aiFindings"])

    # Contadores no resumo refletem o estado atual
    lst = client.get(f"/api/projects/{projeto}/code-review/sessions").json()
    assert lst[0]["ignoredCount"] == 1
    assert lst[0]["reviewedCount"] == 0

    # Arquivo de outra sessão/projeto -> 404
    assert (
        client.patch(
            f"/api/projects/{projeto}/code-review/sessions/99999/files/{fid}",
            json={"ignored": False},
        ).status_code
        == 404
    )


# ---------------------------------------------------------------------------
# Comentários
# ---------------------------------------------------------------------------


def test_comentarios_crud(client, projeto, repo):
    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    fid = _file_id(client, projeto, sid)

    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}/comments",
        json={"side": "new", "line": 12, "body": "Ajustar aqui"},
    )
    assert r.status_code == 201, r.text
    c = r.json()
    cid = c["id"]
    assert c["fileId"] == fid and c["line"] == 12 and c["body"] == "Ajustar aqui"
    assert c["side"] == "new" and c["resolved"] is False

    # Validações
    base = f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}/comments"
    assert client.post(base, json={"side": "lado", "line": 1, "body": "x"}).status_code == 400
    assert client.post(base, json={"side": "new", "line": 0, "body": "x"}).status_code == 400
    assert client.post(base, json={"side": "new", "line": 2, "body": "   "}).status_code == 400

    lst = client.get(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/comments"
    )
    assert lst.status_code == 200
    assert [x["id"] for x in lst.json()] == [cid]

    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/comments/{cid}",
        json={"body": "Ajustado", "resolved": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["body"] == "Ajustado" and r.json()["resolved"] is True

    r = client.delete(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/comments/{cid}"
    )
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert client.get(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/comments"
    ).json() == []
    assert client.delete(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/comments/{cid}"
    ).status_code == 404


# ---------------------------------------------------------------------------
# Perguntas
# ---------------------------------------------------------------------------


def test_perguntas_crud_e_ask(client, projeto, repo, monkeypatch):
    from relay import code_review
    from relay.db import models

    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    fid = _file_id(client, projeto, sid)

    # Cria uma pergunta persistida para exercitar list/patch/delete sem IA
    s = get_session()
    try:
        q = models.CodeReviewQuestion(
            session_id=sid,
            file_id=fid,
            question="Por que mudou?",
            answer_md="Por causa X.",
            include_in_report=False,
        )
        s.add(q)
        s.commit()
        qid = q.id
    finally:
        s.close()

    lst = client.get(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/questions"
    )
    assert lst.status_code == 200
    itens = lst.json()
    assert [x["id"] for x in itens] == [qid]
    assert itens[0]["question"] == "Por que mudou?"
    assert itens[0]["answerMd"] == "Por causa X."

    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/questions/{qid}",
        json={"includeInReport": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["includeInReport"] is True

    r = client.delete(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/questions/{qid}"
    )
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert client.get(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/questions"
    ).json() == []

    # POST pergunta com serviço de IA mockado
    ai = pytest.importorskip("relay.code_review_ai")
    chamadas = []

    def fake_ask(s, session_id, question, file_id=None, include_in_report=False):
        chamadas.append((session_id, question, file_id, include_in_report))
        q = models.CodeReviewQuestion(
            session_id=session_id,
            file_id=file_id,
            question=question,
            answer_md="Resposta mock.",
            model="mock",
            include_in_report=include_in_report,
        )
        s.add(q)
        s.commit()
        s.refresh(q)
        return code_review.serialize_question(q)

    monkeypatch.setattr(ai, "ask_question", fake_ask)
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/questions",
        json={"question": "Isso quebra?", "fileId": fid, "includeInReport": True},
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["question"] == "Isso quebra?" and d["answerMd"] == "Resposta mock."
    assert d["includeInReport"] is True and d["fileId"] == fid
    assert chamadas == [(sid, "Isso quebra?", fid, True)]

    # Pergunta vazia / arquivo de outra sessão -> 400/404
    assert client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/questions",
        json={"question": "   "},
    ).status_code == 400
    assert client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/questions",
        json={"question": "x", "fileId": 99999},
    ).status_code == 404


# ---------------------------------------------------------------------------
# Sessão (PATCH), relatório e exportação
# ---------------------------------------------------------------------------


def test_patch_sessao_vinculos_e_validacao(client, projeto, repo):
    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    task = client.post(
        "/api/tasks",
        json={"projectId": projeto, "title": "Card da revisão"},
    )
    assert task.status_code == 200, task.text
    task_id = task.json()["id"]
    todo = client.post(
        "/api/todos",
        json={"text": "TODO da revisão", "projectId": projeto},
    )
    assert todo.status_code == 200, todo.text
    todo_id = todo.json()["id"]

    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}",
        json={
            "reportMd": "# Relatório\n\nConteúdo",
            "shortSummaryMd": "Resumo curto",
            "linkedTaskId": task_id,
            "linkedTodoId": todo_id,
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["reportMd"] == "# Relatório\n\nConteúdo"
    assert d["shortSummaryMd"] == "Resumo curto"
    assert d["linkedTaskId"] == task_id
    assert d["linkedTodoId"] == todo_id

    # Card/TODO de outro projeto -> 400
    outro = client.post(
        "/api/projects", json={"name": "Outro", "key": "OUT2"}
    ).json()["id"]
    outro_task = client.post(
        "/api/tasks",
        json={"projectId": outro, "title": "Card de outro"},
    ).json()["id"]
    outro_todo = client.post(
        "/api/todos",
        json={"text": "TODO de outro", "projectId": outro},
    ).json()["id"]
    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}",
        json={"linkedTaskId": outro_task},
    )
    assert r.status_code == 400
    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}",
        json={"linkedTodoId": outro_todo},
    )
    assert r.status_code == 400


def test_relatorio_mockado(client, projeto, repo, monkeypatch):
    ai = pytest.importorskip("relay.code_review_ai")
    from relay import code_review
    from relay.db import models

    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    chamadas = []

    def fake_generate(s, session_id, force=True):
        chamadas.append((session_id, force))
        se = s.get(models.CodeReviewSession, session_id)
        se.report_md = "# Relatório gerado\n\nTudo certo."
        se.short_summary_md = "Tudo certo."
        s.commit()
        return code_review.session_detail(s, se)

    monkeypatch.setattr(ai, "generate_report", fake_generate)
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/report", json={}
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["id"] == sid
    assert d["reportMd"] == "# Relatório gerado\n\nTudo certo."
    assert d["shortSummaryMd"] == "Tudo certo."
    assert chamadas == [(sid, True)]

    # Corpo vazio (sem JSON) também aceita force default true
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/report"
    )
    assert r.status_code == 200, r.text
    assert chamadas[-1] == (sid, True)

    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/report",
        json={"force": False},
    )
    assert r.status_code == 200, r.text
    assert chamadas[-1] == (sid, False)


def test_relatorio_real_com_ia_mockada(client, projeto, repo, monkeypatch):
    ai = pytest.importorskip("relay.code_review_ai")
    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]
    fid = _file_id(client, projeto, sid)
    chamadas = []

    def fake_invoke_json(messages, schema=None, temperature=0.2, **kw):
        chamadas.append(schema.__name__ if schema else "")
        return {
            "verdict": "APROVAR",
            "overallOpinion": "Mudança simples e segura.",
            "shortSummary": "Mudança simples.",
            "nextSteps": ["Rodar a suíte completa"],
        }

    monkeypatch.setattr(ai.llm, "invoke_json", fake_invoke_json)
    # Opinião do revisor é suficiente para gerar relatório
    assert (
        client.patch(
            f"/api/projects/{projeto}/code-review/sessions/{sid}/files/{fid}",
            json={"userOpinion": "Parece ok"},
        ).status_code
        == 200
    )

    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/report", json={}
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["reportMd"].startswith("# Code Review — main → feature")
    assert "Mudança simples e segura." in d["reportMd"]
    assert "## Próximos passos" in d["reportMd"]
    assert "Rodar a suíte completa" in d["reportMd"]
    assert "Mudança simples." in d["shortSummaryMd"]
    assert d["reportGeneratedAt"] is not None
    assert chamadas and chamadas[-1] == "_ReportOut"

    # force=False com relatório já gerado devolve o cache sem chamar a IA
    total = len(chamadas)
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/report",
        json={"force": False},
    )
    assert r.status_code == 200, r.text
    assert r.json()["reportMd"] == d["reportMd"]
    assert len(chamadas) == total


def test_export_markdown_e_pasta_destino(client, projeto, repo, tmp_path):
    pytest.importorskip("relay.code_review_ai")
    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]

    dest = tmp_path / "relatorios-code-review"
    dest.mkdir()
    r = client.patch(
        f"/api/projects/{projeto}", json={"codeReviewPath": str(dest)}
    )
    assert r.status_code == 200, r.text
    assert r.json()["codeReviewPath"] == str(dest)
    # Caminho relativo é recusado
    r = client.patch(
        f"/api/projects/{projeto}", json={"codeReviewPath": "relativa/qualquer"}
    )
    assert r.status_code == 400, r.text

    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}",
        json={"reportMd": "# Relatório de teste\n\nLinha do relatório."},
    )
    assert r.status_code == 200, r.text

    base = f"/api/projects/{projeto}/code-review/sessions/{sid}/export.md"
    # Sem salvar: anexo com filename da sessão
    r = client.get(base)
    assert r.status_code == 200, r.text
    assert r.text.startswith("# Relatório de teste")
    cd = r.headers.get("content-disposition") or ""
    assert cd.startswith('attachment; filename="') and cd.endswith('.md"')
    assert "x-saved-file" not in r.headers

    # Com save=1: grava na pasta do projeto e devolve X-Saved-File
    r = client.get(base, params={"save": "1"})
    assert r.status_code == 200, r.text
    assert r.text.startswith("# Relatório de teste")
    salvo = r.headers.get("x-saved-file")
    assert salvo and salvo.endswith(".md")
    arquivo = dest / salvo
    assert arquivo.exists()
    assert "Linha do relatório." in arquivo.read_text(encoding="utf-8")
    assert f'filename="{salvo}"' in (r.headers.get("content-disposition") or "")


# ---------------------------------------------------------------------------
# Anexar ao card / TODO
# ---------------------------------------------------------------------------


def test_attach_card_e_todo(client, projeto, repo):
    from relay.db import models

    sess = _criar_sessao(client, projeto, repo)
    sid = sess["id"]

    # Sem vínculo -> 400
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/attach", json={}
    )
    assert r.status_code == 400
    assert "card" in r.json()["detail"].lower()

    task = client.post(
        "/api/tasks",
        json={"projectId": projeto, "title": "Card para anexar"},
    )
    assert task.status_code == 200, task.text
    task_id = task.json()["id"]
    todo = client.post(
        "/api/todos",
        json={
            "text": "TODO para anexar",
            "details": "Detalhes anteriores",
            "projectId": projeto,
        },
    )
    assert todo.status_code == 200, todo.text
    todo_id = todo.json()["id"]

    r = client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sid}",
        json={
            "linkedTaskId": task_id,
            "linkedTodoId": todo_id,
            "shortSummaryMd": "Resumo do review",
            "reportMd": "# Relatório grande",
        },
    )
    assert r.status_code == 200, r.text

    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sid}/attach",
        json={"includeInTodoDetails": True},
    )
    assert r.status_code == 200, r.text
    resp = r.json()
    assert isinstance(resp["taskCommentId"], int)
    assert resp["todoId"] == todo_id
    assert resp["todoUpdated"] is True

    s = get_session()
    try:
        c = s.get(models.Comment, resp["taskCommentId"])
        assert c is not None and c.task_id == task_id
        assert c.type == "CODE_REVIEW" and c.author == "Relay"
        assert c.body == "Resumo do review"
        t = s.get(models.Todo, todo_id)
        assert "Detalhes anteriores" in (t.details or "")
        assert "**Code review:**" in (t.details or "")
        assert "Resumo do review" in (t.details or "")
    finally:
        s.close()

    # Sem resumo/relatório -> 400
    sess2 = _criar_sessao(client, projeto, repo)
    client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sess2['id']}",
        json={"linkedTaskId": task_id},
    )
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sess2['id']}/attach",
        json={},
    )
    assert r.status_code == 400
    assert "gere o relatório" in r.json()["detail"].lower()

    # TODO sem details existente: cria o bloco do zero e não marca todoUpdated
    # quando includeInTodoDetails=false
    todo2 = client.post(
        "/api/todos",
        json={"text": "TODO vazio", "projectId": projeto},
    ).json()
    sess3 = _criar_sessao(client, projeto, repo)
    client.patch(
        f"/api/projects/{projeto}/code-review/sessions/{sess3['id']}",
        json={
            "linkedTodoId": todo2["id"],
            "reportMd": "# Somente relatório",
        },
    )
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sess3['id']}/attach",
        json={"includeInTodoDetails": False},
    )
    assert r.status_code == 200, r.text
    assert r.json()["todoUpdated"] is False
    r = client.post(
        f"/api/projects/{projeto}/code-review/sessions/{sess3['id']}/attach",
        json={"includeInTodoDetails": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["todoUpdated"] is True
    s = get_session()
    try:
        t2 = s.get(models.Todo, todo2["id"])
        assert t2.details and "**Code review:**" in t2.details
        assert "# Somente relatório" in t2.details
    finally:
        s.close()
