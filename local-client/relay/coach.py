"""Coach proativo: gera dicas curtas e acionáveis ao longo do dia a partir do
estado atual do trabalho (board + TODOs), usando o provedor de IA ativo.

Usado tanto pelo desktop (dica periódica em card flutuante) quanto pela API
(`GET /api/coach/tip`). Mantém o prompt curto para ser barato e não intrusivo.
"""
from __future__ import annotations

import logging

from pydantic import BaseModel
from sqlalchemy import or_

logger = logging.getLogger("relay.coach")


class _TipOut(BaseModel):
    tip: str = ""
    category: str = ""   # foco | organização | risco | pausa | motivação


_SYSTEM = (
    "Você é um copiloto de produtividade para uma pessoa desenvolvedora. Com base no "
    "ESTADO ATUAL do trabalho, dê UMA única dica curta, específica e acionável para os "
    "próximos minutos — foco no que importa, próximo passo de um item do fluxo ativo/"
    "plano de hoje, risco/bloqueio, ou uma pausa saudável quando fizer sentido. "
    "Regras importantes:\n"
    "- O estado separa o fluxo ativo (Doing, Dev Review, Dev Box, In Test, Rework) do "
    "resto do board. Itens em backlog, refinamento, prontos/ready, ou já testados/"
    "verificados são trabalho futuro: NÃO são 'em andamento' nem 'parados'.\n"
    "- Nunca sugira limpeza genérica do board, 'reduzir WIP' do board inteiro, nem "
    "cite contagens grandes de itens como se fossem ativos/travados.\n"
    "- Fale no máximo de 1 item concreto, de preferência do plano de hoje (TODOs) ou "
    "do fluxo ativo; proponha um próximo passo concreto.\n"
    "- Se não houver trabalho ativo nem TODO atrasado, sugira algo leve (pausa, "
    "registrar o que fez, planejar o próximo foco) sem cobrar limpeza geral.\n"
    "- No máximo 2 frases, direto, em português do Brasil. Não invente tarefas que "
    "não existem, não repita dicas óbvias nem dicas recentes já dadas."
)
_PROMPT = (
    "ESTADO ATUAL:\n{context}\n\n{recent}"
    "Responda SOMENTE com JSON no formato:\n"
    '{{"tip": "sua dica curta e acionável", '
    '"category": "foco|organização|risco|pausa|motivação"}}'
)


STUCK_DAYS = 3          # tarefa do fluxo ativo sem alteração há N dias = "parada"
HIGH_WIP = 4            # nº de tarefas no fluxo ativo a partir do qual o WIP é "alto"

# Colunas que são fila/futuro (antes de começar). Não contam como andamento
# nem como paradas: o dia de trabalho ainda não chegou nelas.
_PRE_WORK_NAMES = frozenset({
    "todo", "backlog", "afazer", "abrir", "open", "idea", "ideia",
    "approved", "aprovado", "aprovada", "refinement", "refinamento",
    "readyfordev", "ready", "pronto", "pronta", "planned", "planejado", "planejada",
})


def _norm_col(name: str) -> str:
    return "".join(ch for ch in (name or "").lower() if ch.isalnum())


def _is_active_column(col) -> bool:
    """Coluna do fluxo ativo do dia (Doing/Dev Review/Dev Box/In Test/Rework).

    Exclui fila/futuro (To do, Approved, Refinement, Ready for Dev) e estágios
    já testados/entregues (Verified, Accepted, Done). Só o que está nessas
    colunas conta como "em andamento" ou pode ser cobrado como "parado".
    """
    if col is None or getattr(col, "is_done", False):
        return False
    from relay.dimensions import stage_kind_for_column

    if stage_kind_for_column(col) in ("done", "tested"):
        return False
    nome = _norm_col(getattr(col, "name", ""))
    if nome in _PRE_WORK_NAMES:
        return False
    return stage_kind_for_column(col) in ("flow", "development", "delivered")


def _active_column_ids(session) -> list[int]:
    from relay.db.models import BoardColumn

    colunas = session.query(BoardColumn).all()
    return [c.id for c in colunas if _is_active_column(c)]


def _active_tasks(session):
    """Tarefas no fluxo ativo (não inclui backlog/futuro nem testados)."""
    from sqlalchemy.orm import joinedload

    from relay.db.models import Task
    tarefas = (session.query(Task)
               .options(joinedload(Task.column))
               .filter(Task.deleted_at.is_(None), Task.archived_at.is_(None))
               .all())
    return [t for t in tarefas if t.column and _is_active_column(t.column)]


def _stuck_tasks(session, days: int = STUCK_DAYS, limit: int | None = None):
    """Tarefas do fluxo ativo sem alteração há N dias.

    Ignora backlog/futuro e estágios já testados/verificados: esses são itens
    fora da esteira do dia, não trabalho parado.
    """
    from datetime import datetime, timedelta

    from relay.db.models import Task

    ids = _active_column_ids(session)
    if not ids:
        return []
    cutoff = datetime.utcnow() - timedelta(days=days)
    q = (session.query(Task)
         .filter(Task.deleted_at.is_(None), Task.archived_at.is_(None),
                 Task.column_id.in_(ids),
                 Task.updated_at.isnot(None), Task.updated_at < cutoff))
    return q.limit(limit).all() if limit else q.all()


def _overdue_todos(session, limit: int | None = None):
    from datetime import datetime

    from relay.db.models import Todo
    now = datetime.now()
    q = session.query(Todo).filter(
        Todo.done.is_(False), Todo.due_at.isnot(None), Todo.due_at <= now,
        or_(Todo.snoozed_until.is_(None), Todo.snoozed_until <= now))
    return q.limit(limit).all() if limit else q.all()


def has_strong_signal(session) -> bool:
    """Há algo concreto que justifique uma dica imediata (evento)?

    Usa EXISTS/limit — não carrega listas inteiras (roda periodicamente).
    """
    if _overdue_todos(session, limit=1):
        return True
    return bool(_stuck_tasks(session, limit=1))


def build_context(session) -> str:
    """Resumo compacto do estado do trabalho para alimentar a dica.

    Só entra o que está na esteira de hoje: fluxo ativo (sem backlog/futuro e
    sem cards já testados/verificados), TODOs de hoje e TODOs vencidos. Itens
    fora da esteira são explicitamente marcados como futuro para a IA não
    cobrar limpeza genérica do board.
    """
    from datetime import datetime, time as _time, timedelta

    from relay.db.models import Todo, todo_priority_num

    now = datetime.now()
    active = _active_tasks(session)
    stuck_ids = {t.id for t in _stuck_tasks(session)}
    todos = session.query(Todo).filter(Todo.done.is_(False)).all()
    overdue = _overdue_todos(session)

    hoje_ini = datetime.combine(now.date(), _time.min)
    hoje_fim = hoje_ini + timedelta(days=1)
    hoje_abertos = [
        td for td in todos
        if td.due_at and hoje_ini <= td.due_at < hoje_fim
    ]

    def _hora(td):
        if not td.due_at or ";semhora=1" in (td.notes or ""):
            return "sem hora"
        return td.due_at.strftime("%H:%M")

    def _todo_linha(td):
        codigo = td.code or f"#{td.id}"
        texto = (td.text or "").strip()
        return f"  - {codigo} · prioridade #{todo_priority_num(td)} · {_hora(td)} · {texto}"

    lines = [f"Hora atual: {now.strftime('%H:%M')}."]
    lines.append(
        f"Fluxo ativo agora ({len(active)} card(s) em Doing/Dev Review/Dev Box/In Test/Rework):"
    )
    for t in active[:10]:
        col = t.column.name if t.column else "-"
        idade = ""
        if t.updated_at:
            dias = max(0, (now - t.updated_at).days)
            idade = f", {dias}d sem atualização" if dias else ""
        flag = " [sem atualização 3+d]" if t.id in stuck_ids else ""
        lines.append(f"  - [{t.type or 'TASK'}] {t.title} (coluna: {col}{idade}){flag}")
    if not active:
        lines.append("  (nada em execução agora)")
    if len(active) >= HIGH_WIP:
        lines.append(f"WIP do fluxo ativo: {len(active)} cards (alto).")
    parados_ativos = [t for t in active if t.id in stuck_ids]
    if parados_ativos:
        lines.append(
            f"No fluxo ativo, sem atualização há {STUCK_DAYS}+ dias ({len(parados_ativos)}):"
        )
        lines += [f"  - {t.title} (coluna: {t.column.name if t.column else '-'})"
                  for t in parados_ativos[:6]]
    else:
        lines.append(f"Nenhum card do fluxo ativo sem atualização há {STUCK_DAYS}+ dias.")

    lines.append(
        "Fora do fluxo ativo (To do/backlog, Approved, Refinement, Ready for Dev, "
        "Verified/Accepted/Done) é trabalho futuro ou já testado: NÃO conte como "
        "em andamento nem como parado e NÃO sugira limpeza geral do board."
    )
    lines.append(f"Plano de hoje — TODOs abertos de hoje ({len(hoje_abertos)}):")
    lines += [_todo_linha(td) for td in hoje_abertos[:10]] or ["  (nenhum item aberto para hoje)"]
    if overdue:
        lines.append(f"TODOs vencidos agora ({len(overdue)}):")
        lines += [_todo_linha(td) for td in overdue[:6]]
    if not active and not hoje_abertos and not overdue:
        lines.append("Nada ativo no fluxo do dia nem TODO pendente para hoje.")
    return "\n".join(lines)


def generate_tip(context: str, recent_tips: list[str] | None = None) -> dict:
    """Gera UMA dica proativa a partir do contexto. Levanta se a IA falhar."""
    from relay.ai.llm import invoke_json

    recent = ""
    if recent_tips:
        recent = ("Dicas recentes (NÃO repita):\n"
                  + "\n".join(f"- {r}" for r in recent_tips[-5:]) + "\n\n")
    parsed = invoke_json(
        [("system", _SYSTEM), ("user", _PROMPT.format(context=context, recent=recent))],
        schema=_TipOut, temperature=0.5)
    if not isinstance(parsed, dict):
        raise ValueError("Resposta da IA não é um objeto JSON")
    return {
        "tip": str(parsed.get("tip") or "").strip(),
        "category": str(parsed.get("category") or "").strip(),
    }
