"""Toda chamada da web UI passa por `api` (axios com baseURL '/api').

Escrever `/api/...` na chamada duplica o prefixo (`/api/api/...`): a rota não
existe para POST e o catch-all do SPA (GET-only) responde 405 Method Not Allowed
— foi exatamente o bug do "Exportar PDF". Este teste trava a regressão.
"""
import re
from pathlib import Path

WEBUI = Path(__file__).resolve().parents[1] / "webui" / "src"

CHAMADA = re.compile(r"api\.(?:get|post|put|patch|delete)\(\s*[`'\"](/api/)")
# URLs absolutas montadas fora do axios também não podem duplicar o prefixo.
ABS = re.compile(r"[`'\"](/api/api/)")


def test_api_js_nao_duplica_prefixo():
    texto = (WEBUI / "api.js").read_text(encoding="utf-8")
    assert not CHAMADA.search(texto), "chamada axios com '/api' duplicado em api.js"
    assert not ABS.search(texto), "URL com '/api/api' em api.js"


def test_paginas_nao_duplicam_prefixo():
    problemas = []
    for arquivo in WEBUI.rglob("*.jsx"):
        texto = arquivo.read_text(encoding="utf-8")
        if CHAMADA.search(texto) or ABS.search(texto):
            problemas.append(str(arquivo.relative_to(WEBUI.parent)))
    assert not problemas, f"prefixo /api duplicado em: {', '.join(problemas)}"
