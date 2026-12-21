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

    # TODOs pendentes vencidos/para hoje (os do plano "para-hoje" não repetem:
    # já entram na lista do próprio plano)
    todos = session.query(Todo).filter(Todo.done == False).all()  # noqa: E711
    todos_hoje = [
        t for t in todos
        if t.due_at and t.due_at < fim_dia and "para-hoje" not in (t.tags or "")
    ]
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

    # itens que ficaram do dia anterior (plano, fechamento e daily de ontem)
    existentes = {" ".join((x.get("text") or "").lower().split()) for x in sugestoes}
    for s in sugestoes_do_dia_anterior(session, project_id):
        chave_txt = " ".join((s.get("text") or "").lower().split())
        if chave_txt and chave_txt in existentes:
            continue
        existentes.add(chave_txt)
        sugestoes.append(s)

    ordem = {"ontem": 0, "board": 1, "todo": 2}
    sugestoes.sort(key=lambda s: (0 if s["urgent"] else 1, ordem.get(s["source"], 9)))
    return sugestoes


def _bullets_da_secao(markdown: str, titulo: str) -> list[str]:
    """Extrai os bullets de uma seção `## <titulo>` do markdown."""
    dentro = False
    achados: list[str] = []
    for bruta in (markdown or "").splitlines():
        linha = bruta.strip()
        if linha.startswith("#"):
            dentro = titulo.lower() in linha.lower()
            continue
        if not dentro:
            continue
        item = linha.lstrip("-•*\t ").strip()
        if not item or item.startswith("_") or set(item) <= {"_"}:
            continue
        achados.append(item)
    return achados


def _texto_da_secao(markdown: str, titulo: str) -> str:
    """Texto livre de uma seção (ex.: Bloqueios) até o próximo título."""
    dentro = False
    partes: list[str] = []
    for bruta in (markdown or "").splitlines():
        linha = bruta.strip()
        if linha.startswith("#"):
            dentro = titulo.lower() in linha.lower()
            continue
        if dentro and linha and not (set(linha) <= {"_"}):
            partes.append(linha.lstrip("-•*\t ").strip())
    return " ".join(partes).strip()


def sugestoes_do_dia_anterior(session, project_id: int | None, dia: str | None = None) -> list[dict]:
    """Itens de TODO que nascem do que ficou de ontem.

    Fontes: itens abertos do plano de ontem, os "Para amanhã"/"Bloqueios" do
    fechamento de ontem (histórico do day_closing) e registros de pendência/
    bloqueio da daily de ontem no banco.
    """
    from datetime import date as _date, timedelta as _td

    from relay.db.models import Project, ProjectDailyEntry, Todo

    ontem = dia or (_date.today() - _td(days=1)).isoformat()
    sugestoes: list[dict] = []

    # 1) TODOs que venceram ontem e ficaram em aberto
    ini = datetime.fromisoformat(f"{ontem}T00:00:00")
    fim = ini + _td(days=1)
    q_itens = session.query(Todo).filter(
        Todo.done == False, Todo.due_at.isnot(None),  # noqa: E711
        Todo.due_at >= ini, Todo.due_at < fim,
    )
    if project_id is not None:
        q_itens = q_itens.filter((Todo.project_id == project_id) | (Todo.project_id == None))  # noqa: E711
    for it in q_itens.order_by(Todo.due_at).all():
        sugestoes.append({
            "key": f"prev:todo:{it.id}", "source": "ontem", "code": "",
            "text": it.text[:300], "reason": "ficou de ontem",
            "projectId": it.project_id or project_id, "projectKey": "",
            "time": "" if ";semhora=1" in (it.notes or "") else it.due_at.strftime("%H:%M"),
            "urgent": False, "checked": True,
        })

    # 2) fechamento de ontem: "Para amanhã" e "Bloqueios"
    try:
        from relay.day_closing import get_review

        review = get_review(ontem) or {}
    except Exception:  # noqa: BLE001
        review = {}
    fechamento = str(review.get("closing") or "")
    if fechamento:
        for i, texto in enumerate(_bullets_da_secao(fechamento, "Para amanhã")):
            sugestoes.append({
                "key": f"fech:amanha:{i}", "source": "ontem", "code": "",
                "text": texto[:300], "reason": "para amanhã (fechamento de ontem)",
                "projectId": project_id, "projectKey": "",
                "time": "", "urgent": False, "checked": True,
            })
        for i, texto in enumerate(_bullets_da_secao(fechamento, "Bloqueios")):
            sugestoes.append({
                "key": f"fech:bloqueio:{i}", "source": "ontem", "code": "",
                "text": texto[:300], "reason": "bloqueio de ontem",
                "projectId": project_id, "projectKey": "",
                "time": "", "urgent": True, "checked": True,
            })
        bloqueio = _texto_da_secao(fechamento, "Bloqueios")
        if bloqueio and not any(s["key"].startswith("fech:bloqueio:") for s in sugestoes):
            sugestoes.append({
                "key": "fech:bloqueio:0", "source": "ontem", "code": "",
                "text": bloqueio[:300], "reason": "bloqueio de ontem",
                "projectId": project_id, "projectKey": "",
                "time": "", "urgent": True, "checked": True,
            })

    # 3) daily de ontem: bloqueios e pendências registrados no banco
    q_daily = session.query(ProjectDailyEntry).filter(
        ProjectDailyEntry.date == ontem,
    )
    if project_id is not None:
        q_daily = q_daily.filter(ProjectDailyEntry.project_id == project_id)
    por_projeto = {p.id: p for p in session.query(Project).all()}
    for e in q_daily.order_by(ProjectDailyEntry.sort_order, ProjectDailyEntry.id).all():
        eh_bloqueio = (e.kind or "").upper() == "BLOCKER"
        eh_pendencia = (e.section or "").upper() == "PENDING"
        if not (eh_bloqueio or eh_pendencia):
            continue
        texto = (e.title or "").strip() or " ".join((e.body or "").split())[:200]
        if not texto:
            continue
        p = por_projeto.get(e.project_id)
        sugestoes.append({
            "key": f"ontem:entry:{e.id}", "source": "ontem", "code": "",
            "text": texto[:300],
            "reason": "bloqueio de ontem" if eh_bloqueio else "pendência de ontem",
            "projectId": e.project_id, "projectKey": p.key if p else "",
            "time": "", "urgent": eh_bloqueio, "checked": True,
        })

    return sugestoes


PERGUNTAS = [
    {"id": "outros", "question": "O que mais você precisa fazer hoje?",
     "hint": "Um item por linha; opcional começar com o horário: 14:00 Reunião"},
    {"id": "horarios", "question": "Tem algo em horário fixo (reunião, deploy, almoço)?",
     "hint": "Ex.: 09:30 Daily · 16:00 Revisão de PRs"},
]


def briefing(session, project_id: int | None, *, force: bool = False,
             project_override: int | None = None, refresh: bool = True) -> dict:
    """Resumo de abertura do dia para o board de um projeto.

    Antes de montar as sugestões, busca novidades no board remoto (Azure) e
    nos PRs ativos — quando o projeto tem `boardUrl` configurada. O resultado
    do refresh entra como sugestões ("movido de X para Y", "revisar PR #n").
    """
    from relay.db.models import Project, TodayBriefing

    pid = project_override if project_override is not None else project_id
    hoje = hoje_iso()
    nome = ""
    projeto = None
    if pid is not None:
        projeto = session.query(Project).filter(Project.id == pid).first()
        if projeto is None:
            raise ValueError("projeto não encontrado")
        nome = projeto.name
    ja = (
        session.query(TodayBriefing)
        .filter(TodayBriefing.date == hoje, TodayBriefing.project_id == (pid or 0))
        .first()
    )
    sugestoes = _sugestoes(session, pid)

    remoto = None
    if refresh and projeto is not None:
        try:
            from relay.azure_sync import refresh_project

            remoto = refresh_project(session, projeto)
        except Exception as e:  # noqa: BLE001
            remoto = {"ok": False, "configured": False, "error": str(e)[:300],
                      "suggestions": [], "sync": None, "prs": []}
        if remoto:
            por_codigo = {s.get("code"): s for s in sugestoes if s.get("code")}
            extras = []
            for s in remoto.get("suggestions") or []:
                code = s.get("code")
                if code and code in por_codigo:
                    # card já sugerido localmente: o movimento do remoto
                    # enriquece o motivo (ex.: "movido: Fazendo → Rework").
                    if str(s.get("key") or "").startswith("move:"):
                        alvo = por_codigo[code]
                        alvo["reason"] = s["reason"]
                        alvo["key"] = s["key"]
                        if s.get("urgent"):
                            alvo["urgent"] = True
                    continue
                extras.append(s)
                if code:
                    por_codigo[code] = s
            if extras or any(str(x.get("key") or "").startswith("move:") for x in sugestoes):
                sugestoes = sorted(sugestoes + extras, key=lambda x: 0 if x.get("urgent") else 1)

    info_remoto = None
    if remoto is not None:
        sync = remoto.get("sync") or {}
        info_remoto = {
            "ok": bool(remoto.get("ok")),
            "configured": bool(remoto.get("configured")),
            "error": remoto.get("error") or "",
            "org": remoto.get("org") or "",
            "remoteProject": remoto.get("remoteProject") or "",
            "created": sync.get("created", 0),
            "updated": sync.get("updated", 0),
            "ignored": sync.get("ignored", 0),
            "movements": [
                {k: c.get(k) for k in ("code", "title", "from", "to")}
                for c in (sync.get("changes") or []) if c.get("kind") == "moved"
            ],
            "prs": remoto.get("prs") or [],
        }

    return {
        "date": hoje,
        "projectId": pid,
        "projectName": nome,
        "shouldAsk": bool(force or ja is None),
        "suggestions": sugestoes,
        "questions": PERGUNTAS,
        "remote": info_remoto,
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


def _hora_do_todo(t) -> str:
    """HH:MM do TODO, ou '' quando foi criado sem horário (due_at=23:59)."""
    if not t.due_at or ";semhora=1" in (t.notes or ""):
        return ""
    return t.due_at.strftime("%H:%M")


def _origem_do_todo(t) -> str:
    for parte in (t.notes or "").split(";"):
        parte = parte.strip()
        if parte.startswith("origem="):
            return parte.split("=", 1)[1] or "manual"
    return "manual" if "para-hoje" in (t.tags or "") else "todo"


def _notas_do_todo(origem: str, sem_hora: bool) -> str:
    return f"origem={origem}" + (";semhora=1" if sem_hora else "")


def criar_itens(session, itens: list[dict], *, dia: str | None = None,
                project_id: int | None = None) -> list:
    """Cria itens do plano de hoje como TODOs (fonte única dos itens agendados).

    `itens`: [{text, time?, source?, taskCode?, projectId?}]. Com horário, o
    TODO vence em `dia` HH:MM; sem horário, vence no fim do dia (23:59) e é
    marcado com `semhora=1` para não exibir hora na lista.
    """
    from relay.db.models import Todo, gerar_codigo_todo, next_todo_priority_num

    dia = dia or hoje_iso()
    criados = []
    base = session.query(Todo).count()
    proximo_num = next_todo_priority_num(session)
    usados = {c for (c,) in session.query(Todo.code).filter(Todo.code.isnot(None)).all()}
    for i, item in enumerate(itens or []):
        if not isinstance(item, dict):
            continue
        texto = str(item.get("text") or "").strip()
        if not texto:
            continue
        hora = normalizar_hora(item.get("time"))
        fonte = str(item.get("source") or "manual")[:20]
        codigo = str(item.get("taskCode") or item.get("code") or "").strip()
        if codigo and not texto.startswith(codigo):
            texto = f"{codigo} {texto}"
        due = datetime.fromisoformat(f"{dia}T{hora or '23:59'}:00")
        numero = item.get("priorityNum")
        try:
            numero = int(numero) if numero is not None else None
        except (TypeError, ValueError):
            numero = None
        if numero is None or numero < 1:
            numero = proximo_num
        proximo_num = max(proximo_num, numero + 1)
        codigo_todo = gerar_codigo_todo(usados)
        usados.add(codigo_todo)
        t = Todo(
            text=texto[:500],
            details=str(item.get("details") or "").strip()[:8000] or None,
            code=codigo_todo,
            sort_order=base + i,
            due_at=due,
            priority="HIGH" if fonte == "ontem" and item.get("urgent") else "MEDIUM",
            priority_num=numero,
            notes=_notas_do_todo(fonte, sem_hora=not hora),
            project_id=item.get("projectId") or project_id,
            tags="para-hoje",
        )
        session.add(t)
        criados.append(t)
    session.commit()
    for t in criados:
        session.refresh(t)
    return criados


def item_dict(t) -> dict:
    from relay.db.models import todo_priority_num

    return {
        "id": t.id,
        "code": t.code or "",
        "date": t.due_at.date().isoformat() if t.due_at else "",
        "time": _hora_do_todo(t),
        "text": t.text,
        "details": t.details or "",
        "priorityNum": todo_priority_num(t),
        "done": bool(t.done),
        "doneAt": t.completed_at.isoformat() if t.completed_at else None,
        "source": _origem_do_todo(t),
        "projectId": t.project_id,
        "taskCode": "",
        "remindedAt": t.reminded_at.isoformat() if getattr(t, "reminded_at", None) else None,
        "createdAt": t.created_at.isoformat() if t.created_at else None,
    }


def _chave_item(it):
    from relay.db.models import todo_priority_num

    return (_hora_do_todo(it) or "99:99", todo_priority_num(it), it.sort_order or 0, it.id)


def listar(session, dia: str | None = None) -> dict:
    """Itens de hoje (TODOs que vencem hoje) + TODOs atrasados de dias anteriores."""
    from relay.db.models import Todo

    hoje = dia or hoje_iso()
    ini = datetime.fromisoformat(f"{hoje}T00:00:00")
    fim = ini + timedelta(days=1)
    do_dia = (
        session.query(Todo)
        .filter(Todo.due_at.isnot(None), Todo.due_at >= ini, Todo.due_at < fim)
        .all()
    )
    ativos = sorted([t for t in do_dia if not t.done], key=_chave_item)
    feitos = sorted([t for t in do_dia if t.done], key=_chave_item)
    anteriores = (
        session.query(Todo)
        .filter(Todo.done == False, Todo.due_at.isnot(None), Todo.due_at < ini)  # noqa: E711
        .order_by(Todo.due_at, Todo.id)
        .limit(100)
        .all()
    )
    return {
        "date": hoje,
        "items": [item_dict(t) for t in ativos + feitos],
        "pendingPrevious": [item_dict(t) for t in anteriores],
        "counts": {
            "total": len(ativos) + len(feitos),
            "open": len(ativos),
            "done": len(feitos),
        },
    }


def _devidos(session, now: datetime) -> list:
    from relay.db.models import Todo

    todos = (
        session.query(Todo)
        .filter(Todo.done == False, Todo.due_at.isnot(None), Todo.due_at <= now)  # noqa: E711
        .order_by(Todo.due_at, Todo.id)
        .all()
    )
    return [t for t in todos if not (t.snoozed_until and t.snoozed_until > now)]


def due_items(session, now: datetime | None = None) -> list[dict]:
    """TODOs cujo horário já chegou e ainda não foram feitos (para o aviso no app)."""
    now = now or datetime.now()
    return [item_dict(t) for t in _devidos(session, now)]


def lembrar_pendentes(session, now: datetime | None = None, notify=None) -> list[dict]:
    """Envia a notificação do sistema para TODOs cujo horário chegou.

    Cada TODO notifica uma vez (`reminded_at`). `notify(texto)` é injetável nos
    testes; o padrão usa `notify-send` (Linux).
    """
    now = now or datetime.now()
    enviados = []
    for t in _devidos(session, now):
        if getattr(t, "reminded_at", None):
            continue
        hora = _hora_do_todo(t)
        texto = f"{hora} · {t.text}" if hora else t.text
        if notify is not None:
            notify(texto)
        else:
            _notificar_sistema(texto)
        t.reminded_at = now
        enviados.append(item_dict(t))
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
