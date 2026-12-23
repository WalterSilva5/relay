"""API do Code Review assistido (comparação de branches/working tree).

Rotas do fluxo de revisão assistida: repositório/branches, sessões, diff e
revisão por arquivo com IA, comentários, perguntas, relatório, exportação
Markdown e anexo ao card/TODO vinculados. A lógica de diff/IA/persistência
fica nos serviços ``relay.code_review`` e ``relay.code_review_ai``; aqui só
validamos o escopo do projeto (sessão/arquivo pertencem ao ``project_id``
da URL) e traduzimos erros de serviço/IA para HTTP 400.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from relay.ai.providers import ProviderNotConfigured
from relay.db.models import Comment, Project, Task, Todo, get_session

router = APIRouter()


def db():
    sessao = get_session()
    try:
        yield sessao
    finally:
        sessao.close()


# ---------------------------------------------------------------------------
# Bodies
# ---------------------------------------------------------------------------


class SessionBody(BaseModel):
    repoPath: str
    baseRef: str
    headRef: Optional[str] = None
    compareMode: str = "three"
    targetKind: str = "branch"
    linkedTaskId: Optional[int] = None
    linkedTodoId: Optional[int] = None


class ReviewBody(BaseModel):
    lens: str = "default"
    force: bool = False


class FilePatchBody(BaseModel):
    ignored: Optional[bool] = None
    reviewedByUser: Optional[bool] = None
    userOpinion: Optional[str] = None
    dismissedFindingIds: Optional[list[str]] = None


class CommentBody(BaseModel):
    side: str = "new"
    line: int
    body: str


class CommentPatchBody(BaseModel):
    body: Optional[str] = None
    resolved: Optional[bool] = None


class QuestionBody(BaseModel):
    question: str
    fileId: Optional[int] = None
    includeInReport: bool = False


class QuestionPatchBody(BaseModel):
    includeInReport: Optional[bool] = None


class ReportBody(BaseModel):
    force: bool = True


class SessionPatchBody(BaseModel):
    reportMd: Optional[str] = None
    shortSummaryMd: Optional[str] = None
    linkedTaskId: Optional[int] = None
    linkedTodoId: Optional[int] = None


class AttachBody(BaseModel):
    includeInTodoDetails: bool = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _cr():
    from relay import code_review

    return code_review


def _cr_ai():
    from relay import code_review_ai

    return code_review_ai


def _models():
    from relay.db import models

    return models


def _map_errors(fn, *args, **kwargs):
    """Traduz erros de negócio/serviço/IA para HTTP 400."""
    try:
        return fn(*args, **kwargs)
    except HTTPException:
        raise
    except ProviderNotConfigured as e:
        raise HTTPException(400, str(e))
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e))


def _get_project(s: Session, project_id: int) -> Project:
    p = s.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(404, "Projeto não encontrado")
    return p


def _get_session_obj(s: Session, project_id: int, session_id: int):
    _get_project(s, project_id)
    CodeReviewSession = _models().CodeReviewSession
    sess = (
        s.query(CodeReviewSession)
        .filter(
            CodeReviewSession.id == session_id,
            CodeReviewSession.project_id == project_id,
        )
        .first()
    )
    if not sess:
        raise HTTPException(404, "Revisão não encontrada")
    return sess


def _get_file_obj(s: Session, sess, file_id: int):
    CodeReviewFile = _models().CodeReviewFile
    f = (
        s.query(CodeReviewFile)
        .filter(
            CodeReviewFile.id == file_id,
            CodeReviewFile.session_id == sess.id,
        )
        .first()
    )
    if not f:
        raise HTTPException(404, "Arquivo da revisão não encontrado")
    return f


def _get_comment_obj(s: Session, sess, comment_id: int):
    CodeReviewComment = _models().CodeReviewComment
    c = (
        s.query(CodeReviewComment)
        .filter(
            CodeReviewComment.id == comment_id,
            CodeReviewComment.session_id == sess.id,
        )
        .first()
    )
    if not c:
        raise HTTPException(404, "Comentário não encontrado")
    return c


def _get_question_obj(s: Session, sess, question_id: int):
    CodeReviewQuestion = _models().CodeReviewQuestion
    q = (
        s.query(CodeReviewQuestion)
        .filter(
            CodeReviewQuestion.id == question_id,
            CodeReviewQuestion.session_id == sess.id,
        )
        .first()
    )
    if not q:
        raise HTTPException(404, "Pergunta não encontrada")
    return q


def _session_summary(sess) -> dict:
    files = list(getattr(sess, "files", []) or [])
    d = _cr().serialize_session(sess)
    d.pop("files", None)
    d["fileCount"] = len(files)
    d["reviewedCount"] = sum(1 for f in files if getattr(f, "reviewed_by_user", False))
    d["ignoredCount"] = sum(1 for f in files if getattr(f, "ignored", False))
    return d


def _session_detail(s: Session, sess) -> dict:
    return _map_errors(_cr().session_detail, s, sess)


def _detail(s: Session, sess) -> dict:
    return _session_detail(s, sess)


def _apply_dismissed(findings_raw: Any, dismissed_ids: list[str]) -> str:
    """Marca/desmarca achados da IA conforme os ids atualmente descartados."""
    if isinstance(findings_raw, str):
        try:
            findings = json.loads(findings_raw or "[]")
        except (ValueError, TypeError):
            findings = []
    else:
        findings = findings_raw or []
    if not isinstance(findings, list):
        findings = []
    ids = {str(i) for i in dismissed_ids}
    for item in findings:
        if not isinstance(item, dict):
            continue
        fid = item.get("id")
        item["dismissed"] = fid is not None and str(fid) in ids
    return json.dumps(findings, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Branches e sessões
# ---------------------------------------------------------------------------


@router.get("/api/projects/{project_id}/code-review/branches")
def code_review_branches(project_id: int, repo_path: str, s: Session = Depends(db)):
    _get_project(s, project_id)
    if not (repo_path or "").strip():
        raise HTTPException(400, "Informe o caminho do repositório (repo_path)")
    return _map_errors(_cr().list_branches, repo_path.strip())


@router.get("/api/projects/{project_id}/code-review/sessions")
def list_code_review_sessions(project_id: int, s: Session = Depends(db)):
    _get_project(s, project_id)
    CodeReviewSession = _models().CodeReviewSession
    sessions = (
        s.query(CodeReviewSession)
        .filter(CodeReviewSession.project_id == project_id)
        .order_by(CodeReviewSession.created_at.desc(), CodeReviewSession.id.desc())
        .all()
    )
    return [_session_summary(sess) for sess in sessions]


@router.post("/api/projects/{project_id}/code-review/sessions", status_code=201)
def create_code_review_session(
    project_id: int, body: SessionBody, s: Session = Depends(db)
):
    _get_project(s, project_id)
    cr = _cr()
    sess = _map_errors(
        cr.create_session,
        s,
        project_id,
        body.repoPath,
        body.baseRef,
        head_ref=body.headRef,
        compare_mode=body.compareMode,
        target_kind=body.targetKind,
        linked_task_id=body.linkedTaskId,
        linked_todo_id=body.linkedTodoId,
    )
    return _session_detail(s, sess)


@router.get("/api/projects/{project_id}/code-review/sessions/{session_id}")
def get_code_review_session(
    project_id: int, session_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    return _session_detail(s, sess)


@router.delete("/api/projects/{project_id}/code-review/sessions/{session_id}")
def delete_code_review_session(
    project_id: int, session_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    s.delete(sess)
    s.commit()
    return {"ok": True}


@router.post(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/revision",
    status_code=201,
)
def create_code_review_revision(
    project_id: int, session_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    nova = _map_errors(_cr().create_revision, s, sess.id)
    return _session_detail(s, nova)


# ---------------------------------------------------------------------------
# Arquivos: diff, revisão por IA e PATCH
# ---------------------------------------------------------------------------


@router.get(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/files/{file_id}/diff"
)
def code_review_file_diff(
    project_id: int, session_id: int, file_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    f = _get_file_obj(s, sess, file_id)
    return _map_errors(_cr().file_patch_dict, s, f)


@router.post(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/files/{file_id}/review"
)
def review_code_review_file(
    project_id: int,
    session_id: int,
    file_id: int,
    body: ReviewBody,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    _get_file_obj(s, sess, file_id)
    ai = _cr_ai()
    lenses = getattr(ai, "LENSES", ())
    if body.lens not in lenses:
        raise HTTPException(400, f"Lente inválida: {body.lens}")
    return _map_errors(ai.review_file, s, file_id, lens=body.lens, force=body.force)


@router.patch(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/files/{file_id}"
)
def patch_code_review_file(
    project_id: int,
    session_id: int,
    file_id: int,
    body: FilePatchBody,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    f = _get_file_obj(s, sess, file_id)
    if body.ignored is not None:
        f.ignored = bool(body.ignored)
    if body.reviewedByUser is not None:
        f.reviewed_by_user = bool(body.reviewedByUser)
        f.reviewed_at = datetime.utcnow() if body.reviewedByUser else None
    if body.userOpinion is not None:
        f.user_opinion = body.userOpinion
    if body.dismissedFindingIds is not None:
        raw = getattr(f, "ai_findings_json", None)
        f.ai_findings_json = _apply_dismissed(raw, body.dismissedFindingIds)
    s.commit()
    return _map_errors(_cr().serialize_file, f)


# ---------------------------------------------------------------------------
# Comentários
# ---------------------------------------------------------------------------


@router.get(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/comments"
)
def list_code_review_comments(
    project_id: int, session_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    cr = _cr()
    comments = (
        s.query(_models().CodeReviewComment)
        .filter(_models().CodeReviewComment.session_id == sess.id)
        .order_by(_models().CodeReviewComment.id.asc())
        .all()
    )
    return [cr.serialize_comment(c) for c in comments]


@router.post(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/files/{file_id}/comments",
    status_code=201,
)
def create_code_review_comment(
    project_id: int,
    session_id: int,
    file_id: int,
    body: CommentBody,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    f = _get_file_obj(s, sess, file_id)
    if body.side not in ("new", "old"):
        raise HTTPException(400, "side deve ser 'new' ou 'old'")
    if body.line < 1:
        raise HTTPException(400, "line deve ser >= 1")
    if not body.body or not body.body.strip():
        raise HTTPException(400, "Comentário vazio")
    CodeReviewComment = _models().CodeReviewComment
    c = CodeReviewComment(
        session_id=sess.id,
        file_id=f.id,
        side=body.side,
        line=body.line,
        body=body.body,
    )
    s.add(c)
    s.commit()
    s.refresh(c)
    return _cr().serialize_comment(c)


@router.patch(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/comments/{comment_id}"
)
def patch_code_review_comment(
    project_id: int,
    session_id: int,
    comment_id: int,
    body: CommentPatchBody,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    c = _get_comment_obj(s, sess, comment_id)
    if body.body is not None:
        if not body.body.strip():
            raise HTTPException(400, "Comentário vazio")
        c.body = body.body
    if body.resolved is not None:
        c.resolved = bool(body.resolved)
    s.commit()
    s.refresh(c)
    return _cr().serialize_comment(c)


@router.delete(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/comments/{comment_id}"
)
def delete_code_review_comment(
    project_id: int, session_id: int, comment_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    c = _get_comment_obj(s, sess, comment_id)
    s.delete(c)
    s.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Perguntas
# ---------------------------------------------------------------------------


@router.get(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/questions"
)
def list_code_review_questions(
    project_id: int, session_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    cr = _cr()
    questions = (
        s.query(_models().CodeReviewQuestion)
        .filter(_models().CodeReviewQuestion.session_id == sess.id)
        .order_by(_models().CodeReviewQuestion.id.asc())
        .all()
    )
    return [cr.serialize_question(q) for q in questions]


@router.post(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/questions",
    status_code=201,
)
def ask_code_review_question(
    project_id: int,
    session_id: int,
    body: QuestionBody,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    if not body.question or not body.question.strip():
        raise HTTPException(400, "Pergunta vazia")
    if body.fileId is not None:
        _get_file_obj(s, sess, body.fileId)
    return _map_errors(
        _cr_ai().ask_question,
        s,
        sess.id,
        body.question,
        file_id=body.fileId,
        include_in_report=body.includeInReport,
    )


@router.patch(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/questions/{question_id}"
)
def patch_code_review_question(
    project_id: int,
    session_id: int,
    question_id: int,
    body: QuestionPatchBody,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    q = _get_question_obj(s, sess, question_id)
    if body.includeInReport is not None:
        q.include_in_report = bool(body.includeInReport)
    s.commit()
    s.refresh(q)
    return _cr().serialize_question(q)


@router.delete(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/questions/{question_id}"
)
def delete_code_review_question(
    project_id: int, session_id: int, question_id: int, s: Session = Depends(db)
):
    sess = _get_session_obj(s, project_id, session_id)
    q = _get_question_obj(s, sess, question_id)
    s.delete(q)
    s.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Relatório e sessão
# ---------------------------------------------------------------------------


@router.post("/api/projects/{project_id}/code-review/sessions/{session_id}/report")
def generate_code_review_report(
    project_id: int,
    session_id: int,
    body: Optional[ReportBody] = None,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    force = body.force if body is not None else True
    return _map_errors(
        _cr_ai().generate_report, s, sess.id, force=force
    )


@router.patch("/api/projects/{project_id}/code-review/sessions/{session_id}")
def patch_code_review_session(
    project_id: int,
    session_id: int,
    body: SessionPatchBody,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    fields = body.model_fields_set
    if "reportMd" in fields and body.reportMd is not None:
        sess.report_md = body.reportMd
    if "shortSummaryMd" in fields and body.shortSummaryMd is not None:
        sess.short_summary_md = body.shortSummaryMd
    if "linkedTaskId" in fields:
        tid = body.linkedTaskId
        if tid is None:
            sess.linked_task_id = None
        else:
            task = (
                s.query(Task)
                .filter(Task.id == tid, Task.project_id == project_id)
                .first()
            )
            if not task:
                raise HTTPException(400, "Card vinculado não encontrado neste projeto")
            sess.linked_task_id = task.id
    if "linkedTodoId" in fields:
        todo_id = body.linkedTodoId
        if todo_id is None:
            sess.linked_todo_id = None
        else:
            todo = s.query(Todo).filter(Todo.id == todo_id).first()
            if not todo or (
                getattr(todo, "project_id", None) is not None
                and todo.project_id != project_id
            ):
                raise HTTPException(400, "TODO vinculado não encontrado neste projeto")
            sess.linked_todo_id = todo.id
    s.commit()
    return _session_detail(s, sess)


# ---------------------------------------------------------------------------
# Exportação Markdown
# ---------------------------------------------------------------------------


@router.get(
    "/api/projects/{project_id}/code-review/sessions/{session_id}/export.md"
)
def export_code_review_md(
    project_id: int,
    session_id: int,
    save: bool = False,
    s: Session = Depends(db),
):
    project = _get_project(s, project_id)
    sess = _get_session_obj(s, project_id, session_id)
    ai = _cr_ai()
    md = _map_errors(ai.ensure_report_markdown, s, sess)
    headers: dict[str, str] = {}
    if save:
        path = _map_errors(ai.save_report_to_folder, project, sess)
        filename = Path(path).name
        headers["X-Saved-File"] = filename
    else:
        filename = _map_errors(ai.export_filename, sess)
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers=headers,
    )


# ---------------------------------------------------------------------------
# Anexar ao card / TODO
# ---------------------------------------------------------------------------


@router.post("/api/projects/{project_id}/code-review/sessions/{session_id}/attach")
def attach_code_review(
    project_id: int,
    session_id: int,
    body: Optional[AttachBody] = None,
    s: Session = Depends(db),
):
    sess = _get_session_obj(s, project_id, session_id)
    include_todo = bool(body.includeInTodoDetails) if body is not None else False
    if not sess.linked_task_id and not sess.linked_todo_id:
        raise HTTPException(400, "Nenhum card ou TODO vinculado à revisão.")
    content = ((sess.short_summary_md or "").strip()) or (sess.report_md or "")
    if not (content or "").strip():
        raise HTTPException(400, "Gere o relatório antes de anexar.")

    task = None
    if sess.linked_task_id:
        task = (
            s.query(Task)
            .filter(
                Task.id == sess.linked_task_id,
                Task.project_id == project_id,
            )
            .first()
        )
        if not task:
            raise HTTPException(404, "Card vinculado não encontrado")

    todo = None
    if sess.linked_todo_id and include_todo:
        todo = s.query(Todo).filter(Todo.id == sess.linked_todo_id).first()
        if not todo:
            raise HTTPException(404, "TODO vinculado não encontrado")
        if (
            getattr(todo, "project_id", None) is not None
            and todo.project_id != project_id
        ):
            raise HTTPException(400, "TODO vinculado não pertence ao projeto")

    task_comment_id = None
    todo_updated = False
    if task is not None:
        c = Comment(
            task_id=task.id,
            body=content,
            type="CODE_REVIEW",
            author="Relay",
        )
        s.add(c)
        s.flush()
        task_comment_id = c.id
    if todo is not None:
        bloco = f"\n\n---\n**Code review:**\n{content}"
        atual = (todo.details or "").rstrip()
        todo.details = f"{atual}{bloco}" if atual else f"---\n**Code review:**\n{content}"
        todo_updated = True
    if task is not None or todo is not None:
        s.commit()
        if task_comment_id is not None:
            task_comment_id = int(task_comment_id)
    return {
        "taskCommentId": task_comment_id,
        "todoId": sess.linked_todo_id,
        "todoUpdated": todo_updated,
    }
