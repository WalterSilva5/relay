"""Telemetria local de uso de IA (tokens por chamada, feature, modelo e hora).

Objetivo: enxergar **cadência** (uso regular em horário de trabalho), custo por
feature e o teto diário. Não guarda prompt nem resposta — só contadores e o
nome da feature que originou a chamada.

A gravação é best-effort: qualquer falha (banco travado, fora de contexto) é
silenciosa e nunca derruba a chamada de IA.

Limitações conhecidas (P2):
- `with_structured_output`: o LangChain devolve o objeto parseado, sem
  `usage_metadata` — a telemetria grava **estimativa** (~4 chars/token sobre
  mensagens + JSON final), não os contadores reais do provedor.
- agente LangGraph (`agent.run_agent`): são N chamadas internas (uma por
  passo ReAct); o invólucro grava **uma linha agregada** com duração total e
  estimativa de tokens (entrada = histórico, saída = resposta final). Não
  reflete ferramentas nem passos intermediários.
- provedores que não informam `usage_metadata` (ex.: alguns gateways)
  também caem na estimativa.
"""
from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta

# Nome curto e legível por módulo que chama a IA.
_FEATURES = {
    "relay.followup": "acompanhamento",
    "relay.daily_briefing": "resumo_dia",
    "relay.bullet_list": "bullet_list",
    "relay.daily_advance": "avanco_dia",
    "relay.team_report": "relatorio_semanal",
    "relay.ai.agent": "assistente",
    "relay.one_on_one": "um_a_um",
    "relay.ai.llm": "geral",
    "relay.transcricoes.summarizer": "reuniao_resumo",
    "relay.transcricoes.live_assistant": "reuniao_ao_vivo",
    "relay.transcricoes.assistants": "reuniao",
    "relay.study.assistant": "estudos",
    "relay.codereview": "code_review",
    "relay.day_review": "fechamento_dia",
}


def feature_atual(profundidade: int = 2) -> str:
    """Descobre a feature pelo módulo que chamou o `llm` (sem poluir call sites)."""
    try:
        frame = sys._getframe(profundidade)
        modulo = frame.f_globals.get("__name__", "")
    except Exception:  # noqa: BLE001
        return "geral"
    if modulo in _FEATURES:
        return _FEATURES[modulo]
    # fallback: último componente do módulo (ex.: relay.english -> english)
    return modulo.rsplit(".", 1)[-1] or "geral"


def tokens_da_resposta(resposta) -> tuple[int, int]:
    """Extrai (entrada, saída) do AIMessage; 0/0 quando o provedor não informa."""
    meta = getattr(resposta, "usage_metadata", None) or {}
    try:
        entrada = int(meta.get("input_tokens") or 0)
        saida = int(meta.get("output_tokens") or 0)
        return entrada, saida
    except (TypeError, ValueError):
        return 0, 0


def estimar_tokens(texto: str) -> int:
    """Heurística de tokens (~4 chars/token) para quando o provedor não informa.

    Usada no `with_structured_output` (que devolve o objeto parseado, sem
    `usage_metadata`) e no agente LangGraph (múltiplas chamadas internas).
    É estimativa — o painel mostra ordem de grandeza, não fatura exata.
    """
    try:
        return max(1, len(texto or "") // 4)
    except Exception:  # noqa: BLE001
        return 0


def estimar_tokens_mensagens(mensagens, resposta_texto: str = "") -> tuple[int, int]:
    """Estima (entrada, saída) a partir das mensagens + texto final."""
    try:
        partes = []
        for m in mensagens or []:
            if isinstance(m, (tuple, list)) and len(m) == 2:
                partes.append(str(m[1] or ""))
            elif isinstance(m, dict):
                partes.append(str(m.get("content", "") or ""))
            else:
                conteudo = getattr(m, "content", "")
                partes.append(conteudo if isinstance(conteudo, str) else str(conteudo))
        return estimar_tokens("\n".join(partes)), estimar_tokens(resposta_texto)
    except Exception:  # noqa: BLE001
        return 0, 0


def record(*, feature: str = "geral", provider: str = "", model: str = "",
           input_tokens: int = 0, output_tokens: int = 0, duration_ms: int = 0,
           ok: bool = True, error: str = "") -> None:
    """Grava uma chamada de IA. Nunca levanta exceção."""
    try:
        from relay.db.models import AiUsage, get_session

        entrada = max(0, int(input_tokens or 0))
        saida = max(0, int(output_tokens or 0))
        sessao = get_session()
        try:
            sessao.add(AiUsage(
                feature=(feature or "geral")[:60],
                provider=(provider or "")[:60],
                model=(model or "")[:120],
                input_tokens=entrada,
                output_tokens=saida,
                total_tokens=entrada + saida,
                duration_ms=max(0, int(duration_ms or 0)),
                ok=bool(ok),
                error=(error or "")[:300],
            ))
            sessao.commit()
        finally:
            sessao.close()
    except Exception:  # noqa: BLE001
        pass


def _inicio_do_dia(dia: date | None = None) -> datetime:
    return datetime.combine(dia or date.today(), time.min)


def total_do_dia(dia: date | None = None) -> int:
    try:
        from sqlalchemy import func

        from relay.db.models import AiUsage, get_session

        sessao = get_session()
        try:
            valor = (
                sessao.query(func.coalesce(func.sum(AiUsage.total_tokens), 0))
                .filter(AiUsage.at >= _inicio_do_dia(dia),
                        AiUsage.at < _inicio_do_dia(dia) + timedelta(days=1))
                .scalar()
            )
            return int(valor or 0)
        finally:
            sessao.close()
    except Exception:  # noqa: BLE001
        return 0


def _config_budget() -> dict:
    try:
        from relay.config import get_ai_budget

        cfg = get_ai_budget()
        limite = int(cfg.get("dailyTokens") or 0)
        aviso = int(cfg.get("warnPct") or 80)
        return {"dailyTokens": max(0, limite), "warnPct": min(99, max(10, aviso))}
    except Exception:  # noqa: BLE001
        return {"dailyTokens": 0, "warnPct": 80}


def budget_status() -> dict:
    cfg = _config_budget()
    usado = total_do_dia()
    limite = cfg["dailyTokens"]
    pct = round(usado / limite * 100) if limite else 0
    return {
        "used": usado,
        "limit": limite,
        "warnPct": cfg["warnPct"],
        "pct": pct,
        "over": bool(limite and usado >= limite),
        "warn": bool(limite and pct >= cfg["warnPct"]),
    }


def resumo(dias: int = 7, hoje: date | None = None) -> dict:
    """Agregados para o painel: por dia, por hora (hoje), por feature e modelo."""
    from sqlalchemy import func

    from relay.db.models import AiUsage, get_session

    hoje = hoje or date.today()
    inicio = _inicio_do_dia(hoje) - timedelta(days=max(0, dias - 1))
    sessao = get_session()
    try:
        linhas = (
            sessao.query(
                func.date(AiUsage.at).label("dia"),
                func.coalesce(func.sum(AiUsage.input_tokens), 0),
                func.coalesce(func.sum(AiUsage.output_tokens), 0),
                func.count(AiUsage.id),
            )
            .filter(AiUsage.at >= inicio)
            .group_by(func.date(AiUsage.at))
            .all()
        )
        por_dia = {
            str(d): {"input": int(i or 0), "output": int(o or 0), "total": int(i or 0) + int(o or 0), "calls": int(c or 0)}
            for d, i, o, c in linhas
        }
        serie = []
        for n in range(dias):
            dia = (inicio + timedelta(days=n)).date().isoformat()
            serie.append({"date": dia, **por_dia.get(dia, {"input": 0, "output": 0, "total": 0, "calls": 0})})

        horas = [0] * 24
        hoje_linhas = (
            sessao.query(func.strftime("%H", AiUsage.at), AiUsage.total_tokens)
            .filter(AiUsage.at >= _inicio_do_dia(hoje),
                    AiUsage.at < _inicio_do_dia(hoje) + timedelta(days=1))
            .all()
        )
        for hora, total in hoje_linhas:
            try:
                horas[int(hora)] += int(total or 0)
            except (TypeError, ValueError):
                continue

        por_feature = [
            {"feature": f or "geral", "total": int(t or 0), "calls": int(c or 0)}
            for f, t, c in (
                sessao.query(AiUsage.feature,
                             func.coalesce(func.sum(AiUsage.total_tokens), 0),
                             func.count(AiUsage.id))
                .filter(AiUsage.at >= inicio)
                .group_by(AiUsage.feature)
                .order_by(func.coalesce(func.sum(AiUsage.total_tokens), 0).desc())
                .all()
            )
        ]
        por_modelo = [
            {"model": m or "(sem modelo)", "total": int(t or 0)}
            for m, t in (
                sessao.query(AiUsage.model,
                             func.coalesce(func.sum(AiUsage.total_tokens), 0))
                .filter(AiUsage.at >= inicio)
                .group_by(AiUsage.model)
                .order_by(func.coalesce(func.sum(AiUsage.total_tokens), 0).desc())
                .all()
            )
        ]
        recentes = [
            {"at": r.at.isoformat() if r.at else None, "feature": r.feature,
             "model": r.model, "total": r.total_tokens, "ok": bool(r.ok)}
            for r in sessao.query(AiUsage).order_by(AiUsage.at.desc()).limit(20).all()
        ]
        total_dias = sum(d["total"] for d in serie)
        return {
            "days": serie,
            "hours": horas,
            "features": por_feature,
            "models": por_modelo,
            "recent": recentes,
            "total": total_dias,
            "today": total_do_dia(hoje),
            "budget": budget_status(),
        }
    finally:
        sessao.close()
