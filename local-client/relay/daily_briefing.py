"""Relatório do dia anterior por projeto (gerado no início do dia).

O Relay deve abrir o dia já sabendo o que aconteceu ontem: cards movidos,
concluídos, criados, comentários e registros da daily. Os fatos vêm do banco
(sem inventar), e o texto é escrito pela IA quando há provedor configurado —
sem provedor, cai num resumo por regras (heurística) igualmente útil.

Persistido em `project_daily_briefings` (um por projeto/dia). É o que o
`daily_startup` gera automaticamente na primeira abertura do dia.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta

_SYSTEM = """Você resume o dia anterior de um projeto de desenvolvimento para o
próprio responsável retomar o trabalho. Escreva em português do Brasil, direto,
em até 6 linhas curtas (texto puro, sem markdown, sem tabela). Estrutura:
1. o que avançou (cite códigos de cards e módulos);
2. o que foi concluído/entregue;
3. o que ficou parado ou em risco;
4. o próximo passo sugerido.
Use SOMENTE os fatos fornecidos. Se não houver movimento, diga isso em uma
frase e sugira retomar pelo card mais antigo."""

_USER = """Projeto: {projeto} ({key})
Dia analisado: {dia}
Fatos:
{fatos}

Escreva o resumo do dia anterior:"""


def _periodo(dia: date):
    # O banco grava timestamps em UTC; o dia é local. Sem a conversão, o que
    # aconteceu à noite cai no dia seguinte e o resumo sai vazio.
    from relay.timeutil import limites_utc

    return limites_utc(dia, dia)


def collect_facts(session, project, dia: date) -> dict:
    """Fatos do dia no banco: movimento, conclusão, criação, comentários e daily."""
    from relay.db.models import ActivityLog, Comment, ProjectDailyEntry, Task

    inicio, fim = _periodo(dia)
    tasks = (
        session.query(Task)
        .filter(Task.project_id == project.id, Task.deleted_at.is_(None))
        .all()
    )
    por_id = {t.id: t for t in tasks}

    movidos = []
    logs = (
        session.query(ActivityLog)
        .filter(
            ActivityLog.entity_type == "task",
            ActivityLog.action == "moved",
            ActivityLog.created_at >= inicio,
            ActivityLog.created_at < fim,
        )
        .order_by(ActivityLog.created_at)
        .all()
    )
    for log in logs:
        task = por_id.get(log.entity_id)
        if not task:
            continue
        movidos.append({
            "code": task.code,
            "title": task.title[:120],
            "movimento": (log.detail or "")[:200],
        })

    concluidos = [
        {"code": t.code, "title": t.title[:120]}
        for t in tasks
        if t.done_at and inicio <= t.done_at < fim
    ]
    criados = [
        {"code": t.code, "title": t.title[:120]}
        for t in tasks
        if t.created_at and inicio <= t.created_at < fim
    ]
    comentarios = (
        session.query(Comment)
        .join(Task, Task.id == Comment.task_id)
        .filter(
            Task.project_id == project.id,
            Comment.created_at >= inicio,
            Comment.created_at < fim,
        )
        .count()
    )
    registros = (
        session.query(ProjectDailyEntry)
        .filter(
            ProjectDailyEntry.project_id == project.id,
            ProjectDailyEntry.date == dia.isoformat(),
        )
        .order_by(ProjectDailyEntry.sort_order)
        .all()
    )
    daily = [
        {
            "kind": r.kind,
            "title": (r.title or "")[:120],
            "body": (r.body or "")[:300],
        }
        for r in registros
    ]

    return {
        "date": dia.isoformat(),
        "project": project.name,
        "key": project.key,
        "moved": movidos,
        "completed": concluidos,
        "created": criados,
        "comments": comentarios,
        "daily": daily,
        "total_moves": len(movidos),
    }


def heuristic_summary(facts: dict) -> str:
    """Resumo por regras (sem IA): mesma informação, texto montado do banco."""
    dia = facts["date"]
    try:
        dia_fmt = datetime.strptime(dia, "%Y-%m-%d").strftime("%d/%m")
    except ValueError:
        dia_fmt = dia
    partes = [f"Em {dia_fmt}, {facts['project']}:"]
    if facts["moved"]:
        partes.append(f"{facts['total_moves']} movimentação(ões) no board — " + "; ".join(
            f"{m['code']} {m['movimento']}" for m in facts["moved"][:6]
        ) + ".")
    if facts["completed"]:
        partes.append("Concluídos: " + ", ".join(c["code"] for c in facts["completed"][:8]) + ".")
    if facts["created"]:
        partes.append("Criados: " + ", ".join(c["code"] for c in facts["created"][:8]) + ".")
    if facts["comments"]:
        partes.append(f"{facts['comments']} comentário(s) registrado(s).")
    if facts["daily"]:
        temas = [d["title"] or d["body"] for d in facts["daily"] if (d["title"] or d["body"])]
        if temas:
            partes.append("Daily: " + "; ".join(temas[:4]) + ".")
    if not (facts["moved"] or facts["completed"] or facts["created"] or facts["comments"] or facts["daily"]):
        partes.append("Sem movimentação registrada no dia — retome pelo card mais antigo em aberto.")
        return " ".join(partes)
    partes.append("Próximo passo: revisar o que ficou em teste e destravar pendências.")
    return " ".join(partes)


def generate(session, project, dia: date, *, refresh: bool = False,
             use_ai: bool = True, timeout: int = 120) -> dict:
    """Lê ou gera (e persiste) o resumo do dia anterior do projeto."""
    from relay.db.models import ProjectDailyBriefing

    existente = (
        session.query(ProjectDailyBriefing)
        .filter(ProjectDailyBriefing.project_id == project.id,
                ProjectDailyBriefing.date == dia.isoformat())
        .first()
    )
    if existente is not None and not refresh:
        return _como_dict(existente)

    fatos = collect_facts(session, project, dia)
    vazio = not (
        fatos["moved"] or fatos["completed"] or fatos["created"]
        or fatos["comments"] or fatos["daily"]
    )
    resumo, engine, modelo = "", "empty", ""
    if vazio:
        resumo = heuristic_summary(fatos)
    else:
        if use_ai:
            try:
                from relay.ai.llm import invoke_text

                provedor = None
                try:
                    from relay.config import get_active_ai_provider
                    provedor = get_active_ai_provider() or {}
                except Exception:  # noqa: BLE001
                    provedor = {}
                resumo = invoke_text(
                    [("system", _SYSTEM),
                     ("user", _USER.format(
                         projeto=project.name, key=project.key,
                         dia=dia.isoformat(),
                         fatos=json.dumps(fatos, ensure_ascii=False)[:6000],
                     ))],
                    temperature=0.2, timeout=timeout,
                ).strip()
                engine = "llm"
                modelo = str((provedor or {}).get("model") or "")
            except Exception:  # noqa: BLE001
                resumo = ""
        if not resumo:
            resumo, engine = heuristic_summary(fatos), "heuristic"

    if existente is None:
        existente = ProjectDailyBriefing(project_id=project.id, date=dia.isoformat())
        session.add(existente)
    existente.facts_json = json.dumps(fatos, ensure_ascii=False)
    existente.summary = resumo
    existente.engine = engine
    existente.model = modelo
    session.commit()
    session.refresh(existente)
    return _como_dict(existente)


def _como_dict(row) -> dict:
    return {
        "id": row.id,
        "projectId": row.project_id,
        "date": row.date,
        "summary": row.summary,
        "engine": row.engine,
        "model": row.model,
        "facts": json.loads(row.facts_json or "{}"),
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


def get_briefings(session, dia: date, project_id: int | None = None) -> list[dict]:
    from relay.db.models import Project, ProjectDailyBriefing

    q = (
        session.query(ProjectDailyBriefing, Project)
        .join(Project, Project.id == ProjectDailyBriefing.project_id)
        .filter(ProjectDailyBriefing.date == dia.isoformat())
    )
    if project_id is not None:
        q = q.filter(ProjectDailyBriefing.project_id == project_id)
    saida = []
    for row, projeto in q.order_by(ProjectDailyBriefing.project_id).all():
        item = _como_dict(row)
        item["projectKey"] = projeto.key
        item["projectName"] = projeto.name
        saida.append(item)
    return saida
