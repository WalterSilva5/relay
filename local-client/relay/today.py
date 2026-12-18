"""Plano "Para Hoje": resumo de abertura do dia + itens agendados.

Na primeira abertura do board de um projeto no dia, o Relay sugere itens
(vencidos, para hoje, em andamento e TODOs) e pergunta o que mais entra no
dia. O plano resultante vive na aba "Para Hoje", com horário opcional e
lembrete na hora marcada (notificação do sistema + aviso no app).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

_RE_HORA_INICIO = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*[-–—:]?\s+(.+)$")
_RE_HORA_INICIO_H = re.compile(r"^\s*(\d{1,2})[hH](\d{2})?\s*[-–—:]?\s+(.+)$")
_RE_HORA_FIM = re.compile(r"^(.*?)\s+(?:às|as|@)\s*(\d{1,2})[:hH](\d{2})\s*$")
_RE_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def hoje_iso() -> str:
    return date.today().isoformat()


def normalizar_hora(valor: str | None) -> str:
    bruto = (valor or "").strip().replace("h", ":")
    if not bruto:
        return ""
    if len(bruto) == 4 and bruto[1] == ":":
        bruto = "0" + bruto
    if len(bruto) == 5 and bruto[2] != ":":
        bruto = bruto[:2] + ":" + bruto[2:]
    return bruto if _RE_HHMM.match(bruto) else ""


def parse_linhas(texto: str) -> list[dict]:
    """Converte texto livre em itens: um por linha, com horário opcional.

    Aceita `14:00 Reunião`, `14h Reunião` ou `Reunião às 14:00`.
    """
    itens: list[dict] = []
    for bruta in (texto or "").splitlines():
        linha = bruta.strip().lstrip("-•*\t ").strip()
        if not linha:
            continue
        hora, texto_item = "", linha
        m = _RE_HORA_INICIO.match(linha) or _RE_HORA_INICIO_H.match(linha)
        if m:
            minutos = m.group(2) if m.group(2) is not None else "00"
            hora = normalizar_hora(f"{int(m.group(1)):02d}:{minutos}")
            texto_item = m.group(3).strip()
        else:
            m = _RE_HORA_FIM.match(linha)
            if m:
                hora = normalizar_hora(f"{int(m.group(2)):02d}:{m.group(3)}")
                texto_item = m.group(1).strip()
        if texto_item:
            itens.append({"text": texto_item[:500], "time": hora})
    return itens


def _sugestoes(session, project_id: int | None) -> list[dict]:
    """Itens candidatos para hoje: vencidos, de hoje, em andamento e TODOs."""
    from relay.db.models import BoardColumn, Project, Task, Todo
    from relay.dimensions import backlog_ids, delivered_ids

    hoje = date.today()
    # janela local do dia em UTC (tasks guardam timestamps UTC)
    from relay.timeutil import limites_utc

    inicio_dia, fim_dia = limites_utc(hoje, hoje)

    projetos = session.query(Project).order_by(Project.id).all()
    if project_id is not None:
        projetos = [p for p in projetos if p.id == project_id]
    por_id = {p.id: p for p in projetos}
    colunas_por_projeto: dict[int, list] = {}
    for p in projetos:
        colunas_por_projeto[p.id] = (
            session.query(BoardColumn)
            .filter(BoardColumn.project_id == p.id)
            .order_by(BoardColumn.order)
            .all()
        )

    sugestoes: list[dict] = []
    vistos: set[str] = set()
    if por_id:
        tarefas = (
            session.query(Task)
            .filter(
                Task.project_id.in_(list(por_id.keys())),
                Task.deleted_at == None,  # noqa: E711
                Task.archived_at == None,  # noqa: E711
                Task.is_local == False,  # noqa: E711
            )
            .all()
        )
        vencidas, de_hoje, andamento = [], [], []
        for t in tarefas:
            cols = colunas_por_projeto.get(t.project_id) or []
            done_ids = {c.id for c in cols if c.is_done}
            entregues = delivered_ids(cols, done_ids)
            backlog = backlog_ids(cols)
            if t.column_id in entregues:
                continue
            # retrato do time para o texto/motivo
            col = next((c for c in cols if c.id == t.column_id), None)
            p = por_id.get(t.project_id)
            if t.due_date:
                dia = t.due_date.date()
                if dia < hoje and t.column_id not in backlog:
                    vencidas.append((dia, t, col, p))
                elif dia == hoje:
                    de_hoje.append((t, col, p))
            if t.column_id not in backlog:
                andamento.append((t, col, p))
        vencidas.sort(key=lambda x: x[0])
        for dia, t, col, p in vencidas[:5]:
            chave = f"task:{t.code}"
            if chave in vistos:
                continue
            vistos.add(chave)
            atraso = (hoje - dia).days
            sugestoes.append({
                "key": chave, "source": "board", "code": t.code, "text": t.title[:300],
                "reason": (f"vencida há {atraso}d" if atraso > 1 else "venceu ontem"),
                "projectId": t.project_id, "projectKey": p.key if p else "",
                "time": "", "urgent": True, "checked": True,
                "column": col.name if col else "",
            })
        for t, col, p in de_hoje[:5]:
            chave = f"task:{t.code}"
            if chave in vistos:
                continue
            vistos.add(chave)
            sugestoes.append({
                "key": chave, "source": "board", "code": t.code, "text": t.title[:300],
                "reason": "vence hoje", "projectId": t.project_id,
                "projectKey": p.key if p else "", "time": "", "urgent": True,
                "checked": True, "column": col.name if col else "",
            })
        andamento.sort(key=lambda x: x[0].updated_at or datetime.min, reverse=True)
        for t, col, p in andamento[:5]:
            chave = f"task:{t.code}"
            if chave in vistos:
                continue
            vistos.add(chave)
            sugestoes.append({
                "key": chave, "source": "board", "code": t.code, "text": t.title[:300],
                "reason": f"em {col.name}" if col else "em andamento",
                "projectId": t.project_id, "projectKey": p.key if p else "",
                "time": "", "urgent": False, "checked": False,
                "column": col.name if col else "",
            })

    # TODOs pendentes vencidos/para hoje
    todos = session.query(Todo).filter(Todo.done == False).all()  # noqa: E711
    todos_hoje = [t for t in todos if t.due_at and t.due_at < fim_dia]
    todos_hoje.sort(key=lambda t: t.due_at)
    for t in todos_hoje[:8]:
        chave = f"todo:{t.id}"
        if chave in vistos:
            continue
        vistos.add(chave)
        atrasado = t.due_at < inicio_dia
        sugestoes.append({
            "key": chave, "source": "todo", "code": "", "text": t.text[:300],
            "reason": "TODO atrasado" if atrasado else "TODO para hoje",
            "projectId": t.project_id, "projectKey": por_id[t.project_id].key if t.project_id in por_id else "",
            "time": t.due_at.strftime("%H:%M"), "urgent": True, "checked": True,
            "todoId": t.id,
        })

    ordem = {"board": 0, "todo": 1}
    sugestoes.sort(key=lambda s: (0 if s["urgent"] else 1, ordem.get(s["source"], 9)))
    return sugestoes


PERGUNTAS = [
    {"id": "outros", "question": "O que mais você precisa fazer hoje?",
     "hint": "Um item por linha; opcional começar com o horário: 14:00 Reunião"},
    {"id": "horarios", "question": "Tem algo em horário fixo (reunião, deploy, almoço)?",
     "hint": "Ex.: 09:30 Daily · 16:00 Revisão de PRs"},
]


def briefing(session, project_id: int | None, *, force: bool = False,
             project_override: int | None = None) -> dict:
    """Resumo de abertura do dia para o board de um projeto."""
    from relay.db.models import Project, TodayBriefing

    pid = project_override if project_override is not None else project_id
    hoje = hoje_iso()
    nome = ""
    if pid is not None:
        p = session.query(Project).filter(Project.id == pid).first()
        if p is None:
            raise ValueError("projeto não encontrado")
        nome = p.name
    ja = (
        session.query(TodayBriefing)
        .filter(TodayBriefing.date == hoje, TodayBriefing.project_id == (pid or 0))
        .first()
    )
    sugestoes = _sugestoes(session, pid)
    return {
        "date": hoje,
        "projectId": pid,
        "projectName": nome,
        "shouldAsk": bool(force or ja is None),
        "suggestions": sugestoes,
        "questions": PERGUNTAS,
    }


def mark_briefing_seen(session, project_id: int, dia: str | None = None) -> None:
    from relay.db.models import TodayBriefing

    dia = dia or hoje_iso()
    ja = (
        session.query(TodayBriefing)
        .filter(TodayBriefing.date == dia, TodayBriefing.project_id == project_id)
        .first()
    )
    if ja is None:
        session.add(TodayBriefing(date=dia, project_id=project_id, shown_at=datetime.utcnow()))
    session.commit()


def criar_itens(session, itens: list[dict], *, dia: str | None = None,
                project_id: int | None = None) -> list:
    """Cria itens do plano de hoje. `itens`: [{text, time?, source?, taskCode?, projectId?}]."""
    from relay.db.models import TodayItem

    dia = dia or hoje_iso()
    criados = []
    base = session.query(TodayItem).filter(TodayItem.date == dia).count()
    for i, item in enumerate(itens or []):
        if not isinstance(item, dict):
            continue
        texto = str(item.get("text") or "").strip()
        if not texto:
            continue
        hora = normalizar_hora(item.get("time"))
        it = TodayItem(
            date=dia,
            time=hora,
            text=texto[:500],
            source=str(item.get("source") or "manual")[:20],
            project_id=item.get("projectId") or project_id,
            task_code=str(item.get("taskCode") or item.get("code") or "")[:40],
            sort_order=base + i,
        )
        session.add(it)
        criados.append(it)
    session.commit()
    for it in criados:
        session.refresh(it)
    return criados


def item_dict(it) -> dict:
    return {
        "id": it.id,
        "date": it.date,
        "time": it.time or "",
        "text": it.text,
        "done": bool(it.done),
        "doneAt": it.done_at.isoformat() if it.done_at else None,
        "source": it.source or "manual",
        "projectId": it.project_id,
        "taskCode": it.task_code or "",
        "remindedAt": it.reminded_at.isoformat() if it.reminded_at else None,
        "createdAt": it.created_at.isoformat() if it.created_at else None,
    }


def listar(session, dia: str | None = None) -> dict:
    """Itens de hoje (ordenados por horário) + pendências de dias anteriores."""
    from relay.db.models import TodayItem

    hoje = dia or hoje_iso()
    itens = (
        session.query(TodayItem)
        .filter(TodayItem.date == hoje)
        .all()
    )
    def _chave(it):
        return (it.time or "99:99", it.sort_order or 0, it.id)

    ativos = sorted([i for i in itens if not i.done], key=_chave)
    feitos = sorted([i for i in itens if i.done], key=_chave)
    anteriores = (
        session.query(TodayItem)
        .filter(TodayItem.date < hoje, TodayItem.done == False)  # noqa: E711
        .order_by(TodayItem.date, TodayItem.id)
        .all()
    )
    return {
        "date": hoje,
        "items": [item_dict(i) for i in ativos + feitos],
        "pendingPrevious": [item_dict(i) for i in anteriores],
        "counts": {
            "total": len(ativos) + len(feitos),
            "open": len(ativos),
            "done": len(feitos),
        },
    }


def due_items(session, now: datetime | None = None) -> list[dict]:
    """Itens de hoje com horário já chegado e ainda não feitos (para o aviso no app)."""
    from relay.db.models import TodayItem

    now = now or datetime.now()
    hoje = now.date().isoformat()
    hhmm = now.strftime("%H:%M")
    itens = (
        session.query(TodayItem)
        .filter(TodayItem.date == hoje, TodayItem.done == False, TodayItem.time != "")  # noqa: E711
        .all()
    )
    return [item_dict(i) for i in sorted(itens, key=lambda x: x.time or "") if (i.time or "") <= hhmm]


def lembrar_pendentes(session, now: datetime | None = None, notify=None) -> list[dict]:
    """Envia a notificação do sistema para itens de hoje cujo horário chegou.

    Cada item notifica uma vez (`reminded_at`). `notify(texto)` é injetável nos
    testes; o padrão usa `notify-send` (Linux).
    """
    from relay.db.models import TodayItem

    now = now or datetime.now()
    hoje = now.date().isoformat()
    hhmm = now.strftime("%H:%M")
    itens = (
        session.query(TodayItem)
        .filter(
            TodayItem.date == hoje,
            TodayItem.done == False,  # noqa: E711
            TodayItem.time != "",
            TodayItem.reminded_at == None,  # noqa: E711
        )
        .all()
    )
    enviados = []
    for it in itens:
        if (it.time or "") > hhmm:
            continue
        texto = f"{it.time} · {it.text}"
        if notify is not None:
            notify(texto)
        else:
            _notificar_sistema(texto)
        it.reminded_at = now
        enviados.append(item_dict(it))
    if enviados:
        session.commit()
    return enviados


def _notificar_sistema(texto: str) -> bool:
    import shutil
    import subprocess

    comando = shutil.which("notify-send")
    if not comando:
        return False
    try:
        subprocess.run(
            [comando, "-a", "Relay", "-u", "normal", "-i", "dialog-information",
             "Relay — Para Hoje", texto[:180]],
            capture_output=True, timeout=10,
        )
        return True
    except Exception:  # noqa: BLE001
        return False
