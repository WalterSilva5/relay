"""API do plano "Para Hoje": briefing de abertura, itens e horários."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from relay import today as today_mod
from relay.db.models import TodayItem, get_session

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
    time: Optional[str] = None
    date: Optional[str] = None
    projectId: Optional[int] = None
    source: Optional[str] = None
    taskCode: Optional[str] = None
    done: Optional[bool] = None


class SnoozeBody(BaseModel):
    minutes: int = 10


def _validar_dia(valor: str | None) -> str:
    bruto = (valor or "").strip() or today_mod.hoje_iso()
    try:
        date.fromisoformat(bruto)
    except ValueError:
        raise HTTPException(400, "Data inválida (use AAAA-MM-DD)")
    return bruto


@router.get("/api/today/briefing")
def today_briefing(projectId: int, force: bool = False, s: Session = Depends(db)):
    """Resumo de abertura do dia: sugestões + perguntas. `shouldAsk` diz se é a 1ª vez hoje."""
    try:
        return today_mod.briefing(s, projectId, force=force)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.post("/api/today/briefing/seen")
def today_briefing_seen(body: BriefingSeenBody, s: Session = Depends(db)):
    today_mod.mark_briefing_seen(s, body.projectId)
    return {"ok": True}


@router.post("/api/today/plan")
def today_plan(body: PlanBody, s: Session = Depends(db)):
    """Cria os itens escolhidos/escritos no briefing e marca o dia como visto."""
    dia = _validar_dia(body.date)
    criados = today_mod.criar_itens(
        s, body.items, dia=dia, project_id=body.projectId,
    )
    today_mod.mark_briefing_seen(s, body.projectId, dia=dia)
    return {"ok": True, "created": len(criados), **today_mod.listar(s, dia)}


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
        "time": body.time or "",
        "source": body.source or "manual",
        "projectId": body.projectId,
        "taskCode": body.taskCode or "",
    }], dia=_validar_dia(body.date), project_id=body.projectId)
    return today_mod.item_dict(itens[0])


@router.patch("/api/today/items/{item_id}")
def today_item_update(item_id: int, body: ItemBody, s: Session = Depends(db)):
    it = s.query(TodayItem).filter(TodayItem.id == item_id).first()
    if not it:
        raise HTTPException(404, "Item não encontrado")
    if body.text is not None:
        texto = body.text.strip()
        if not texto:
            raise HTTPException(400, "text não pode ser vazio")
        it.text = texto[:500]
    if body.time is not None:
        it.time = today_mod.normalizar_hora(body.time)
        it.reminded_at = None  # horário mudou: lembra de novo na hora nova
    if body.date is not None:
        it.date = _validar_dia(body.date)
        it.reminded_at = None
    if body.projectId is not None:
        it.project_id = body.projectId
    if body.done is not None:
        it.done = bool(body.done)
        it.done_at = datetime.now() if it.done else None
    it.updated_at = datetime.utcnow()
    s.commit()
    s.refresh(it)
    return today_mod.item_dict(it)


@router.delete("/api/today/items/{item_id}")
def today_item_delete(item_id: int, s: Session = Depends(db)):
    it = s.query(TodayItem).filter(TodayItem.id == item_id).first()
    if not it:
        raise HTTPException(404, "Item não encontrado")
    s.delete(it)
    s.commit()
    return {"ok": True}


@router.post("/api/today/items/{item_id}/snooze")
def today_item_snooze(item_id: int, body: SnoozeBody | None = None,
                      s: Session = Depends(db)):
    """Adia o lembrete: o horário passa a ser agora + N minutos (padrão 10)."""
    it = s.query(TodayItem).filter(TodayItem.id == item_id).first()
    if not it:
        raise HTTPException(404, "Item não encontrado")
    minutos = max(1, min(240, int((body or SnoozeBody()).minutes or 10)))
    novo = datetime.now() + timedelta(minutes=minutos)
    it.time = novo.strftime("%H:%M")
    it.date = novo.date().isoformat()
    it.done = False
    it.done_at = None
    it.reminded_at = None
    it.updated_at = datetime.utcnow()
    s.commit()
    s.refresh(it)
    return today_mod.item_dict(it)


@router.get("/api/today/due")
def today_due(s: Session = Depends(db)):
    """Itens de hoje cujo horário já chegou e não foram feitos."""
    return {"items": today_mod.due_items(s)}
