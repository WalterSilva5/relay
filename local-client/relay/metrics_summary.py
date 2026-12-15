"""Contrato único de métricas do projeto: `GET /metrics/summary`.

Um só lugar que responde "como está o projeto" com os mesmos números que a
UI, o PDF, o roadmap e a rotina automática usam:

- `overall`: totais de primeiro nível (total, em teste, testado, dev
  concluído + percentuais);
- `modules` / `sprints` / `milestones` / `next`: o mesmo conteúdo do roadmap
  (que delega para cá nos filtros);
- `flags`: o que foi aplicado (`excluded`, `excludeDeprioritized`,
  `developmentColumn`) para a UI mostrar "X fora do cálculo";
- `columnKinds`: `{coluna_id: stage_kind}` (ver
  `dimensions.stage_kind_for_column`) para o frontend não duplicar a
  inferência por nome.

Filtros aceitos (iguais aos dos endpoints legados `/dimensions`, `/stages`
e do export de PDF, mantidos por compatibilidade):

- `exclude`: ids de coluna fora do cálculo;
- `excludeDeprioritized`: tira os despriorizados que ainda estão no backlog
  (padrão da UI; a rotina automática de PDF usa `True`).

Glossário (vale para UI, PDF, roadmap e agentes):

- **em teste** (`done`): coluna de conclusão formal (`is_done`) + estágios
  de teste/aceite (In Test, Verified, Accepted);
- **testado** (`tested`): Verified em diante (já passou pelo In Test);
- **dev concluído** (`developed`): Dev Box ou depois;
- **conclusão formal** (`done_at`, sprint `progress`/`doneCount`, lead time):
  só a coluna de conclusão — é o marco de fluxo, não de entrega.
"""
from __future__ import annotations

from datetime import datetime


def project_task_pool(session, project_id: int, done_ids: set[int]):
    """Tarefas do projeto: ativas + arquivadas em Done (paridade board/PDF).

    Arquivadas concluídas (Done há 3+ dias) continuam concluídas: sem elas o
    % desanda em projetos com histórico longo (o Done some da métrica).
    Arquivadas fora de Done não contam.
    """
    from relay.db.models import Task

    tasks = (
        session.query(Task)
        .filter(
            Task.project_id == project_id,
            Task.deleted_at == None,  # noqa: E711
            Task.archived_at == None,  # noqa: E711
        )
        .all()
    )
    if done_ids:
        tasks = list(tasks) + (
            session.query(Task)
            .filter(
                Task.project_id == project_id,
                Task.deleted_at == None,  # noqa: E711
                Task.archived_at != None,  # noqa: E711
                Task.column_id.in_(done_ids),
            )
            .all()
        )
    return tasks


def apply_metric_filters(tasks, columns, exclude_ids=None, exclude_deprioritized=False):
    """Aplica `exclude` (colunas fora) + `excludeDeprioritized` (UI/rotina).

    Mesma função usada pelo summary, dimensions, stages, roadmap e PDF:
    é o que garante a paridade entre eles.
    """
    from relay.dimensions import excluir_despriorizados

    excluidos = set(exclude_ids or ())
    if excluidos:
        tasks = [t for t in tasks if t.column_id not in excluidos]
    if exclude_deprioritized:
        tasks = excluir_despriorizados(tasks, columns)
    return tasks


def _overall(tasks, columns, done_ids: set[int]) -> dict:
    """Totais de primeiro nível sobre as tarefas já filtradas (sem locais)."""
    from relay.dimensions import (
        delivered_ids as _entregues,
        dev_done_column as _col_dev,
        tested_ids as _testadas,
    )

    uteis = [t for t in tasks if not getattr(t, "is_local", False)]
    total = len(uteis)
    coluna_dev = _col_dev(columns)
    if coluna_dev is not None:
        dev_ids = {c.id for c in columns if c.order >= coluna_dev.order}
    else:
        dev_ids = set(done_ids)
    entregues = _entregues(columns, done_ids)
    testadas = _testadas(columns, done_ids)
    done = sum(1 for t in uteis if t.column_id in entregues)
    tested = sum(1 for t in uteis if t.column_id in testadas)
    developed = sum(1 for t in uteis if t.column_id in dev_ids)
    return {
        "total": total,
        "done": done,
        "pct": round(done / total * 100) if total else 0,
        "tested": tested,
        "testedPct": round(tested / total * 100) if total else 0,
        "developed": developed,
        "developedPct": round(developed / total * 100) if total else 0,
        "open": total - done,
        "local": sum(1 for t in tasks if getattr(t, "is_local", False)),
        "developmentColumn": coluna_dev.name if coluna_dev is not None else None,
    }


def build_metrics_summary(session, project, exclude_ids=None,
                           exclude_deprioritized: bool = False) -> dict:
    """Monta o contrato único: overall + modules/sprints/milestones/next + flags."""
    from relay.db.models import BoardColumn
    from relay.dimensions import (
        aggregate_dimensions,
        column_kinds,
        dev_done_column,
    )
    from relay.roadmap import build_roadmap

    colunas = (
        session.query(BoardColumn)
        .filter(BoardColumn.project_id == project.id)
        .order_by(BoardColumn.order)
        .all()
    )
    done_ids = {c.id for c in colunas if c.is_done}
    tasks = project_task_pool(session, project.id, done_ids)
    tasks = apply_metric_filters(tasks, colunas, exclude_ids, exclude_deprioritized)
    uteis = [t for t in tasks if not getattr(t, "is_local", False)]

    dimensoes = aggregate_dimensions(uteis, done_ids, colunas)
    overall = _overall(tasks, colunas, done_ids)
    # roadmap com os MESMOS filtros: módulos, sprints, marcos e próximos
    # idênticos aos do summary (paridade UI vs roadmap vs PDF).
    roteiro = build_roadmap(
        session, project,
        exclude_ids=set(exclude_ids or ()),
        exclude_deprioritized=bool(exclude_deprioritized),
    )
    coluna_dev = dev_done_column(colunas)
    return {
        "projectId": project.id,
        "overall": {
            **overall,
            "modules": len(dimensoes.get("modules", [])),
            "modulesDone": sum(1 for m in dimensoes.get("modules", [])
                               if m.get("total") and m.get("done") >= m.get("total")),
        },
        "modules": dimensoes.get("modules", []),
        "sprints": roteiro.get("sprints", []),
        "milestones": roteiro.get("milestones", []),
        "next": roteiro.get("next", []),
        "flags": {
            "excluded": sorted(set(exclude_ids or ())),
            "excludeDeprioritized": bool(exclude_deprioritized),
            "developmentColumn": coluna_dev.name if coluna_dev is not None else None,
        },
        "columnKinds": {str(k): v for k, v in column_kinds(colunas).items()},
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
    }
