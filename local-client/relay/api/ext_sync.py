"""API local (loopback) da sincronização na rede.

Expõe status/senha/peers e os comandos de puxar/enviar o snapshot do workspace
ativo. O servidor que outros computadores acessam fica em `relay/sync_server.py`
(porta 9779), separado da API local.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from relay import lan_sync

router = APIRouter()


class SyncPasswordBody(BaseModel):
    password: str


class SyncActionBody(BaseModel):
    peerId: Optional[str] = None
    ip: Optional[str] = None
    syncPort: Optional[int] = None
    password: str = ""


def _resolver_peer(body: SyncActionBody) -> dict:
    peers = lan_sync.peer_list()
    if body.peerId:
        for p in peers:
            if p.get("id") == body.peerId:
                return p
    if body.ip:
        for p in peers:
            if p.get("ip") == body.ip and (not body.syncPort or int(p.get("syncPort") or 0) == int(body.syncPort)):
                return p
        return {"id": body.peerId or body.ip, "ip": body.ip,
                "syncPort": int(body.syncPort or lan_sync.SYNC_PORT)}
    raise HTTPException(404, "Computador não encontrado na rede — aguarde a descoberta")


@router.get("/api/sync/status")
def sync_status():
    return lan_sync.local_status()


@router.get("/api/sync/peers")
def sync_peers():
    return {"peers": lan_sync.peer_list(), "local": lan_sync.local_status()}


@router.put("/api/sync/password")
def sync_set_password(body: SyncPasswordBody):
    try:
        return lan_sync.set_password(body.password)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.delete("/api/sync/password")
def sync_clear_password():
    return lan_sync.clear_password()


@router.post("/api/sync/pull")
def sync_pull(body: SyncActionBody):
    if not (body.password or "").strip():
        raise HTTPException(400, "Digite a senha definida no computador remoto")
    peer = _resolver_peer(body)
    try:
        return lan_sync.pull_from_peer(peer, body.password)
    except lan_sync.SyncError as e:
        raise HTTPException(400, str(e))


@router.post("/api/sync/push")
def sync_push(body: SyncActionBody):
    if not (body.password or "").strip():
        raise HTTPException(400, "Digite a senha definida no computador remoto")
    peer = _resolver_peer(body)
    try:
        return lan_sync.push_to_peer(peer, body.password)
    except lan_sync.SyncError as e:
        raise HTTPException(400, str(e))
