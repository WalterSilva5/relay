"""Bullet list de registro de trabalho (skill em forma de API).

Gera a lista no padrão `registro-trabalho-bullet-list`: uma linha por item,
particípio, sem jargão de código, agrupada por tema quando longa. Serve dois
usos: o rodapé `## Bullet list do dia` do doc de daily e o botão de bullet
list geral do Dashboard (com entradas manuais de contexto).

Sem provedor de IA, cai no resumo por regras (heuristic).
"""
from __future__ import annotations

from datetime import date as _date
from datetime import datetime as _dt
from datetime import timedelta


_SYSTEM = """Você escreve registros de trabalho em bullet list, em português.
Regras fixas, sem exceção:
- Uma linha por item, verbo no PARTICÍPIO ("Corrigido", "Validada", "Criado"),
  nunca primeira pessoa.
- Sem jargão de código: sem nome de variável/função/arquivo, sem trecho de
  log, sem número de teste. É registro do QUE foi feito, não do COMO.
  Códigos de cards (ex.: MIG-123) são permitidos e desejados.
- Listas longas (10+ itens): agrupar por tema com subtítulo em negrito
  (ex.: **Testes e integração**, **Banco de dados**), uma linha por item.
- Listas curtas: só bullets "-", sem subtítulo.
- Responda SÓ com os bullets (e subtítulos): nada de introdução ou fecho."""

_USER = """Dia {dia} · projeto {key}.
Feitos e contexto:
{corpo}

Escreva a bullet list do dia:"""


def _facts(session, project_id: int | None, dia: str, manual: dict) -> dict:
    """Fatos do dia: board, apontamentos, dailies e contexto manual."""
    from relay.db.models import ActivityLog, BoardColumn, Project, ProjectDailyEntry, Task, TimeLog

    alvo = _dt.strptime(dia, "%Y-%m-%d").date()
    inicio = _dt(alvo.year, alvo.month, alvo.day)
    fim = inicio + timedelta(days=1)

    q = session.query(Task).filter(Task.deleted_at.is_(None), Task.is_local.is_(False))
    if project_id is not None:
        q = q.filter(Task.project_id == project_id)
    tasks = {t.id: t for t in q.all()}
    cols = {c.id: c for c in session.query(BoardColumn).all()}

    def _proj(t):
        return project_id is None or t.project_id == project_id

    concluidos = [t for t in tasks.values()
                  if t.done_at and inicio <= t.done_at < fim and _proj(t)]
    criados = [t for t in tasks.values()
               if t.created_at and inicio <= t.created_at < fim and _proj(t)]
    movidos_ids = {a.entity_id for a in session.query(ActivityLog).filter(
        ActivityLog.entity_type == "task", ActivityLog.action == "moved",
        ActivityLog.created_at >= inicio, ActivityLog.created_at < fim).all()}
    movidos = [tasks[i] for i in movidos_ids
               if i in tasks and tasks[i] not in concluidos and _proj(tasks[i])]

    logs = session.query(TimeLog).filter(
        TimeLog.created_at >= inicio, TimeLog.created_at < fim).all()
    projeto_de = {}
    for t in tasks.values():
        projeto_de[t.id] = t.project_id
    if project_id is not None:
        logs = [l for l in logs if (l.task_id and projeto_de.get(l.task_id) == project_id)
                or (not l.task_id)]
    apontamentos = [(l.task_code or "", l.note or "", l.seconds or 0) for l in logs]

    entries = []
    if project_id is not None:
        entries = session.query(ProjectDailyEntry).filter(
            ProjectDailyEntry.project_id == project_id,
            ProjectDailyEntry.date == dia,
            ProjectDailyEntry.kind.in_(["WORK", "BLOCKER", "DECISION", "NOTE"]),
        ).order_by(ProjectDailyEntry.sort_order, ProjectDailyEntry.id).all()

    nota = ""
    if project_id is not None:
        from relay.db.models import ProjectFollowupNote
        reg = session.query(ProjectFollowupNote).filter(
            ProjectFollowupNote.project_id == project_id,
            ProjectFollowupNote.date == dia).first()
        if reg and (reg.body or "").strip():
            nota = reg.body.strip()

    key = "workspace"
    if project_id is not None:
        p = session.query(Project).filter(Project.id == project_id).first()
        if p is not None:
            key = p.key

    def _titulo(t):
        col = cols.get(t.column_id)
        return {"code": t.code, "title": (t.title or "")[:90],
                "column": col.name if col else ""}

    return {
        "key": key,
        "concluidos": [_titulo(t) for t in concluidos],
        "movidos": [_titulo(t) for t in movidos],
        "criados": [_titulo(t) for t in criados],
        "apontamentos": apontamentos,
        "entries": [{"kind": e.kind, "title": e.title or "", "body": (e.body or "")[:300]}
                    for e in entries],
        "nota_followup": nota,
        "manual": {k: (v or "").strip() for k, v in (manual or {}).items()
                   if isinstance(v, str) and v.strip()},
    }


def _facts_text(f: dict) -> str:
    linhas = []
    if f["concluidos"]:
        linhas.append("Concluídos: " + "; ".join(
            f"{c['code']} {c['title']}" for c in f["concluidos"]) + ".")
    if f["movidos"]:
        linhas.append("Movimentados: " + "; ".join(
            f"{c['code']} {c['title']} (agora em {c['column']})" for c in f["movidos"]) + ".")
    if f["criados"]:
        linhas.append("Criados: " + "; ".join(
            f"{c['code']} {c['title']}" for c in f["criados"]) + ".")
    for code, note, secs in f["apontamentos"][:20]:
        horas = round(secs / 3600, 1)
        linhas.append(f"Apontado: {code or 'sem card'} {horas}h — {note[:120]}.".strip())
    for e in f["entries"][:12]:
        linhas.append(f"Daily [{e['kind']}]: {(e['title'] + ' — ' if e['title'] else '')}{e['body'][:200]}")
    if f["nota_followup"]:
        linhas.append(f"Anotação do dia: {f['nota_followup']}")
    man = f["manual"]
    if man.get("foco"):
        linhas.append(f"Foco do dia (responsável): {man['foco']}")
    if man.get("time"):
        linhas.append(f"Desempenho do time (responsável): {man['time']}")
    if man.get("travas"):
        linhas.append(f"Travas/dependências (responsável): {man['travas']}")
    if man.get("proximos"):
        linhas.append(f"Próximos passos (responsável): {man['proximos']}")
    return "\n".join(linhas)


def _heuristic(f: dict) -> dict:
    """Versão por regras: agrupa em Concluídos / Em andamento / Registros."""
    grupos: dict[str, list[str]] = {}

    def _add(grupo: str, linha: str):
        grupos.setdefault(grupo, []).append(linha)

    for c in f["concluidos"]:
        _add("Concluídos", f"Concluído {c['code']}: {c['title']}".rstrip())
    for c in f["movidos"]:
        _add("Em andamento", f"Movido {c['code']} para {c['column']}: {c['title']}".rstrip())
    for c in f["criados"]:
        _add("Em andamento", f"Criado {c['code']}: {c['title']}".rstrip())
    for code, note, secs in f["apontamentos"]:
        horas = round(secs / 3600, 1)
        base = f"Apontado {horas}h"
        _add("Registros", f"{base} em {code}: {note[:120]}".rstrip() if code
             else (f"{base}: {note[:120]}".rstrip() or base))
    for e in f["entries"]:
        txt = (e["title"] + " — " if e["title"] else "") + e["body"][:200]
        _add("Registros", f"Daily [{e['kind']}]: {txt}".rstrip())
    man = f["manual"]
    if man.get("foco"):
        _add("Registros", f"Foco do dia: {man['foco']}")
    if man.get("travas"):
        _add("Registros", f"Trava: {man['travas']}")
    if man.get("proximos"):
        _add("Registros", f"Próximo: {man['proximos']}")
    return grupos


def _via_llm(corpo: str, key: str, dia: str, timeout: int = 120) -> dict:
    """Gera via LLM e quebra em {tema: [linhas]}. Levanta se indisponível."""
    from relay.ai.llm import _model_id, get_chat_model, invoke_text

    get_chat_model()  # levanta ProviderNotConfigured sem provedor ativo
    texto = invoke_text(
        [("system", _SYSTEM),
         ("user", _USER.format(dia=dia, key=key, corpo=corpo or "(sem movimento registrado)"))],
        temperature=0.3,
        timeout=timeout,
    )
    try:
        modelo = _model_id(get_chat_model())
    except Exception:  # noqa: BLE001
        modelo = ""
    grupos: dict[str, list[str]] = {}
    atual = "Geral"
    for raw in str(texto or "").split("\n"):
        linha = " ".join(raw.split())
        if not linha:
            continue
        if linha.startswith("**") and linha.endswith("**") and len(linha) > 6:
            atual = linha.strip("*").strip() or "Geral"
            continue
        if linha.startswith(("-", "*", "•")):
            linha = linha[1:].strip()
        if linha:
            grupos.setdefault(atual, []).append(linha)
    return grupos, modelo


def generate_bullet_list(session, project_id: int | None, dia: str, manual: dict | None = None,
                         *, use_ai: bool = True, timeout: int = 120) -> dict:
    """Gera a bullet list do dia (workspace inteiro se project_id for None)."""
    try:
        alvo = _date.fromisoformat((dia or "").strip())
    except ValueError:
        raise ValueError(f"data inválida (use AAAA-MM-DD): {dia}")
    dia = alvo.isoformat()

    f = _facts(session, project_id, dia, manual or {})
    tem_conteudo = bool(f["concluidos"] or f["movidos"] or f["criados"]
                        or f["apontamentos"] or f["entries"] or f["manual"])
    grupos: dict[str, list[str]] = {}
    engine = "empty"
    modelo = ""
    if tem_conteudo:
        if use_ai:
            try:
                grupos, modelo = _via_llm(_facts_text(f), f["key"], dia, timeout=timeout)
            except Exception:  # noqa: BLE001
                grupos = {}
        if grupos:
            engine = "llm"
        else:
            grupos = _heuristic(f)
            engine = "heuristic"
    return {
        "date": dia,
        "projectId": project_id,
        "projectKey": f["key"],
        "groups": grupos,
        "engine": engine,
        "model": modelo,
        "hasContent": tem_conteudo,
    }
