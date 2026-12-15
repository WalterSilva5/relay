"""API do módulo 1:1 — pessoas e encontros (fora de projeto/métricas)."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from relay.db.models import OneOnOne, Person, get_session
from relay.one_on_one import (
    analise_heuristica,
    arquivos_do_diretorio,
    checklist_padrao,
    contexto_documentos,
    doc_dir_valido,
    gerar_analise,
    gerar_plano,
    ler_documento,
    plano_heuristico,
    provedor_explicito,
    salvar_documento,
)

router = APIRouter()


def db():
    sessao = get_session()
    try:
        yield sessao
    finally:
        sessao.close()


class PersonBody(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    isLeader: Optional[bool] = None
    docDir: Optional[str] = None
    notes: Optional[str] = None


class MeetingBody(BaseModel):
    date: Optional[str] = None
    status: Optional[str] = None
    mode: Optional[str] = None
    notes: Optional[str] = None
    transcript: Optional[str] = None
    summary: Optional[str] = None
    agreements: Optional[str] = None
    checklist: Optional[list[dict]] = None
    sensitive: Optional[bool] = None  # conteúdo sensível: sem nuvem (heurística + aviso)


class AnalyzeBody(BaseModel):
    transcript: Optional[str] = None
    providerId: Optional[str] = None   # provedor explícito (ex.: local para sensível)
    allowSensitive: Optional[bool] = None  # confirma envio à nuvem mesmo se sensível


class PlanBody(BaseModel):
    providerId: Optional[str] = None
    allowSensitive: Optional[bool] = None


def _person_dict(p: Person) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "role": p.role or "",
        "isLeader": bool(p.is_leader),
        "docDir": p.doc_dir or "",
        "docDirValid": doc_dir_valido(p.doc_dir) is not None,
        "notes": p.notes or "",
        "archivedAt": p.archived_at.isoformat() if p.archived_at else None,
    }


def _checklist(raw: str | None) -> list[dict]:
    try:
        dados = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(dados, list):
        return []
    itens = []
    for item in dados:
        if not isinstance(item, dict):
            continue
        itens.append({
            "id": str(item.get("id") or ""),
            "phase": str(item.get("phase") or "antes"),
            "label": str(item.get("label") or ""),
            "done": bool(item.get("done")),
        })
    return itens


def _meeting_dict(m: OneOnOne) -> dict:
    return {
        "id": m.id,
        "personId": m.person_id,
        "date": m.date,
        "status": m.status or "PREP",
        "mode": m.mode or "LEAD",
        "checklist": _checklist(m.checklist_json),
        "notes": m.notes or "",
        "transcript": m.transcript or "",
        "plan": m.plan_md or "",
        "analysis": m.analysis_md or "",
        "summary": m.summary or "",
        "agreements": m.agreements or "",
        "planPath": m.plan_path or "",
        "analysisPath": m.analysis_path or "",
        "sensitive": bool(getattr(m, "sensitive", False)),
        "createdAt": m.created_at.isoformat() if m.created_at else None,
    }


def _data_valida(valor: str | None) -> str:
    bruto = (valor or "").strip() or date.today().isoformat()
    try:
        date.fromisoformat(bruto)
    except ValueError:
        raise HTTPException(400, "Data inválida (use AAAA-MM-DD)")
    return bruto


def _person(s: Session, person_id: int) -> Person:
    p = s.query(Person).filter(Person.id == person_id, Person.archived_at == None).first()  # noqa: E711
    if not p:
        raise HTTPException(404, "Pessoa não encontrada")
    return p


def _meeting(s: Session, meeting_id: int) -> OneOnOne:
    m = s.query(OneOnOne).filter(OneOnOne.id == meeting_id).first()
    if not m:
        raise HTTPException(404, "1:1 não encontrado")
    return m


@router.get("/api/people")
def list_people(s: Session = Depends(db)):
    itens = (
        s.query(Person)
        .filter(Person.archived_at == None)  # noqa: E711
        .order_by(Person.name)
        .all()
    )
    return [_person_dict(p) for p in itens]


@router.post("/api/people")
def create_person(body: PersonBody, s: Session = Depends(db)):
    nome = (body.name or "").strip()
    if not nome:
        raise HTTPException(400, "name é obrigatório")
    dir_bruto = (body.docDir or "").strip()
    if dir_bruto:
        alvo = Path(dir_bruto).expanduser()
        if not alvo.is_dir():
            raise HTTPException(400, "docDir precisa ser um diretório existente")
        dir_bruto = str(alvo)
    p = Person(
        name=nome[:120],
        role=(body.role or "")[:120],
        is_leader=bool(body.isLeader),
        doc_dir=dir_bruto[:500],
        notes=body.notes or "",
    )
    s.add(p)
    s.commit()
    s.refresh(p)
    return _person_dict(p)


@router.patch("/api/people/{person_id}")
def update_person(person_id: int, body: PersonBody, s: Session = Depends(db)):
    p = _person(s, person_id)
    if body.name is not None:
        nome = body.name.strip()
        if not nome:
            raise HTTPException(400, "name não pode ser vazio")
        p.name = nome[:120]
    if body.role is not None:
        p.role = body.role[:120]
    if body.isLeader is not None:
        p.is_leader = bool(body.isLeader)
    if body.docDir is not None:
        dir_bruto = (body.docDir or "").strip()
        if dir_bruto:
            alvo = Path(dir_bruto).expanduser()
            if not alvo.is_dir():
                raise HTTPException(400, "docDir precisa ser um diretório existente")
            dir_bruto = str(alvo)
        p.doc_dir = dir_bruto[:500]
    if body.notes is not None:
        p.notes = body.notes
    s.commit()
    s.refresh(p)
    return _person_dict(p)


@router.delete("/api/people/{person_id}")
def archive_person(person_id: int, s: Session = Depends(db)):
    from datetime import datetime as _dt

    p = _person(s, person_id)
    p.archived_at = _dt.utcnow()
    s.commit()
    return {"ok": True}


@router.get("/api/people/{person_id}/docs")
def list_docs(person_id: int, s: Session = Depends(db)):
    p = _person(s, person_id)
    return {
        "docDir": p.doc_dir or "",
        "valid": doc_dir_valido(p.doc_dir) is not None,
        "items": arquivos_do_diretorio(p.doc_dir),
    }


@router.get("/api/people/{person_id}/docs/{nome}")
def read_doc(person_id: int, nome: str, s: Session = Depends(db)):
    p = _person(s, person_id)
    if Path(nome).suffix.lower() == ".pdf":
        raise HTTPException(400, "Use o arquivo original para PDF")
    texto = ler_documento(p.doc_dir, nome)
    if texto is None:
        raise HTTPException(404, "Documento não encontrado")
    return {"name": Path(nome).name, "content": texto}


@router.get("/api/people/{person_id}/one-on-ones")
def list_meetings(person_id: int, s: Session = Depends(db)):
    _person(s, person_id)
    itens = (
        s.query(OneOnOne)
        .filter(OneOnOne.person_id == person_id)
        .order_by(OneOnOne.date.desc(), OneOnOne.id.desc())
        .all()
    )
    return [_meeting_dict(m) for m in itens]


@router.post("/api/people/{person_id}/one-on-ones")
def create_meeting(person_id: int, body: MeetingBody, s: Session = Depends(db)):
    p = _person(s, person_id)
    modo = (body.mode or ("LEAD" if p.is_leader else "PARTICIPANT")).upper()
    if modo not in ("LEAD", "PARTICIPANT"):
        raise HTTPException(400, "mode deve ser LEAD ou PARTICIPANT")
    m = OneOnOne(
        person_id=p.id,
        date=_data_valida(body.date),
        status="PREP",
        mode=modo,
        checklist_json=json.dumps(
            body.checklist if body.checklist else checklist_padrao(modo),
            ensure_ascii=False,
        ),
        notes=body.notes or "",
        sensitive=bool(body.sensitive) if body.sensitive is not None else False,
    )
    s.add(m)
    s.commit()
    s.refresh(m)
    return _meeting_dict(m)


@router.get("/api/one-on-ones/{meeting_id}")
def get_meeting(meeting_id: int, s: Session = Depends(db)):
    return _meeting_dict(_meeting(s, meeting_id))


@router.patch("/api/one-on-ones/{meeting_id}")
def update_meeting(meeting_id: int, body: MeetingBody, s: Session = Depends(db)):
    m = _meeting(s, meeting_id)
    if body.date is not None:
        m.date = _data_valida(body.date)
    if body.status is not None:
        st = body.status.upper()
        if st not in ("PREP", "DONE"):
            raise HTTPException(400, "status deve ser PREP ou DONE")
        m.status = st
    if body.mode is not None:
        modo = body.mode.upper()
        if modo not in ("LEAD", "PARTICIPANT"):
            raise HTTPException(400, "mode deve ser LEAD ou PARTICIPANT")
        m.mode = modo
    if body.notes is not None:
        m.notes = body.notes
    if body.transcript is not None:
        m.transcript = body.transcript
    if body.summary is not None:
        m.summary = body.summary
    if body.agreements is not None:
        m.agreements = body.agreements
    if body.checklist is not None:
        m.checklist_json = json.dumps(body.checklist, ensure_ascii=False)
    if body.sensitive is not None:
        m.sensitive = bool(body.sensitive)
    s.commit()
    s.refresh(m)
    return _meeting_dict(m)


@router.delete("/api/one-on-ones/{meeting_id}")
def delete_meeting(meeting_id: int, s: Session = Depends(db)):
    m = _meeting(s, meeting_id)
    s.delete(m)
    s.commit()
    return {"ok": True}


@router.post("/api/one-on-ones/{meeting_id}/plan")
def generate_plan(meeting_id: int, body: PlanBody | None = None,
                  s: Session = Depends(db)):
    """Gera o plano do 1:1. Vault é canônico: persiste o arquivo e atualiza o índice.

    Encontro sensível: usa heurística local + aviso, salvo provedor local
    explícito (`providerId`) ou confirmação (`allowSensitive`).
    """
    from relay.ai.providers import ProviderNotConfigured, is_local_provider

    m = _meeting(s, meeting_id)
    p = s.query(Person).filter(Person.id == m.person_id).first()
    docs = contexto_documentos(p.doc_dir)
    provedor = provedor_explicito((body.providerId if body else None) or "")
    sensivel = bool(getattr(m, "sensitive", False))
    permitir = bool(body.allowSensitive) if body else False
    if sensivel and not permitir and not is_local_provider(
            provedor or _provedor_ativo()):
        texto = plano_heuristico(p, m)
        caminho = salvar_documento(
            p.doc_dir, "plano", p.name, date.fromisoformat(m.date), texto
        )
        m.plan_md = texto
        m.plan_path = caminho or ""
        if not caminho:
            m.plan_md += "\n\n> Aviso: sem `doc_dir` válido o plano existe só no banco (índice); configure o diretório da pessoa para o vault ser canônico.\n"
        s.commit()
        s.refresh(m)
        return {"plan": texto, "path": m.plan_path or "", "engine": "heuristic",
                "sensitive": True, **_meeting_dict(m)}
    try:
        texto = gerar_plano(p, m, docs, provider=provedor)
    except ProviderNotConfigured as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Falha ao gerar o plano: {e}")
    caminho = salvar_documento(
        p.doc_dir, "plano", p.name, date.fromisoformat(m.date), texto
    )
    m.plan_md = texto
    m.plan_path = caminho or ""
    if not caminho:
        m.plan_md += "\n\n> Aviso: sem `doc_dir` válido o plano existe só no banco (índice); configure o diretório da pessoa para o vault ser canônico.\n"
    s.commit()
    s.refresh(m)
    return {"plan": texto, "path": m.plan_path or "", "engine": "llm",
            "sensitive": sensivel, **_meeting_dict(m)}


def _provedor_ativo() -> dict | None:
    try:
        from relay.config import get_active_ai_provider

        return get_active_ai_provider()
    except Exception:  # noqa: BLE001
        return None


@router.post("/api/one-on-ones/{meeting_id}/analyze")
def generate_analysis(meeting_id: int, body: AnalyzeBody | None = None,
                      s: Session = Depends(db)):
    from relay.ai.providers import ProviderNotConfigured, is_local_provider

    m = _meeting(s, meeting_id)
    p = s.query(Person).filter(Person.id == m.person_id).first()
    material = (body.transcript if body and body.transcript is not None else "") \
        or m.transcript or m.notes
    if not material.strip():
        raise HTTPException(400, "Informe a transcrição ou as notas para analisar")
    if body and body.transcript:
        m.transcript = body.transcript
    docs = contexto_documentos(p.doc_dir)
    provedor = provedor_explicito((body.providerId if body else None) or "")
    sensivel = bool(getattr(m, "sensitive", False))
    permitir = bool(body.allowSensitive) if body else False
    if sensivel and not permitir and not is_local_provider(
            provedor or _provedor_ativo()):
        texto = analise_heuristica(p, m, material)
        caminho = salvar_documento(
            p.doc_dir, "analise", p.name, date.fromisoformat(m.date), texto
        )
        m.analysis_md = texto
        m.analysis_path = caminho or ""
        if not caminho:
            m.analysis_md += "\n\n> Aviso: sem `doc_dir` válido a análise existe só no banco (índice); configure o diretório da pessoa para o vault ser canônico.\n"
        s.commit()
        s.refresh(m)
        return {"analysis": texto, "path": m.analysis_path or "",
                "engine": "heuristic", "sensitive": True, **_meeting_dict(m)}
    try:
        texto = gerar_analise(p, m, docs, material, provider=provedor)
    except ProviderNotConfigured as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Falha ao analisar: {e}")
    caminho = salvar_documento(
        p.doc_dir, "analise", p.name, date.fromisoformat(m.date), texto
    )
    m.analysis_md = texto
    m.analysis_path = caminho or ""
    if not caminho:
        m.analysis_md += "\n\n> Aviso: sem `doc_dir` válido a análise existe só no banco (índice); configure o diretório da pessoa para o vault ser canônico.\n"
    s.commit()
    s.refresh(m)
    return {"analysis": texto, "path": m.analysis_path or "",
            "engine": "llm", "sensitive": sensivel, **_meeting_dict(m)}
