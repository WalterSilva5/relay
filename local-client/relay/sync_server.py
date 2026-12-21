"""Sync server exposto na LAN (porta separada, só rotas /sync/*).

A API local continua em 127.0.0.1; este app roda em 0.0.0.0:9779 e exige
assinatura HMAC derivada da senha de sincronização definida neste computador
para qualquer operação com dados.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from relay import lan_sync

sync_app = FastAPI(title="Relay Sync", docs_url=None, redoc_url=None, openapi_url=None)


async def _autenticar(request: Request) -> None:
    corpo = await request.body()
    ok, status, detail = lan_sync.verify_request(
        request.method, request.url.path, request.headers, corpo,
    )
    if not ok:
        raise HTTPException(status_code=status, detail=detail)


@sync_app.get("/sync/info")
def sync_info():
    return lan_sync.sync_info()


@sync_app.get("/sync/snapshot", dependencies=[Depends(_autenticar)])
def sync_snapshot():
    return lan_sync.build_snapshot()


@sync_app.post("/sync/apply", dependencies=[Depends(_autenticar)])
async def sync_apply(request: Request):
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Pacote JSON inválido")
    try:
        return lan_sync.apply_snapshot(
            payload,
            peer_id=str(payload.get("instanceId") or ""),
            peer_name=str(payload.get("sourceName") or ""),
            direction="apply",
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
