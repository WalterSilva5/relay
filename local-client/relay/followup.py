"""Acompanhamento geral do projeto (resumo por IA, um por dia).

Gerado na primeira leitura do dia (aba Métricas, export do PDF) e regravado
ao clicar em "Atualizar acompanhamento geral". Persiste em
`project_followups` (uma linha por projeto/dia), então reabrir o app no mesmo
dia não chama a IA de novo.

Sem provedor de IA configurado, cai no resumo por regras (heuristic);
sem movimento no board, devolve `engine = "empty"`.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from relay.timeutil import data_local, hoje_local


_SYSTEM = """Você acompanha um projeto de desenvolvimento pelo quadro kanban.
Escreva em português, terceira pessoa, tom direto de acompanhamento para a
liderança: um resumo curto em 4 blocos, texto puro (sem markdown, sem lista
com marcadores, no máximo 2 frases por bloco):
1. "Finalizados:" módulos 100% entregues.
2. "Testados:" módulos 100% testados mas ainda não finalizados (se houver).
3. "Em teste agora:" módulos com cards parados em In Test neste momento.
4. "Pendências:" o que trava (cards parados/vencidos com código e dono) e o
próximo passo sugerido.
Cite nomes de módulos e códigos de cards. Não invente dados: use só os fatos
informados. Se houver anotação do responsável, leve-a em conta com peso alto."""

_USER = """Fatos do projeto {key} em {hoje}:
{corpo}

Escreva o acompanhamento geral:"""


def _facts(session, project) -> dict:
    """Fatos compactos do board para o prompt (e para a heurística)."""
    from relay.db.models import BoardColumn, Task
    from relay.dimensions import backlog_ids, delivered_ids, dev_done_ids, tested_ids

    cols = (
        session.query(BoardColumn)
        .filter(BoardColumn.project_id == project.id)
        .order_by(BoardColumn.order)
        .all()
    )
    por_id = {c.id: c for c in cols}
    done_ids = {c.id for c in cols if c.is_done}
    entregues = delivered_ids(cols, done_ids)
    testadas = tested_ids(cols, done_ids)
    dev_ids = dev_done_ids(cols)
    backlog = backlog_ids(cols)

    tasks = (
        session.query(Task)
        .filter(
            Task.project_id == project.id,
            Task.deleted_at.is_(None),
            Task.archived_at.is_(None),
            Task.is_local.is_(False),
        )
        .all()
    )
    # arquivadas em Done contam (mesmo escopo do % Finalizado e do PDF)
    tasks = list(tasks) + (
        session.query(Task)
        .filter(
            Task.project_id == project.id,
            Task.deleted_at.is_(None),
            Task.archived_at.is_not(None),
            Task.column_id.in_(done_ids),
            Task.is_local.is_(False),
        )
        .all()
    )
    hoje = hoje_local()
    em_teste = [t for t in tasks if t.column_id in entregues]
    testados = [t for t in tasks if t.column_id in testadas]
    concluidos = [t for t in tasks if t.column_id in dev_ids]

    limite = datetime.utcnow() - timedelta(days=3)
    parados = sorted(
        (t for t in tasks
         if t.column_id not in entregues
         and (por_id.get(t.column_id) is not None and (por_id[t.column_id].order or 0) > 0)
         and t.updated_at and t.updated_at < limite),
        key=lambda t: t.updated_at or datetime.min,
    )
    vencidas = sorted(
        (t for t in tasks
         if t.due_date and t.due_date.date() < hoje
         and t.column_id not in dev_ids and t.column_id not in backlog),
        key=lambda t: t.due_date,
    )
    sem_dono = [t for t in tasks if not t.assignee and t.column_id not in entregues]
    semana = datetime.utcnow() - timedelta(days=7)
    concluidos_semana = [t for t in tasks
                         if t.done_at and t.done_at >= semana]

    # situação por módulo (só módulos com cards)
    from relay.dimensions import aggregate_dimensions, classify_label
    dims = aggregate_dimensions(tasks, done_ids, cols)
    modulos = [m for m in dims.get("modules", []) if m.get("total")]

    def _rotulo(t):
        for lb in (t.labels or []):
            info = classify_label(lb.name)
            if info["kind"] == "MODULE":
                return info["module"]
        return ""

    rotulo_mod = {m["name"]: m["label"] for m in modulos}
    finalizados = sorted(m["label"] for m in modulos if m["done"] == m["total"])
    testados_mod = sorted(m["label"] for m in modulos
                          if m.get("tested", 0) == m["total"] and m["done"] < m["total"])
    intest_ids = set(entregues) - set(testadas) - set(done_ids)
    em_test = [t for t in tasks if t.column_id in intest_ids]
    por_modulo_itt = {}
    sem_modulo_itt = []
    for t in em_test:
        rot = _rotulo(t)
        if rot:
            por_modulo_itt[rotulo_mod.get(rot, rot)] = por_modulo_itt.get(rotulo_mod.get(rot, rot), 0) + 1
        else:
            sem_modulo_itt.append(t.code)
    em_teste_agora = sorted(f"{m} ({n})" for m, n in por_modulo_itt.items())
    if sem_modulo_itt:
        exemplos = ", ".join(sem_modulo_itt[:3])
        mais = f" e mais {len(sem_modulo_itt) - 3}" if len(sem_modulo_itt) > 3 else ""
        em_teste_agora.append(f"sem módulo: {len(sem_modulo_itt)} cards ({exemplos}{mais})")
    nao_iniciados = sorted(m["label"] for m in modulos if m.get("developed", 0) == 0)

    nota = ""
    try:
        from relay.db.models import ProjectFollowupNote
        reg = session.query(ProjectFollowupNote).filter(
            ProjectFollowupNote.project_id == project.id,
            ProjectFollowupNote.date == hoje.isoformat(),
        ).first()
        if reg and (reg.body or "").strip():
            nota = reg.body.strip()
    except Exception:  # noqa: BLE001
        nota = ""

    return {
        "key": project.key,
        "name": project.name,
        "total": len(tasks),
        "em_teste": len(em_teste),
        "testados": len(testados),
        "dev_concluido": len(concluidos),
        "mod_finalizados": finalizados,
        "mod_testados": testados_mod,
        "mod_em_teste": em_teste_agora,
        "mod_nao_iniciados": nao_iniciados,
        "parados": [(t.code, t.title, t.assignee or "sem dono",
                     # updated_at é UTC: a idade "há N dias" usa o dia local
                     (hoje - (data_local(t.updated_at) or hoje)).days if t.updated_at else "?")
                    for t in parados[:6]],
        "n_parados": len(parados),
        "vencidas": [(t.code, t.title, t.due_date.date().isoformat())
                     for t in vencidas[:6]],
        "n_vencidas": len(vencidas),
        "sem_dono": len(sem_dono),
        "concluidos_semana": [(t.code, t.title) for t in concluidos_semana[:8]],
        "n_concluidos_semana": len(concluidos_semana),
        "nota": nota,
    }


def _facts_text(f: dict) -> str:
    """Fatos em texto corrido para o prompt."""
    linhas = [
        f"Cards: {f['total']} · em teste: {f['em_teste']} · "
        f"testados: {f['testados']} · dev concluído: {f['dev_concluido']}.",
        f"Finalizados: {', '.join(f['mod_finalizados']) or '(nenhum módulo 100%)'}.",
        f"Testados: {', '.join(f['mod_testados']) or '(nenhum 100% testado fora dos finalizados)'}.",
        f"Em teste agora: {', '.join(f['mod_em_teste']) or '(nada parado em In Test)'}.",
        f"Não iniciados: {', '.join(f['mod_nao_iniciados']) or '(todos começaram)'}.",
    ]
    if f["concluidos_semana"]:
        linhas.append("Concluídos nos últimos 7 dias: " + "; ".join(
            f"{c} {t[:60]}" for c, t in f["concluidos_semana"]) + ".")
    else:
        linhas.append("Nada concluído nos últimos 7 dias.")
    if f["parados"]:
        linhas.append("Parados há 3+ dias: " + "; ".join(
            f"{c} ({t[:50]}, {d}, há {n}d)" for c, t, d, n in f["parados"]) + ".")
    else:
        linhas.append("Nenhum card parado.")
    if f["vencidas"]:
        linhas.append("Vencidos (prazo passado, em andamento): " + "; ".join(
            f"{c} {t[:50]} (venceu {v})" for c, t, v in f["vencidas"]) + ".")
    else:
        linhas.append("Nenhum vencido em andamento.")
    linhas.append(f"Sem responsável (em aberto): {f['sem_dono']}.")
    if f.get("nota"):
        linhas.append(f"Anotação do responsável hoje: {f['nota']}")
    return "\n".join(linhas)


def _heuristic(f: dict) -> str:
    """Resumo por regras (sem IA): os mesmos 4 blocos, em fraseado fixo."""
    tot = f["total"]
    if not tot:
        return ""
    finalizados = ", ".join(f["mod_finalizados"][:8]) or "nenhum módulo 100%"
    testados = ", ".join(f["mod_testados"][:8])
    em_teste = ", ".join(f["mod_em_teste"][:8])
    blocos = [f"Finalizados: {finalizados}."]
    blocos.append(f"Testados: {testados}." if testados else "Testados: nenhum módulo 100% fora dos finalizados.")
    blocos.append(f"Em teste agora: {em_teste}." if em_teste else "Em teste agora: nada parado em In Test.")
    pend = []
    if f["n_parados"]:
        exemplos = ", ".join(f"{c} (há {n}d)" for c, _t, _d, n in f["parados"][:3])
        mais = f" e mais {f['n_parados'] - 3}" if f["n_parados"] > 3 else ""
        pend.append(f"{f['n_parados']} parado(s): {exemplos}{mais}")
    if f["n_vencidas"]:
        exemplos = ", ".join(f"{c} {t[:50]} (venceu {v})" for c, t, v in f["vencidas"][:3])
        pend.append(f"prazo passado: {exemplos}")
    if f["sem_dono"]:
        pend.append(f"{f['sem_dono']} em aberto sem responsável")
    if f["mod_nao_iniciados"]:
        pend.append("não iniciados: " + ", ".join(f["mod_nao_iniciados"][:6]))
    blocos.append("Pendências: " + ("; ".join(pend) + "." if pend else "nada travando no momento."))
    if f.get("nota"):
        blocos.append(f"Nota do dia: {f['nota']}")
    return "\n".join(blocos)


def _via_llm(corpo: str, key: str, hoje: str, timeout: int = 180) -> tuple[str, str]:
    """Resumo via LLM. Devolve (texto, modelo). Levanta se indisponível."""
    from relay.ai.llm import _model_id, invoke_text

    texto = invoke_text(
        [("system", _SYSTEM),
         ("user", _USER.format(key=key, hoje=hoje, corpo=corpo))],
        temperature=0.3,
        timeout=timeout,
    )
    from relay.ai.llm import get_chat_model

    texto = str(texto or "")
    linhas = [" ".join(l.split()) for l in texto.split("\n")]
    linhas = [l for l in linhas if l]
    modelo = ""
    try:
        modelo = _model_id(get_chat_model())
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(linhas), modelo


def get_followup(session, project_id: int, *, refresh: bool = False,
                 use_ai: bool = True, timeout: int = 180) -> dict:
    """Acompanhamento geral do dia: lê o salvo ou gera (e persiste).

    Gera na primeira leitura do dia; `refresh=True` regrava mesmo já existindo.
    """
    from relay.db.models import Project, ProjectFollowup

    project = session.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise ValueError(f"projeto {project_id} não encontrado")
    hoje = hoje_local().isoformat()

    if not refresh:
        salvo = session.query(ProjectFollowup).filter(
            ProjectFollowup.project_id == project_id,
            ProjectFollowup.date == hoje,
        ).first()
        if salvo is not None:
            return {
                "projectId": project_id,
                "date": salvo.date,
                "summary": salvo.summary or "",
                "engine": salvo.engine or "heuristic",
                "model": salvo.model or "",
                "generatedAt": salvo.updated_at.isoformat() if salvo.updated_at else None,
                "cached": True,
            }

    f = _facts(session, project)
    engine = "heuristic"
    modelo = ""
    texto = ""
    if f["total"]:
        if use_ai:
            try:
                texto, modelo = _via_llm(_facts_text(f), project.key, hoje, timeout=timeout)
            except Exception:  # noqa: BLE001
                texto = ""
        if texto:
            engine = "llm"
        else:
            texto = _heuristic(f)
    else:
        engine = "empty"

    salvo = session.query(ProjectFollowup).filter(
        ProjectFollowup.project_id == project_id,
        ProjectFollowup.date == hoje,
    ).first()
    agora = datetime.utcnow()
    if salvo is None:
        salvo = ProjectFollowup(project_id=project_id, date=hoje,
                                summary=texto, engine=engine, model=modelo,
                                created_at=agora, updated_at=agora)
        session.add(salvo)
    else:
        salvo.summary = texto
        salvo.engine = engine
        salvo.model = modelo
        salvo.updated_at = agora
    session.commit()
    return {
        "projectId": project_id,
        "date": hoje,
        "summary": texto,
        "engine": engine,
        "model": modelo,
        "generatedAt": salvo.updated_at.isoformat() if salvo.updated_at else None,
        "cached": False,
    }
