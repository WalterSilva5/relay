"""API do plano "Para Hoje": briefing de abertura, itens e horários.

Os itens do plano são a própria tabela `todos` (fonte única dos itens
agendados do app): `/api/today/*` só aplica a visão "de hoje" em cima dela.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from relay import today as today_mod
from relay.db.models import Todo, get_session

router = APIRouter()


def db():
    sessao = get_session()
    try:
        yield sessao
    finally:
        sessao.close()


class BriefingSeenBody(BaseModel):
    projectId: int


class PlanBody(BaseModel):
    projectId: int
    date: Optional[str] = None
    items: list[dict] = []


class ItemBody(BaseModel):
    text: Optional[str] = None
    details: Optional[str] = None
    time: Optional[str] = None
    date: Optional[str] = None
    projectId: Optional[int] = None
    source: Optional[str] = None
    taskCode: Optional[str] = None
    done: Optional[bool] = None
    priorityNum: Optional[int] = None


class SnoozeBody(BaseModel):
    minutes: int = 10


class RemindersConfigBody(BaseModel):
    enabled: Optional[bool] = True
    items: list[dict] = []


def _validar_dia(valor: str | None) -> str:
    bruto = (valor or "").strip() or today_mod.hoje_iso()
    try:
        date.fromisoformat(bruto)
    except ValueError:
        raise HTTPException(400, "Data inválida (use AAAA-MM-DD)")
    return bruto


def _todo_do_item(item_ref: str, s: Session) -> Todo:
    from relay.db.models import resolver_todo

    it = resolver_todo(s, item_ref)
    if not it:
        raise HTTPException(404, "Item não encontrado")
    return it


@router.get("/api/today/briefing")
def today_briefing(projectId: int, force: bool = False, refresh: bool = True,
                   s: Session = Depends(db)):
    """Resumo de abertura do dia: sugestões + perguntas. `shouldAsk` diz se é a 1ª vez hoje.

    Com `refresh=true` (padrão), antes de montar as sugestões busca novidades
    no board remoto (Azure) e nos PRs ativos do projeto.
    """
    try:
        return today_mod.briefing(s, projectId, force=force, refresh=refresh)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.post("/api/today/briefing/seen")
def today_briefing_seen(body: BriefingSeenBody, s: Session = Depends(db)):
    today_mod.mark_briefing_seen(s, body.projectId)
    return {"ok": True}


@router.post("/api/today/plan")
def today_plan(body: PlanBody, s: Session = Depends(db)):
    """Cria os itens escolhidos/escritos no briefing (como TODOs) e marca o dia como visto."""
    dia = _validar_dia(body.date)
    criados = today_mod.criar_itens(
        s, body.items, dia=dia, project_id=body.projectId,
    )
    today_mod.mark_briefing_seen(s, body.projectId, dia=dia)
    return {"ok": True, "created": len(criados), **today_mod.listar(s, dia)}


@router.get("/api/today/goal")
def today_goal(refresh: bool = False, s: Session = Depends(db)):
    """Meta/objetivo do dia salvo em `<workspace>/day_goal.json` (uma geração/dia)."""
    from relay.day_goal import get_goal

    return get_goal(s, force=refresh)


@router.get("/api/today/items")
def today_items(date: Optional[str] = None, s: Session = Depends(db)):
    return today_mod.listar(s, _validar_dia(date))


@router.post("/api/today/items")
def today_item_create(body: ItemBody, s: Session = Depends(db)):
    texto = (body.text or "").strip()
    if not texto:
        raise HTTPException(400, "text é obrigatório")
    itens = today_mod.criar_itens(s, [{
        "text": texto,
        "details": body.details or "",
        "time": body.time or "",
        "source": body.source or "manual",
        "projectId": body.projectId,
        "taskCode": body.taskCode or "",
        "priorityNum": body.priorityNum,
    }], dia=_validar_dia(body.date), project_id=body.projectId)
    return today_mod.item_dict(itens[0])


@router.patch("/api/today/items/{item_ref}")
def today_item_update(item_ref: str, body: ItemBody, s: Session = Depends(db)):
    it = _todo_do_item(item_ref, s)
    if body.text is not None:
        texto = body.text.strip()
        if not texto:
            raise HTTPException(400, "text não pode ser vazio")
        it.text = texto[:500]
    if body.details is not None:
        it.details = body.details.strip()[:8000] or None
    mudou_horario = False
    if body.date is not None:
        dia = _validar_dia(body.date)
        hora = today_mod.normalizar_hora(body.time) if body.time is not None else (
            None if ";semhora=1" in (it.notes or "") or not it.due_at else it.due_at.strftime("%H:%M")
        )
        it.due_at = datetime.fromisoformat(f"{dia}T{hora or '23:59'}:00")
        _ajustar_semhora(it, bool(hora))
        mudou_horario = True
    elif body.time is not None:
        hora = today_mod.normalizar_hora(body.time)
        dia = (it.due_at.date().isoformat() if it.due_at else today_mod.hoje_iso())
        it.due_at = datetime.fromisoformat(f"{dia}T{hora or '23:59'}:00")
        _ajustar_semhora(it, bool(hora))
        mudou_horario = True
    if body.projectId is not None:
        it.project_id = body.projectId
    if body.priorityNum is not None:
        if body.priorityNum < 1:
            raise HTTPException(400, "priorityNum deve ser um número inteiro >= 1")
        it.priority_num = int(body.priorityNum)
    if body.done is not None:
        it.done = bool(body.done)
        it.completed_at = datetime.utcnow() if it.done else None
    if mudou_horario:
        it.snoozed_until = None
        it.reminded_at = None
    s.commit()
    s.refresh(it)
    return today_mod.item_dict(it)


def _ajustar_semhora(it: Todo, tem_hora: bool) -> None:
    partes = [p.strip() for p in (it.notes or "").split(";") if p.strip() and p.strip() != "semhora=1"]
    if not tem_hora:
        partes.append("semhora=1")
    if not any(p.startswith("origem=") for p in partes):
        partes.insert(0, "origem=manual")
    it.notes = ";".join(partes)


@router.delete("/api/today/items/{item_ref}")
def today_item_delete(item_ref: str, s: Session = Depends(db)):
    it = _todo_do_item(item_ref, s)
    s.delete(it)
    s.commit()
    return {"ok": True}


@router.post("/api/today/items/{item_ref}/snooze")
def today_item_snooze(item_ref: str, body: SnoozeBody | None = None,
                      s: Session = Depends(db)):
    """Adia o lembrete: o TODO passa a vencer em agora + N minutos (padrão 10)."""
    it = _todo_do_item(item_ref, s)
    minutos = max(1, min(240, int((body or SnoozeBody()).minutes or 10)))
    novo = datetime.now() + timedelta(minutes=minutos)
    it.due_at = novo.replace(second=0, microsecond=0)
    it.done = False
    it.completed_at = None
    it.snoozed_until = None
    it.reminded_at = None
    _ajustar_semhora(it, True)
    it.updated_at = datetime.utcnow()
    s.commit()
    s.refresh(it)
    return today_mod.item_dict(it)


@router.get("/api/today/due")
def today_due(s: Session = Depends(db)):
    """TODOs cujo horário já chegou e não foram feitos."""
    return {"items": today_mod.due_items(s)}


# ---------------------------------------------------------------------------
# Lembretes por horário (focados nos TODOs)
# ---------------------------------------------------------------------------


@router.get("/api/settings/reminders")
def get_reminders_cfg():
    """Configuração dos lembretes por horário do workspace ativo."""
    from relay.reminders import get_config

    return get_config()


@router.put("/api/settings/reminders")
def put_reminders_cfg(body: RemindersConfigBody):
    """Substitui a lista de lembretes por horário (horários HH:MM)."""
    from relay.reminders import _time_valido, set_config

    itens = []
    for i, item in enumerate(body.items or []):
        if not isinstance(item, dict):
            raise HTTPException(400, "Cada lembrete deve ser um objeto")
        if not _time_valido(item.get("time")):
            raise HTTPException(400, f"Horário inválido no lembrete {i + 1} (use HH:MM)")
        itens.append(item)
    return set_config({"enabled": True if body.enabled is None else bool(body.enabled),
                       "items": itens})


@router.get("/api/reminders/due")
def reminders_due():
    """Lembretes ativos agora + resumo dos TODOs de hoje/atrasados."""
    from relay.reminders import due

    return due()


@router.post("/api/reminders/{reminder_id}/dismiss")
def reminders_dismiss(reminder_id: str):
    """Dispensa um lembrete pelo resto do dia."""
    from relay.reminders import dismiss

    return dismiss(reminder_id)
