"""Camada de IA, perguntas, relatório e exportação do Code Review assistido.

Toda chamada de modelo passa por `relay.ai.llm` (`invoke_json`/`invoke_text`).
O relatório em Markdown é montado de forma determinística em Python a partir
dos dados persistidos (pareceres, achados, opiniões, comentários e perguntas),
usando a IA apenas para consolidar o parecer geral e os próximos passos.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from relay import code_review
from relay import config as relay_config
from relay.ai import llm
from relay.db.models import (
    CodeReviewFile,
    CodeReviewQuestion,
    CodeReviewSession,
)

LENSES = ("default", "security", "performance", "tests", "architecture")

LENS_INSTRUCTIONS = {
    "default": "Revisão geral: correção, clareza, manutenção e riscos.",
    "security": (
        "Segurança: validação de entrada, autenticação/autorização, injeção, "
        "segredos e dados sensíveis."
    ),
    "performance": (
        "Performance: complexidade, queries/N+1, alocações, I/O, cache e gargalos."
    ),
    "tests": "Testes: cobertura, casos de borda, qualidade dos testes e regressões.",
    "architecture": (
        "Arquitetura: acoplamento, coesão, limites de módulo, contratos e "
        "extensibilidade."
    ),
}

VERDICTS = ("APROVAR", "APROVAR_COM_SUGESTOES", "SOLICITAR_MUDANCAS", "INCONCLUSIVO")
SEVERITIES = ("LOW", "MEDIUM", "HIGH")
PROMPT_VERSION = "1"
MAX_PATCH_CHARS = 60000
MAX_QUESTION_FILE_CHARS = 40000
MAX_QUESTION_SESSION_CHARS = 30000
MAX_REPORT_INPUT_CHARS = 50000
MAX_FINDINGS_PER_FILE = 80


class _FindingOut(BaseModel):
    severity: str = "MEDIUM"
    line: int | None = None
    title: str = ""
    detail: str = ""
    suggestion: str = ""


class _FileReviewOut(BaseModel):
    verdict: str = "INCONCLUSIVO"
    opinion: str = ""
    summary: str = ""
    findings: list[_FindingOut] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class _ReportOut(BaseModel):
    verdict: str = "INCONCLUSIVO"
    overallOpinion: str = ""
    shortSummary: str = ""
    nextSteps: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_active_ai_provider() -> dict | None:
    """Wrapper para o provedor ativo (facilita monkeypatch nos testes)."""
    return relay_config.get_active_ai_provider()


def _active_model_id() -> str:
    provider = get_active_ai_provider() or {}
    return str(provider.get("model") or provider.get("id") or "")


def _strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)
    )


def _truncate(text: str, limit: int, label: str = "conteúdo") -> str:
    """Corta o texto no limite avisando explicitamente que houve truncamento."""
    text = text or ""
    if len(text) <= limit:
        return text
    notice = (
        f"\n\n[... {label} truncado: {len(text)} caracteres, exibindo os "
        f"primeiros {limit}.]"
    )
    keep = max(0, limit - len(notice))
    return text[:keep].rstrip() + notice


def _as_dict(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "dict"):
        return value.dict()
    raise ValueError("Resposta da IA não é um objeto JSON")


def _str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _json_list(raw: Any) -> list:
    if isinstance(raw, list):
        return raw
    if not raw or not isinstance(raw, str):
        return []
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def _norm_verdict(value: Any) -> str:
    verdict = _strip_accents(_str(value)).upper()
    return verdict if verdict in VERDICTS else "INCONCLUSIVO"


def _normalize_file_review(raw: dict) -> dict:
    """Sanitiza a saída da IA antes de validar contra o schema."""
    findings_in = raw.get("findings")
    if not isinstance(findings_in, list):
        findings_in = []
    findings = []
    for item in findings_in:
        if hasattr(item, "model_dump"):
            item = item.model_dump()
        if not isinstance(item, dict):
            item = {"detail": _str(item)}
        findings.append({
            "severity": _str(item.get("severity")) or "MEDIUM",
            "line": _parse_line(item.get("line")),
            "title": _str(item.get("title")),
            "detail": _str(item.get("detail")),
            "suggestion": _str(item.get("suggestion")),
        })
    suggestions_in = raw.get("suggestions")
    if isinstance(suggestions_in, str):
        suggestions_in = [suggestions_in]
    if not isinstance(suggestions_in, list):
        suggestions_in = []
    return {
        "verdict": _str(raw.get("verdict")) or "INCONCLUSIVO",
        "opinion": _str(raw.get("opinion")),
        "summary": _str(raw.get("summary")),
        "findings": findings,
        "suggestions": [str(x) for x in suggestions_in if _str(x)],
    }


def _normalize_report_out(raw: dict) -> dict:
    next_steps = raw.get("nextSteps")
    if next_steps is None:
        next_steps = raw.get("next_steps")
    if isinstance(next_steps, str):
        next_steps = [next_steps]
    if not isinstance(next_steps, list):
        next_steps = []
    return {
        "verdict": _str(raw.get("verdict")) or "INCONCLUSIVO",
        "overallOpinion": _str(raw.get("overallOpinion") or raw.get("overall_opinion")),
        "shortSummary": _str(raw.get("shortSummary") or raw.get("short_summary")),
        "nextSteps": [str(x) for x in next_steps if _str(x)],
    }


def _norm_severity(value: Any) -> str:
    sev = _strip_accents(_str(value)).upper()
    if sev in ("ALTA", "ALTO", "HIGH"):
        return "HIGH"
    if sev in ("MEDIA", "MEDIO", "MEDIUM"):
        return "MEDIUM"
    if sev in ("BAIXA", "BAIXO", "LOW"):
        return "LOW"
    return "MEDIUM"


def _parse_line(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _active_findings(file: CodeReviewFile) -> list[dict]:
    out: list[dict] = []
    for item in _json_list(file.ai_findings_json):
        if isinstance(item, dict) and not item.get("dismissed"):
            out.append(item)
    return out


def _ai_has_content(file: CodeReviewFile) -> bool:
    return (
        file.ai_status == "done"
        and bool(_str(file.ai_opinion) or _active_findings(file))
    )


def _load_risk_flags(session: CodeReviewSession) -> list:
    raw = getattr(session, "risk_flags_json", "") or ""
    if isinstance(raw, list):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("flags") or data.get("risks") or data.get("items") or []
    return data if isinstance(data, list) else []


def _risk_line(risk: Any) -> str:
    if not isinstance(risk, dict):
        return f"- {_str(risk)}"
    severity = _str(risk.get("severity") or "?").upper()
    title = _str(risk.get("title") or risk.get("message") or risk.get("code") or "Risco")
    detail = _str(risk.get("detail") or risk.get("description") or risk.get("message") or "")
    paths = risk.get("paths") or risk.get("files") or []
    if isinstance(paths, str):
        paths = [paths]
    clean_paths = [_str(p) for p in paths if _str(p)]
    location = ""
    if clean_paths:
        location = " (" + ", ".join(f"`{p}`" for p in clean_paths) + ")"
    if detail and detail != title:
        return f"- **[{severity}] {title}** — {detail}{location}"
    return f"- **[{severity}] {title}**{location}"


def _risk_text(risk: Any) -> str:
    if not isinstance(risk, dict):
        return _str(risk)
    severity = _str(risk.get("severity") or "?").upper()
    title = _str(risk.get("title") or risk.get("message") or risk.get("code") or "Risco")
    detail = _str(risk.get("detail") or risk.get("description") or "")
    paths = risk.get("paths") or risk.get("files") or []
    if isinstance(paths, str):
        paths = [paths]
    clean_paths = [_str(p) for p in paths if _str(p)]
    parts = [f"[{severity}] {title}"]
    if detail and detail != title:
        parts.append(detail)
    if clean_paths:
        parts.append("(" + ", ".join(clean_paths) + ")")
    return " ".join(parts)


def _api_url_refs(session: CodeReviewSession) -> tuple[str, str]:
    base_ref = _str(getattr(session, "base_ref", "")) or "base"
    head_ref = _str(getattr(session, "head_ref", "")) or "working tree"
    return base_ref, head_ref


def _compare_mode_label(session: CodeReviewSession) -> str:
    raw = _str(getattr(session, "compare_mode", "")).lower()
    if not raw:
        return "merge-base"
    if raw == "two" or "ponta" in raw or raw in ("tip-to-tip", "head-to-head", "two-dot"):
        return "ponta a ponta"
    if raw == "three" or "merge" in raw:
        return "merge-base"
    return raw


def _files_for_session(s: Any, session: CodeReviewSession) -> list[CodeReviewFile]:
    q = s.query(CodeReviewFile).filter(CodeReviewFile.session_id == session.id)
    return list(q.order_by(CodeReviewFile.path.asc(), CodeReviewFile.id.asc()).all())


def _comments_for_session(s: Any, session: CodeReviewSession) -> list:
    from relay.db.models import CodeReviewComment

    q = s.query(CodeReviewComment).filter(CodeReviewComment.session_id == session.id)
    return list(q.order_by(CodeReviewComment.id.asc()).all())


def _questions_for_session(s: Any, session: CodeReviewSession) -> list[CodeReviewQuestion]:
    q = s.query(CodeReviewQuestion).filter(CodeReviewQuestion.session_id == session.id)
    return list(q.order_by(CodeReviewQuestion.id.asc()).all())


def _side_label(side: str | None) -> str:
    raw = _str(side).lower()
    if raw in ("old", "antigo", "left", "l"):
        return "antigo"
    return "novo"


def _delta_groups(delta: Any) -> dict:
    """Normaliza o delta de rodada para listas de paths em pt/en."""
    out = {"changed": [], "added": [], "removed": []}
    if not delta:
        return out

    def clean(items: Any) -> list[str]:
        if isinstance(items, str):
            items = [items]
        if not isinstance(items, (list, tuple)):
            return []
        result: list[str] = []
        for item in items:
            if isinstance(item, str):
                text = item.strip()
            elif isinstance(item, dict):
                text = _str(
                    item.get("path") or item.get("file") or item.get("name")
                    or item.get("oldPath") or ""
                )
            else:
                text = _str(getattr(item, "path", "") or item)
            if text and text not in result:
                result.append(text)
        return result

    if isinstance(delta, dict):
        def pick(keys: tuple[str, ...]) -> list[str]:
            for key in keys:
                if key in delta:
                    found = clean(delta.get(key))
                    if found:
                        return found
            return []

        out["changed"] = pick(("changedPaths", "changed", "altered", "modified", "alterados"))
        out["added"] = pick(("addedPaths", "added", "adicionados"))
        out["removed"] = pick(("removedPaths", "removed", "deleted", "removidos", "removidas"))
    elif isinstance(delta, (list, tuple)):
        for item in delta:
            if not isinstance(item, dict):
                continue
            path = _str(item.get("path") or item.get("file") or item.get("name"))
            if not path:
                continue
            kind = _str(item.get("change") or item.get("status") or item.get("kind")).lower()
            if "add" in kind or "adicion" in kind:
                out["added"].append(path)
            elif "remov" in kind or "delet" in kind:
                out["removed"].append(path)
            else:
                out["changed"].append(path)
    return out


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

_FILE_REVIEW_SYSTEM = (
    "Você é um revisor de código sênior, rigoroso e construtivo. "
    "Responda em português brasileiro e SOMENTE com um objeto JSON válido no "
    "schema solicitado (verdict, opinion, summary, findings, suggestions). "
    "Analise apenas o diff fornecido. Não invente arquivos, linhas, símbolos "
    "ou problemas que não estejam no diff. Ao citar um problema, use um número "
    "de linha que exista no diff (lado novo/contexto); se não tiver certeza, "
    "use line null. `verdict` deve ser um de: APROVAR, APROVAR_COM_SUGESTOES, "
    "SOLICITAR_MUDANCAS, INCONCLUSIVO. `findings[].severity` deve ser LOW, "
    "MEDIUM ou HIGH. Se faltar evidência, use INCONCLUSIVO."
)

_QUESTION_SYSTEM = (
    "Você é um assistente de code review. Responda em português brasileiro, "
    "com base APENAS no contexto fornecido. Se o contexto não contiver "
    "informação suficiente, diga explicitamente o que falta; não invente "
    "arquivos, linhas ou comportamento. Você responde dúvidas sobre o diff e "
    "não altera nem redefine o veredito da revisão."
)

_REPORT_SYSTEM = (
    "Você consolida uma revisão de código. Responda em português brasileiro e "
    "SOMENTE com um objeto JSON válido no schema solicitado (verdict, "
    "overallOpinion, shortSummary, nextSteps). Baseie-se exclusivamente no "
    "material fornecido; não invente achados, arquivos ou linhas. "
    "`verdict` deve ser um de: APROVAR, APROVAR_COM_SUGESTOES, "
    "SOLICITAR_MUDANCAS, INCONCLUSIVO. `shortSummary` deve ser um resumo curto "
    "pronto para publicar em PR. `nextSteps` deve listar ações concretas."
)


def _file_review_messages(file: CodeReviewFile, info: dict, lens: str,
                          patch: str) -> list[tuple[str, str]]:
    path = _str(info.get("path") or file.path)
    old_path = _str(info.get("oldPath") or file.old_path)
    status = _str(info.get("status") or file.status)
    truncated_patch = _truncate(patch, MAX_PATCH_CHARS, "diff")
    lines = [
        "Revise APENAS o diff textual do arquivo abaixo.",
        "",
        f"Arquivo: {path}",
    ]
    if old_path and old_path != path:
        lines.append(f"Path antigo: {old_path}")
    lines.append(f"Status: {status}")
    lines.append(f"Lente: {lens}")
    lines.append(f"Instrução da lente: {LENS_INSTRUCTIONS[lens]}")
    lines.append("")
    lines.append("Regras:")
    lines.append(
        "- Cite apenas linhas que apareçam no diff deste arquivo (use o número "
        "do lado novo/contexto; para remoções, o número do lado antigo)."
    )
    lines.append("- Se não houver evidência para uma linha, use null; não invente.")
    lines.append(
        "- verdict deve ser APROVAR, APROVAR_COM_SUGESTOES, SOLICITAR_MUDANCAS "
        "ou INCONCLUSIVO."
    )
    lines.append("- severity dos achados deve ser LOW, MEDIUM ou HIGH.")
    lines.append("- Responda somente com JSON válido.")
    lines.append("")
    lines.append("Diff:")
    lines.append("```diff")
    lines.append(truncated_patch)
    lines.append("```")
    return [
        ("system", _FILE_REVIEW_SYSTEM),
        ("user", "\n".join(lines)),
    ]


def _file_question_context(s: Any, file: CodeReviewFile) -> str:
    info = code_review.file_patch_dict(s, file)
    lines = [
        f"Arquivo: {_str(file.path)}",
        f"Status: {_str(file.status)}",
        f"Alterações: +{int(file.additions or 0)}/-{int(file.deletions or 0)}",
    ]
    if file.old_path and file.old_path != file.path:
        lines.append(f"Path antigo: {_str(file.old_path)}")
    if file.ai_status == "done":
        lens = _str(file.ai_lens) or "default"
        verdict = _str(file.ai_verdict) or "INCONCLUSIVO"
        lines.append(f"Parecer da IA ({lens}, {verdict}): {_str(file.ai_opinion)}")
        if _str(file.ai_summary):
            lines.append(f"Resumo da IA: {_str(file.ai_summary)}")
    if _str(file.user_opinion):
        lines.append(f"Opinião do revisor: {_str(file.user_opinion)}")

    binary = bool(info.get("binary")) or bool(file.is_binary)
    if binary:
        lines.append("Arquivo binário: não há diff textual para analisar.")
        return "\n".join(lines)

    patch = _str(info.get("patch"))
    if patch:
        lines.append("")
        lines.append("Diff do arquivo:")
        lines.append("```diff")
        lines.append(_truncate(patch, MAX_QUESTION_FILE_CHARS, "diff"))
        lines.append("```")
    else:
        lines.append("Sem diff textual disponível para este arquivo.")
    return "\n".join(lines)


def _session_question_context(s: Any, session: CodeReviewSession,
                              files: list[CodeReviewFile] | None = None) -> str:
    files = files if files is not None else _files_for_session(s, session)
    base_ref, head_ref = _api_url_refs(session)
    lines = [
        f"Sessão de code review: {_str(session.repo_path) or '(repositório não informado)'}",
        f"Refs: {base_ref} → {head_ref}",
        f"Modo: {_compare_mode_label(session)}",
        f"Rodada: {session.round_no or 1}",
    ]
    risks = _load_risk_flags(session)
    if risks:
        lines.append("Riscos detectados pelas regras:")
        for risk in risks:
            lines.append(f"- {_risk_text(risk)}")
    else:
        lines.append("Riscos detectados pelas regras: nenhum.")

    lines.append("")
    lines.append(f"Arquivos no diff ({len(files)}):")
    for file in files:
        status = _str(file.status)
        flags = []
        if file.ignored:
            flags.append("ignorado")
        if file.is_binary:
            flags.append("binário")
        suffix = f" [{', '.join(flags)}]" if flags else ""
        lines.append(
            f"- {_str(file.path)} ({status}, "
            f"+{int(file.additions or 0)}/-{int(file.deletions or 0)}){suffix}"
        )
        if file.ai_status == "done":
            lens = _str(file.ai_lens) or "default"
            verdict = _str(file.ai_verdict) or "INCONCLUSIVO"
            opinion = _str(file.ai_opinion)
            if opinion:
                lines.append(f"  IA ({lens}, {verdict}): {opinion}")
            else:
                lines.append(f"  IA ({lens}, {verdict})")
            if _str(file.ai_summary):
                lines.append(f"  Resumo IA: {_str(file.ai_summary)}")
            findings = _active_findings(file)
            if findings:
                lines.append("  Achados IA:")
                for f in findings:
                    sev = _norm_severity(f.get("severity"))
                    line = f.get("line")
                    loc = f"linha {line}" if line is not None else "sem linha"
                    title = _str(f.get("title"))
                    detail = _str(f.get("detail"))
                    text = f"    - [{sev}] {loc}"
                    if title and detail:
                        text += f" — {title}: {detail}"
                    elif title or detail:
                        text += f" — {title or detail}"
                    lines.append(text)
        if _str(file.user_opinion):
            lines.append(f"  Opinião do revisor: {_str(file.user_opinion)}")

    text = "\n".join(lines)
    return _truncate(text, MAX_QUESTION_SESSION_CHARS, "contexto da sessão")


def _build_report_payload(
    session: CodeReviewSession,
    files: list[CodeReviewFile],
    comments: list,
    questions: list[CodeReviewQuestion],
    delta: Any,
) -> str:
    base_ref, head_ref = _api_url_refs(session)
    lines = [
        "Sessão de code review",
        f"Repositório: {_str(session.repo_path)}",
        f"Refs: {base_ref} → {head_ref}",
        f"Tipo de alvo: {_str(session.target_kind) or 'branch'}",
        f"Modo: {_compare_mode_label(session)}",
        f"Rodada: {session.round_no or 1}",
        f"SHAs: base={_str(session.base_sha)}; alvo={_str(session.head_sha)}; "
        f"merge-base={_str(session.merge_base_sha)}",
    ]
    risks = _load_risk_flags(session)
    if risks:
        lines.append("Riscos detectados pelas regras:")
        for risk in risks:
            lines.append(f"- {_risk_text(risk)}")
    else:
        lines.append("Riscos detectados pelas regras: nenhum.")

    groups = _delta_groups(delta)
    if delta:
        lines.append(
            "Mudanças desde a rodada anterior: "
            f"alterados={groups['changed'] or '[]'}; "
            f"adicionados={groups['added'] or '[]'}; "
            f"removidos={groups['removed'] or '[]'}"
        )

    comments_by_file: dict[Any, list] = {}
    for comment in comments:
        comments_by_file.setdefault(comment.file_id, []).append(comment)

    lines.append("")
    lines.append("Arquivos:")
    for file in files:
        flags = []
        if file.ignored:
            flags.append("IGNORADO")
        if file.is_binary:
            flags.append("binário")
        suffix = f" [{', '.join(flags)}]" if flags else ""
        lines.append(
            f"### {_str(file.path)} ({_str(file.status)}, "
            f"+{int(file.additions or 0)}/-{int(file.deletions or 0)}){suffix}"
        )
        lines.append(
            "Revisado pelo revisor: "
            + ("sim" if file.reviewed_by_user else "não")
        )
        if _str(file.user_opinion):
            lines.append(f"Opinião do revisor: {_str(file.user_opinion)}")
        if file.ai_status == "done":
            lens = _str(file.ai_lens) or "default"
            verdict = _str(file.ai_verdict) or "INCONCLUSIVO"
            lines.append(f"IA ({lens}, {verdict}): {_str(file.ai_opinion)}")
            if _str(file.ai_summary):
                lines.append(f"Resumo IA: {_str(file.ai_summary)}")
            findings = _active_findings(file)
            if findings:
                lines.append("Achados IA (não descartados):")
                for f in findings:
                    sev = _norm_severity(f.get("severity"))
                    line = f.get("line")
                    loc = f"linha {line}" if line is not None else "sem linha"
                    valid = "sim" if f.get("lineValid", True) else "não"
                    title = _str(f.get("title"))
                    detail = _str(f.get("detail"))
                    suggestion = _str(f.get("suggestion"))
                    item = f"- [{sev}] {loc} (válida no diff: {valid})"
                    if title:
                        item += f" — {title}"
                    if detail:
                        item += f": {detail}"
                    if suggestion:
                        item += f" | sugestão: {suggestion}"
                    lines.append(item)
            suggestions = [str(x) for x in _json_list(file.ai_suggestions_json) if _str(x)]
            if suggestions:
                lines.append("Sugestões IA: " + "; ".join(suggestions))
        else:
            lines.append("IA: não revisado")

        file_comments = sorted(
            comments_by_file.get(file.id, []),
            key=lambda c: (c.line or 0, c.id or 0),
        )
        for comment in file_comments:
            resolved = " [resolvido]" if comment.resolved else ""
            lines.append(
                f"Comentário: {_str(file.path)}:{comment.line} "
                f"({_side_label(comment.side)}): {_str(comment.body)}{resolved}"
            )

    report_questions = [
        q for q in questions if q.include_in_report and _str(q.answer_md)
    ]
    if report_questions:
        lines.append("")
        lines.append("Perguntas e respostas (incluídas no relatório):")
        for q in report_questions:
            lines.append(f"P: {_str(q.question)}")
            lines.append(f"R: {_str(q.answer_md)}")

    return _truncate("\n".join(lines), MAX_REPORT_INPUT_CHARS, "contexto do relatório")


# ---------------------------------------------------------------------------
# Revisão de arquivo pela IA
# ---------------------------------------------------------------------------

def review_file(s: Any, file_id: int, lens: str = "default",
                force: bool = False) -> dict:
    """Revisa um arquivo do diff com a IA e persiste o parecer."""
    file = s.get(CodeReviewFile, file_id)
    if file is None:
        raise ValueError("Arquivo não encontrado")

    lens = _str(lens or "default").lower()
    if lens not in LENSES:
        raise ValueError(f"Lente inválida: {lens}")
    if file.ignored:
        raise ValueError("Arquivo ignorado nesta revisão.")

    info = code_review.file_patch_dict(s, file)
    if info.get("binary"):
        raise ValueError("Arquivo binário não pode ser revisado pela IA.")
    patch = _str(info.get("patch"))
    if not patch.strip():
        raise ValueError("Sem diff textual para revisar.")

    model_id = _active_model_id()
    if (
        not force
        and file.ai_status == "done"
        and file.ai_lens == lens
        and file.ai_prompt_version == PROMPT_VERSION
        and file.ai_model == model_id
        and (file.ai_verdict or file.ai_opinion)
    ):
        return code_review.serialize_file(file)

    try:
        messages = _file_review_messages(file, info, lens, patch)
        parsed = _normalize_file_review(_as_dict(
            llm.invoke_json(messages, schema=_FileReviewOut, temperature=0.2)
        ))
        data = _FileReviewOut.model_validate(parsed)

        verdict = _norm_verdict(data.verdict)
        opinion = _str(data.opinion)
        summary = _str(data.summary)

        parsed_patch = code_review.parse_patch(patch)
        valid_lines = set(parsed_patch.get("newLines") or []) | set(
            parsed_patch.get("oldLines") or []
        )
        findings = []
        for idx, raw in enumerate(data.findings or []):
            if hasattr(raw, "model_dump"):
                raw = raw.model_dump()
            if not isinstance(raw, dict):
                raw = {"detail": _str(raw)}
            line = _parse_line(raw.get("line"))
            findings.append({
                "id": f"f-{idx + 1}",
                "severity": _norm_severity(raw.get("severity")),
                "line": line,
                "lineValid": True if line is None else line in valid_lines,
                "title": _str(raw.get("title")),
                "detail": _str(raw.get("detail")),
                "suggestion": _str(raw.get("suggestion")),
                "dismissed": False,
            })

        suggestions = []
        for item in data.suggestions or []:
            text = _str(item)
            if text:
                suggestions.append(text)
    except Exception as exc:
        file.ai_status = "error"
        file.ai_error = str(exc)[:500]
        s.commit()
        raise

    file.ai_status = "done"
    file.ai_lens = lens
    file.ai_verdict = verdict
    file.ai_opinion = opinion
    file.ai_summary = summary
    file.ai_findings_json = json.dumps(findings, ensure_ascii=False)
    file.ai_suggestions_json = json.dumps(suggestions, ensure_ascii=False)
    file.ai_model = model_id
    file.ai_prompt_version = PROMPT_VERSION
    file.ai_generated_at = datetime.utcnow()
    file.ai_error = ""
    s.commit()
    return code_review.serialize_file(file)


# ---------------------------------------------------------------------------
# Perguntas e respostas
# ---------------------------------------------------------------------------

def ask_question(s: Any, session_id: int, question: str,
                 file_id: int | None = None,
                 include_in_report: bool = False) -> dict:
    """Pergunta à IA sobre um arquivo específico ou sobre a sessão toda."""
    question_text = _str(question)
    if not question_text:
        raise ValueError("Pergunta vazia")

    session = s.get(CodeReviewSession, session_id)
    if session is None:
        raise ValueError("Sessão de code review não encontrada.")

    file = None
    if file_id is not None:
        file = s.get(CodeReviewFile, file_id)
        if file is None or file.session_id != session_id:
            raise ValueError("Arquivo não encontrado nesta revisão.")

    if file is not None:
        context = _file_question_context(s, file)
    else:
        context = _session_question_context(s, session)

    model_id = _active_model_id()
    messages = [
        ("system", _QUESTION_SYSTEM),
        ("user", f"Pergunta: {question_text}\n\nContexto da revisão:\n{context}"),
    ]
    answer = llm.invoke_text(messages, temperature=0.2)
    answer_md = _str(getattr(answer, "content", answer))
    if not answer_md:
        answer_md = str(answer or "").strip()

    row = CodeReviewQuestion(
        session_id=session_id,
        file_id=file_id if file is not None else None,
        question=question_text,
        answer_md=answer_md,
        model=model_id,
        include_in_report=bool(include_in_report),
        created_at=datetime.utcnow(),
    )
    s.add(row)
    s.commit()
    s.refresh(row)
    return code_review.serialize_question(row)


# ---------------------------------------------------------------------------
# Relatório
# ---------------------------------------------------------------------------

def _finding_markdown(finding: dict) -> str:
    severity = _norm_severity(finding.get("severity"))
    line = _parse_line(finding.get("line"))
    loc = f"linha {line}" if line is not None else "sem linha"
    title = _str(finding.get("title"))
    detail = _str(finding.get("detail"))
    suggestion = _str(finding.get("suggestion"))
    line_md = f"- **[{severity}] {loc}**"
    if title and detail:
        line_md += f" — {title}: {detail}"
    elif title or detail:
        line_md += f" — {title or detail}"
    if suggestion:
        line_md += f" **Sugestão:** {suggestion}"
    if line is not None and not finding.get("lineValid", True):
        line_md += "\n    _(linha não encontrada no diff)_"
    return line_md


def _coverage_stats(files: list[CodeReviewFile]) -> dict:
    ignored = [f for f in files if f.ignored]
    active = [f for f in files if not f.ignored]
    reviewed_user = [f for f in files if f.reviewed_by_user]
    reviewed_ai = [f for f in files if _ai_has_content(f)]
    pending = [
        f for f in active
        if not f.reviewed_by_user and not _ai_has_content(f)
    ]
    reviewed_any = [
        f for f in active
        if f.reviewed_by_user or _ai_has_content(f)
    ]
    return {
        "total": len(files),
        "ignored": ignored,
        "active": active,
        "reviewed_user": reviewed_user,
        "reviewed_ai": reviewed_ai,
        "pending": pending,
        "reviewed_any": reviewed_any,
    }


def _consolidated_findings(files: list[CodeReviewFile]) -> list[tuple[str, dict]]:
    items: list[tuple[str, dict]] = []
    for file in files:
        if file.ignored:
            continue
        for finding in _active_findings(file):
            items.append((_str(file.path), finding))
    return items


def _consolidated_md(files: list[CodeReviewFile]) -> list[str]:
    grouped: dict[str, list[str]] = {"HIGH": [], "MEDIUM": [], "LOW": []}
    for path, finding in _consolidated_findings(files):
        severity = _norm_severity(finding.get("severity"))
        grouped.setdefault(severity, []).append((path, finding))
    lines: list[str] = []
    for severity in ("HIGH", "MEDIUM", "LOW"):
        entries = grouped.get(severity) or []
        if not entries:
            continue
        lines.append(f"### {severity}")
        for path, finding in entries:
            line = _parse_line(finding.get("line"))
            loc = f"{path}:{line}" if line is not None else path
            title = _str(finding.get("title"))
            detail = _str(finding.get("detail"))
            text = f"- `{loc}`"
            if title and detail:
                text += f" — {title} ({detail})"
            elif title or detail:
                text += f" — {title or detail}"
            lines.append(text)
        lines.append("")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _delta_markdown_section(delta: Any) -> list[str]:
    groups = _delta_groups(delta)
    if not delta:
        return ["Esta é a primeira rodada."]
    lines = []
    labels = (
        ("changed", "Alterados"),
        ("added", "Adicionados"),
        ("removed", "Removidos"),
    )
    for key, label in labels:
        paths = groups[key]
        if paths:
            lines.append(
                f"- **{label}:** " + ", ".join(f"`{p}`" for p in paths)
            )
    if not lines:
        lines.append("Nenhuma mudança de arquivos desde a rodada anterior.")
    return lines


def _build_report_markdown(
    session: CodeReviewSession,
    parsed: dict,
    files: list[CodeReviewFile],
    comments: list,
    questions: list[CodeReviewQuestion],
    delta: Any,
    generated: datetime,
    model_id: str,
) -> tuple[str, str]:
    verdict = _norm_verdict(parsed.get("verdict"))
    overall_opinion = _str(parsed.get("overallOpinion") or parsed.get("overall_opinion"))
    short_summary = _str(parsed.get("shortSummary") or parsed.get("short_summary"))
    next_steps = [
        _str(x) for x in (parsed.get("nextSteps") or parsed.get("next_steps") or [])
        if _str(x)
    ]

    base_ref, head_ref = _api_url_refs(session)
    stats = _coverage_stats(files)
    ignored_files = sorted(stats["ignored"], key=lambda f: _str(f.path))
    active_files = sorted(stats["active"], key=lambda f: _str(f.path))
    pending_files = sorted(stats["pending"], key=lambda f: _str(f.path))
    risks = _load_risk_flags(session)

    comments_by_file: dict[Any, list] = {}
    for comment in comments:
        comments_by_file.setdefault(comment.file_id, []).append(comment)

    md: list[str] = []
    md.append(f"# Code Review — {base_ref} → {head_ref}")
    md.append("")
    md.append(f"**Repositório:** `{_str(session.repo_path)}`")
    md.append(
        f"**Modo:** {_compare_mode_label(session)} · "
        f"**Rodada:** {session.round_no or 1}"
    )
    md.append(
        f"**SHAs:** base `{_str(session.base_sha) or '—'}` · "
        f"alvo `{_str(session.head_sha) or '—'}` · "
        f"merge-base `{_str(session.merge_base_sha) or '—'}`"
    )
    md.append(f"**Gerado em:** {generated.strftime('%d/%m/%Y %H:%M')}")
    md.append("")

    md.append("## Parecer geral")
    md.append(f"**Veredito:** {verdict}")
    if overall_opinion:
        md.append("")
        md.append(overall_opinion)
    md.append("")

    md.append("## Cobertura")
    md.append(f"- Arquivos no diff: {stats['total']}")
    md.append(f"- Revisados pelo revisor: {len(stats['reviewed_user'])}")
    md.append(f"- Revisados pela IA: {len(stats['reviewed_ai'])}")
    md.append(f"- Ignorados: {len(ignored_files)}")
    md.append(f"- Pendentes: {len(pending_files)}")
    if pending_files:
        for file in pending_files:
            md.append(f"  - `{_str(file.path)}` (pendente)")
    if ignored_files:
        for file in ignored_files:
            md.append(f"  - `{_str(file.path)}` (ignorado)")
    md.append("")

    md.append("## Riscos detectados")
    if risks:
        for risk in risks:
            md.append(_risk_line(risk))
    else:
        md.append("- Nenhum risco detectado pelas regras.")
    md.append("")

    md.append("## Arquivos")
    md.append("")
    for file in active_files:
        path = _str(file.path)
        md.append(
            f"### `{path}` ({_str(file.status)}, "
            f"+{int(file.additions or 0)}/-{int(file.deletions or 0)})"
        )
        if file.ai_status == "done":
            lens = _str(file.ai_lens) or "default"
            verdict_file = _str(file.ai_verdict) or "INCONCLUSIVO"
            opinion = _str(file.ai_opinion) or "—"
            md.append(f"- **IA ({lens}, {verdict_file}):** {opinion}")
        else:
            md.append("- **IA:** Não revisado pela IA")
        md.append(f"- **Resumo IA:** {_str(file.ai_summary)}")

        findings = _active_findings(file)
        md.append("- **Achados:**")
        if findings:
            for finding in findings:
                md.append("  " + _finding_markdown(finding))
        else:
            md.append("  - Nenhum achado.")

        suggestions = [
            _str(x) for x in _json_list(file.ai_suggestions_json) if _str(x)
        ]
        md.append("- **Sugestões:**")
        if suggestions:
            for suggestion in suggestions:
                md.append(f"  - {suggestion}")
        else:
            md.append("  - Nenhuma sugestão.")

        md.append(f"- **Opinião do revisor:** {_str(file.user_opinion) or '—'}")

        file_comments = sorted(
            comments_by_file.get(file.id, []),
            key=lambda c: (c.line or 0, c.id or 0),
        )
        md.append("- **Comentários:**")
        if file_comments:
            for comment in file_comments:
                resolved = " _(resolvido)_" if comment.resolved else ""
                md.append(
                    f"  - `{path}:{comment.line}` "
                    f"({_side_label(comment.side)}): {_str(comment.body)}{resolved}"
                )
        else:
            md.append("  - Nenhum comentário.")
        md.append("")

    if ignored_files:
        md.append("### Ignorados")
        for file in ignored_files:
            md.append(
                f"- `{_str(file.path)}` ({_str(file.status)}, "
                f"+{int(file.additions or 0)}/-{int(file.deletions or 0)})"
            )
        md.append("")

    md.append("## Achados consolidados")
    consolidated = _consolidated_md(files)
    if consolidated:
        md.extend(consolidated)
    else:
        md.append("Nenhum achado.")
    md.append("")

    md.append("## Perguntas e respostas")
    report_questions = [
        q for q in questions if q.include_in_report and _str(q.answer_md)
    ]
    if report_questions:
        items = []
        for q in report_questions:
            items.append(f"**P:** {_str(q.question)}\n\n**R:** {_str(q.answer_md)}")
        md.append("\n\n---\n\n".join(items))
    else:
        md.append("Nenhuma pergunta incluída no relatório.")
    md.append("")

    md.append("## Mudanças desde a revisão anterior")
    md.extend(_delta_markdown_section(delta))
    md.append("")

    md.append("## Próximos passos")
    if next_steps:
        for step in next_steps:
            md.append(f"- {step}")
    else:
        md.append("- Nenhum próximo passo indicado.")
    md.append("")

    report_md = "\n".join(md).rstrip() + "\n"

    # Resumo curto pronto para o PR.
    summary_verdict = verdict
    all_findings = _consolidated_findings(files)
    high = sum(1 for _, f in all_findings if _norm_severity(f.get("severity")) == "HIGH")
    medium = sum(1 for _, f in all_findings if _norm_severity(f.get("severity")) == "MEDIUM")
    summary_lines = [
        f"**Code Review — {base_ref} → {head_ref}**",
        f"**Veredito:** {summary_verdict}",
    ]
    summary_text = short_summary or overall_opinion
    if summary_text:
        summary_lines.append(summary_text)
    summary_lines.append(
        f"**Cobertura:** {len(stats['reviewed_any'])}/{stats['total']} "
        f"arquivos revisados · {len(all_findings)} achados "
        f"({high} altos / {medium} médios)"
    )
    if delta:
        groups = _delta_groups(delta)
        delta_bits = []
        if groups["changed"]:
            delta_bits.append(f"{len(groups['changed'])} alterado(s)")
        if groups["added"]:
            delta_bits.append(f"{len(groups['added'])} adicionado(s)")
        if groups["removed"]:
            delta_bits.append(f"{len(groups['removed'])} removido(s)")
        if delta_bits:
            summary_lines.append(
                "Mudou desde a rodada anterior: " + ", ".join(delta_bits)
            )
    short_summary_md = "\n".join(summary_lines) + "\n"
    return report_md, short_summary_md


def generate_report(s: Any, session_id: int, force: bool = True) -> dict:
    """Consolida pareceres, achados, comentários e perguntas em um relatório."""
    session = s.get(CodeReviewSession, session_id)
    if session is None:
        raise ValueError("Sessão de code review não encontrada.")

    if not force and _str(session.report_md):
        return code_review.session_detail(s, session)

    files = _files_for_session(s, session)
    comments = _comments_for_session(s, session)
    questions = _questions_for_session(s, session)

    has_review = any(_ai_has_content(f) for f in files)
    has_user_opinion = any(bool(_str(f.user_opinion)) for f in files)
    if not (has_review or has_user_opinion or comments):
        raise ValueError("Nenhum parecer ou anotação para gerar o relatório.")

    delta = None
    delta_fn = getattr(code_review, "session_delta", None)
    if callable(delta_fn):
        try:
            delta = delta_fn(s, session)
        except Exception:  # noqa: BLE001
            delta = None

    payload = _build_report_payload(session, files, comments, questions, delta)
    messages = [
        ("system", _REPORT_SYSTEM),
        (
            "user",
            "Consolide a revisão abaixo em um parecer geral e próximos passos. "
            "Responda somente com JSON no schema solicitado.\n\n" + payload,
        ),
    ]
    parsed_raw = _normalize_report_out(_as_dict(
        llm.invoke_json(messages, schema=_ReportOut, temperature=0.2)
    ))
    parsed_model = _ReportOut.model_validate(parsed_raw)
    parsed = parsed_model.model_dump()
    parsed["verdict"] = _norm_verdict(parsed.get("verdict"))
    parsed["overallOpinion"] = _str(parsed.get("overallOpinion"))
    parsed["shortSummary"] = _str(parsed.get("shortSummary"))
    parsed["nextSteps"] = [
        _str(x) for x in (parsed.get("nextSteps") or []) if _str(x)
    ]

    model_id = _active_model_id()
    generated = datetime.utcnow()
    report_md, short_summary_md = _build_report_markdown(
        session, parsed, files, comments, questions, delta, generated, model_id,
    )
    session.report_md = report_md
    session.short_summary_md = short_summary_md
    session.report_generated_at = generated
    session.report_model = model_id
    s.commit()
    return code_review.session_detail(s, session)


# ---------------------------------------------------------------------------
# Exportação
# ---------------------------------------------------------------------------

def ensure_report_markdown(s: Any, session: CodeReviewSession) -> str:
    """Valida que a sessão possui relatório gerado e devolve o Markdown."""
    if session is None or not _str(getattr(session, "report_md", "")):
        raise ValueError("Gere o relatório antes de exportar.")
    return session.report_md


def _slug_ref(ref: str, fallback: str) -> str:
    raw = _str(ref)
    if not raw:
        return fallback
    text = _strip_accents(raw).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return text or fallback


def slug_filename(session: CodeReviewSession) -> str:
    """Nome base seguro (sem acentos/espaços) para o relatório Markdown."""
    base_ref = _str(getattr(session, "base_ref", ""))
    head_ref = _str(getattr(session, "head_ref", ""))
    if not head_ref or head_ref.lower() in ("worktree", "working tree"):
        head_fallback = "worktree"
    else:
        head_fallback = "head"
    base_slug = _slug_ref(base_ref, "base")
    head_slug = _slug_ref(head_ref, head_fallback)
    return f"code-review-{base_slug}-{head_slug}.md"


def export_filename(session: CodeReviewSession, number: int | None = None) -> str:
    """Nome do arquivo exportado, opcionalmente prefixado com NN-."""
    slug = slug_filename(session)
    if number is None:
        return slug
    return f"{int(number):02d}-{slug}"


_EXPORT_NUMBER_RE = re.compile(r"^(\d+)[-_].*\.md$", re.IGNORECASE)


def next_export_number(dest_dir: Path) -> int:
    """Próximo número sequencial (NN) dos relatórios Markdown na pasta."""
    base = Path(dest_dir)
    if not base.exists() or not base.is_dir():
        return 1
    highest = 0
    try:
        entries = list(base.iterdir())
    except OSError:
        return 1
    for entry in entries:
        if not entry.is_file():
            continue
        match = _EXPORT_NUMBER_RE.match(entry.name)
        if not match:
            continue
        try:
            number = int(match.group(1))
        except ValueError:
            continue
        if number > highest:
            highest = number
    return highest + 1


def save_report_to_folder(project: Any, session: CodeReviewSession) -> Path:
    """Salva o relatório Markdown na pasta configurada do projeto."""
    dest = _str(getattr(project, "code_review_path", ""))
    if not dest:
        raise ValueError(
            "Configure a pasta de destino do projeto antes de salvar o relatório."
        )
    base = Path(dest).expanduser()
    if not base.is_absolute():
        raise ValueError("A pasta de destino deve ser um caminho absoluto.")
    if base.exists() and not base.is_dir():
        raise ValueError("A pasta de destino não é um diretório.")
    markdown = ensure_report_markdown(None, session)
    base.mkdir(parents=True, exist_ok=True)
    number = next_export_number(base)
    path = base / export_filename(session, number)
    path.write_text(markdown, encoding="utf-8")
    return path
