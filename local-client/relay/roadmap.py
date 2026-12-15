"""Roadmap visual automático do projeto (para liderança não técnica).

Não exige cadastro à parte: sai do próprio board. O que entra:

- **Trilhas por módulo**: as labels de módulo do projeto, com progresso
  entregue/testado/em desenvolvimento e as sub-entregas (ondas/E1..En).
- **Fases**: sprints com datas, status e progresso dos cards.
- **Marcos**: metas (Goals) com data e prazo do projeto.
- **Próximos**: módulos com mais trabalho pendente.

Linguagem neutra e percentuais arredondados; nada de códigos de card. Cartões
despriorizados no backbone (To do) ficam fora, como nas métricas.
"""
from __future__ import annotations

from datetime import date, datetime

STATUS = ("done", "testing", "development", "planned")


def _pct(parte: float, total: float) -> int:
    return round((parte / total) * 100) if total else 0


def _status(modulo: dict) -> str:
    total = modulo.get("total") or 0
    done = modulo.get("done") or 0
    tested = modulo.get("tested") or 0
    developed = modulo.get("developed") or 0
    if total and done >= total:
        return "done"
    if tested:
        return "testing"
    if developed:
        return "development"
    return "planned"


def build_roadmap(session, project, exclude_ids=None,
                  exclude_deprioritized: bool = True) -> dict:
    """Roadmap com os mesmos filtros do summary (`exclude`, `excludeDeprioritized`).

    O padrão (`excludeDeprioritized=True`) é o da UI e da rotina automática:
    despriorizado no backlog fica fora, como nas métricas.
    """
    from relay.db.models import BoardColumn, Goal, Sprint
    from relay.dimensions import (
        aggregate_dimensions,
        delivered_ids,
        dev_done_column,
        tested_ids,
    )
    from relay.metrics_summary import apply_metric_filters, project_task_pool

    colunas = (
        session.query(BoardColumn)
        .filter(BoardColumn.project_id == project.id)
        .order_by(BoardColumn.order)
        .all()
    )
    done_ids = {c.id for c in colunas if c.is_done}

    tarefas = project_task_pool(session, project.id, done_ids)
    tarefas = apply_metric_filters(tarefas, colunas, exclude_ids,
                                   exclude_deprioritized)
    # tarefa local é lembrete pessoal: não entra no roadmap
    tarefas = [t for t in tarefas if not getattr(t, "is_local", False)]

    dimensoes = aggregate_dimensions(tarefas, done_ids, colunas)
    entregues_ids = delivered_ids(colunas, done_ids)
    testadas_ids = tested_ids(colunas, done_ids)

    total = len(tarefas)
    done = sum(1 for t in tarefas if t.column_id in entregues_ids)
    tested = sum(1 for t in tarefas if t.column_id in testadas_ids)
    coluna_dev = dev_done_column(colunas)
    dev_ids = (
        {c.id for c in colunas if c.order >= coluna_dev.order}
        if coluna_dev is not None else set(done_ids)
    )
    developed = sum(1 for t in tarefas if t.column_id in dev_ids)

    modulos = []
    for m in dimensoes.get("modules", []):
        if not (m.get("total") or 0):
            continue
        entregas = [
            {
                "label": s.get("label") or s.get("name"),
                "total": s.get("total") or 0,
                "done": s.get("done") or 0,
                "pct": s.get("pct") or 0,
            }
            for s in (m.get("submodules") or [])
            if (s.get("total") or 0)
        ]
        modulos.append({
            "key": m.get("name"),
            "label": m.get("label") or m.get("name"),
            "total": m.get("total") or 0,
            "done": m.get("done") or 0,
            "pct": m.get("pct") or 0,
            "tested": m.get("tested") or 0,
            "testedPct": m.get("testedPct") or 0,
            "developed": m.get("developed") or 0,
            "developedPct": m.get("developedPct") or 0,
            "status": _status(m),
            "deliveries": entregas,
        })
    modulos_done = sum(1 for m in modulos if m["status"] == "done")

    # fases = sprints (nome, datas, progresso dos cards da sprint)
    sprints = (
        session.query(Sprint)
        .filter(Sprint.project_id == project.id)
        .order_by(Sprint.sort_order, Sprint.id)
        .all()
    )
    # fases = sprints (nome, datas, status e progresso dos cards)
    # `pct`/`done` usam a regra de entregue (paridade com o summary);
    # `formal*` usa só a conclusão formal (paridade com o board:
    # `progress`/`doneCount`). `attention` marca a divergência que confunde
    # ("100% mas PLANEJADA").
    fases = []
    for sp in sprints:
        da_sprint = [t for t in tarefas if t.sprint_id == sp.id]
        total_s = len(da_sprint)
        done_s = sum(1 for t in da_sprint if t.column_id in entregues_ids)
        formal_s = sum(1 for t in da_sprint if t.column_id in done_ids)
        pct_s = _pct(done_s, total_s)
        attention = None
        if total_s and pct_s == 100 and sp.status != "CONCLUIDA":
            attention = "ready_to_close"  # 100% entregue mas sprint ainda aberta
        elif sp.status == "CONCLUIDA" and pct_s < 100:
            attention = "closed_incomplete"  # fechada sem tudo entregue
        fases.append({
            "id": sp.id,
            "name": sp.name,
            "goal": sp.goal or "",
            "status": sp.status or "PLANEJADA",
            "startDate": sp.start_date.date().isoformat() if sp.start_date else None,
            "endDate": sp.end_date.date().isoformat() if sp.end_date else None,
            "total": total_s,
            "done": done_s,
            "pct": pct_s,
            "formalDone": formal_s,
            "formalPct": _pct(formal_s, total_s),
            "attention": attention,
        })

    # metas viram marcos (progresso pelo filtro de cada meta)
    metas = (
        session.query(Goal)
        .filter(Goal.project_id == project.id)
        .order_by(Goal.due_date.is_(None), Goal.due_date)
        .all()
    )
    marcos = []
    for g in metas:
        alvo = tarefas
        if g.tag:
            alvo = [t for t in alvo if any((lb.name or "") == g.tag for lb in t.labels)]
        if g.epic_id:
            alvo = [t for t in alvo if any(e.id == g.epic_id for e in (t.epics or []))]
        if g.sprint_id:
            alvo = [t for t in alvo if t.sprint_id == g.sprint_id]
        feitas = sum(1 for t in alvo if t.column_id in entregues_ids)
        marcos.append({
            "kind": "goal",
            "name": g.name,
            "date": g.due_date.date().isoformat() if g.due_date else None,
            "pct": _pct(feitas, len(alvo)),
            "total": len(alvo),
            "done": feitas,
        })
    if project.target_date:
        marcos.append({
            "kind": "target",
            "name": f"Prazo do projeto — {project.name}",
            "date": project.target_date.date().isoformat(),
            "pct": _pct(done, total),
            "total": total,
            "done": done,
        })
    marcos.sort(key=lambda m: (m["date"] or "9999-12-31"))

    proximos = [
        {"label": m["label"], "pending": m["total"] - m["done"], "pct": m["pct"]}
        for m in sorted(modulos, key=lambda x: (-(x["total"] - x["done"]), x["label"]))
        if m["total"] > m["done"]
    ][:5]

    return {
        "projectId": project.id,
        "projectKey": project.key,
        "projectName": project.name,
        "targetDate": project.target_date.date().isoformat() if project.target_date else None,
        "daysLeft": _dias_restantes(project.target_date.date().isoformat() if project.target_date else None),
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "overall": {
            "total": total,
            "done": done,
            "pct": _pct(done, total),
            "tested": tested,
            "testedPct": _pct(tested, total),
            "developed": developed,
            "developedPct": _pct(developed, total),
            "modules": len(modulos),
            "modulesDone": modulos_done,
        },
        "modules": modulos,
        "sprints": fases,
        "milestones": marcos,
        "next": proximos,
        "filters": {
            "excluded": sorted(set(exclude_ids or ())),
            "excludeDeprioritized": bool(exclude_deprioritized),
        },
    }


def _dias_restantes(iso: str | None) -> int | None:
    if not iso:
        return None
    try:
        return (date.fromisoformat(iso) - date.today()).days
    except ValueError:
        return None
