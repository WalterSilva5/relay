"""Meta/objetivo do dia salvo em arquivo por workspace/dia.

O objetivo do dia é gerado uma vez por dia a partir dos TODOs prioritários e
gravado em `<workspace>/day_goal.json` com a data (`date`), o texto
(`objetivo`) e `generatedAt`. Enquanto o arquivo for do dia, o endpoint devolve
o valor salvo (sem regenerar/“carregar” de novo); se ainda não havia TODOs
abertos quando foi gerado, ele é refeito assim que surgirem itens.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

from relay import config
from relay.config import get_active_workspace_id

_PREFIXO_TAGS = re.compile(r"^(?:\[[^\]]+\]\s*)+")
_PREFIXO_CODIGO = re.compile(r"^[A-Z]{2,}-\d+\s+")
_INICIO_MINUSCULO = re.compile(r"^[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]")
_PREFIXO_MODULO = re.compile(
    r"^(?:venda|troca|financeiro|config|cashier|cliente|auth|voucher|estoque|"
    r"pedidos|checkout|caixa|pdv|portal|checkout|pedido)\s*:\s*",
    re.IGNORECASE,
)


def _arquivo(ws_id: str | None = None) -> Path:
    ws = ws_id or get_active_workspace_id()
    pasta = config.WORKSPACES_DIR / ws
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "day_goal.json"


def _ler(ws_id: str | None = None) -> dict:
    arq = _arquivo(ws_id)
    if arq.exists():
        try:
            dados = json.loads(arq.read_text())
            if isinstance(dados, dict):
                return dados
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _gravar(dados: dict, ws_id: str | None = None) -> None:
    try:
        _arquivo(ws_id).write_text(json.dumps(dados, ensure_ascii=False, indent=2))
    except OSError:
        pass


def _limpar_titulo(texto: str) -> str:
    s = str(texto or "").strip()
    s = _PREFIXO_TAGS.sub("", s)
    s = _PREFIXO_CODIGO.sub("", s)
    s = _PREFIXO_MODULO.sub("", s)
    if _INICIO_MINUSCULO.match(s):
        s = s[0].lower() + s[1:]
    return s


def texto_objetivo(itens: list[dict]) -> str:
    if not itens:
        return ""
    clausulas: list[str] = []
    total = len(itens)
    for i, item in enumerate(itens):
        texto = _limpar_titulo(item.get("text") or "")
        if total == 1:
            quando = " no decorrer do dia"
        elif i == 0:
            quando = " no início do dia"
        elif i == total - 1:
            quando = " no decorrer do dia"
        else:
            quando = "" if texto.rstrip().lower().endswith("sequência") else " na sequência"
        clausulas.append(f"{texto}{quando}")
    if total == 1:
        frase = clausulas[0]
    else:
        frase = f"{', '.join(clausulas[:-1])} e {clausulas[-1]}"
    return f"{frase[0].upper()}{frase[1:]}."


def get_goal(session, dia: str | None = None, ws_id: str | None = None,
             force: bool = False) -> dict:
    """Lê a meta do dia do arquivo ou gera/grava na primeira vez do dia."""
    from relay.db.models import todo_priority_num
    from relay.today import listar

    dia = dia or date.today().isoformat()
    salvo = _ler(ws_id)
    dados = listar(session, dia)
    itens = dados.get("items") or []
    abertos = [i for i in itens if not i.get("done")]
    abertos.sort(key=lambda i: (
        i.get("priorityNum") if i.get("priorityNum") is not None else 9999,
        i.get("time") or "99:99",
        i.get("id") or 0,
    ))

    # Cache do dia: só reusa se é do mesmo dia e (já tinha itens abertos ou
    # continua sem itens). Se foi salvo vazio e agora há TODOs, regenera.
    cache_valido = (
        not force
        and salvo.get("date") == dia
        and bool(str(salvo.get("objetivo") or "").strip())
        and (bool(salvo.get("hasOpen")) or not abertos)
    )
    if cache_valido:
        return {**salvo, "cached": True}

    if not itens:
        objetivo = "Nenhum TODO para hoje ainda — monte o plano na aba Para Hoje."
    elif not abertos:
        objetivo = f"Todos os {len(itens)} TODOs de hoje foram concluídos. Dia livre para o próximo foco."
    else:
        objetivo = texto_objetivo(abertos[:3])

    agora = datetime.now().isoformat(timespec="seconds")
    novo = {
        "date": dia,
        "workspace": ws_id or get_active_workspace_id(),
        "objetivo": objetivo,
        "generatedAt": agora,
        "hasOpen": bool(abertos),
    }
    _gravar(novo, ws_id)
    return {**novo, "cached": False}


def read_goal(ws_id: str | None = None) -> dict:
    return _ler(ws_id)
