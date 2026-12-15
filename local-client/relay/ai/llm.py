"""Camada central de chamadas ao LLM.

Um único ponto para: reusar o modelo (cache em build_chat_model), obter JSON de
forma robusta (with_structured_output do LangChain quando o provedor suporta
function-calling; senão, fallback para parse manual) e chamadas de texto.

Todos os assistentes (triagem, digest, tradutor, code review, inglês, reunião ao
vivo, etc.) devem usar `invoke_json`/`invoke_text` em vez de falar com o
ChatOpenAI direto — assim otimizações (retry, cache, structured output) ficam
num lugar só.
"""
from __future__ import annotations

import logging
import time

logger = logging.getLogger("relay.ai.llm")

# Modelos que não suportam structured output (function-calling/json schema).
# Descoberto por tentativa: uma vez que falha, cai direto no fallback.
_NO_STRUCTURED: set[str] = set()


def get_chat_model(temperature: float = 0.3, provider: dict | None = None,
                   timeout: int = 120):
    """Modelo de chat (reusado do cache). Levanta ProviderNotConfigured.

    `timeout` permite que chamadas sensíveis a latência (extração ao vivo)
    falhem rápido em vez de segurar o worker pelo padrão longo do provedor.
    """
    from relay.ai.providers import build_chat_model
    return build_chat_model(provider=provider, temperature=temperature,
                            timeout=timeout)


def _model_id(model) -> str:
    return (getattr(model, "model_name", None)
            or getattr(model, "model", None) or str(type(model)))


def _telemetria(feature: str, inicio: float, resposta=None, *, ok: bool = True, erro: str = "") -> None:
    """Grava a chamada no medidor local. Nunca interrompe o fluxo de IA."""
    try:
        from relay.ai import usage

        provedor = {}
        try:
            from relay.config import get_active_ai_provider

            provedor = get_active_ai_provider() or {}
        except Exception:  # noqa: BLE001
            provedor = {}
        entrada, saida = usage.tokens_da_resposta(resposta) if resposta is not None else (0, 0)
        usage.record(
            feature=feature,
            provider=str(provedor.get("id") or ""),
            model=str(provedor.get("model") or ""),
            input_tokens=entrada,
            output_tokens=saida,
            duration_ms=int((time.monotonic() - inicio) * 1000),
            ok=ok,
            error=erro,
        )
    except Exception:  # noqa: BLE001
        pass


def invoke_text(messages, temperature: float = 0.3, provider: dict | None = None,
                timeout: int = 120) -> str:
    """Chamada de texto simples. `messages`: lista de (role, content)."""
    from relay.ai import usage

    feature = usage.feature_atual(2)
    inicio = time.monotonic()
    try:
        model = get_chat_model(temperature, provider, timeout=timeout)
        resp = model.invoke(messages)
        _telemetria(feature, inicio, resp)
        return getattr(resp, "content", str(resp))
    except Exception as e:  # noqa: BLE001
        _telemetria(feature, inicio, ok=False, erro=str(e)[:300])
        raise


def invoke_vision(image_bytes: bytes, prompt: str, mime: str = "image/png",
                  temperature: float = 0.2, provider: dict | None = None) -> str:
    """Envia uma imagem + prompt para um modelo com visão e retorna texto.

    A imagem vai como data URL base64 no formato multimodal do OpenAI/LangChain.
    Levanta exceção se o provedor/modelo ativo não suportar visão — o chamador
    deve tratar o fallback (ex.: registrar só o nome do arquivo).
    """
    import base64

    from langchain_core.messages import HumanMessage

    from relay.ai import usage

    feature = usage.feature_atual(2)
    inicio = time.monotonic()
    b64 = base64.b64encode(image_bytes).decode("ascii")
    url = f"data:{mime};base64,{b64}"
    try:
        model = get_chat_model(temperature, provider)
        msg = HumanMessage(content=[
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": url}},
        ])
        resp = model.invoke([msg])
        _telemetria(feature, inicio, resp)
        return getattr(resp, "content", str(resp))
    except Exception as e:  # noqa: BLE001
        _telemetria(feature, inicio, ok=False, erro=str(e)[:300])
        raise


def _provedor_info(explicito: dict | None = None) -> tuple[str, str]:
    """(provider_id, model) para a telemetria estimada (best-effort)."""
    prov = explicito or {}
    if not prov:
        try:
            from relay.config import get_active_ai_provider

            prov = get_active_ai_provider() or {}
        except Exception:  # noqa: BLE001
            prov = {}
    return str(prov.get("id") or ""), str(prov.get("model") or "")


def _telemetria_estimada(feature: str, inicio: float, messages,
                         texto_saida: str, model=None,
                         prov_explicito: dict | None = None) -> None:
    """Grava estimativa de tokens (structured output não devolve usage)."""
    try:
        from relay.ai import usage as _u

        ein, sout = _u.estimar_tokens_mensagens(messages, texto_saida)
        pid, pmodel = _provedor_info(prov_explicito)
        _u.record(feature=feature, provider=pid,
                  model=pmodel or (_model_id(model) if model is not None else ""),
                  input_tokens=ein, output_tokens=sout,
                  duration_ms=int((time.monotonic() - inicio) * 1000))
    except Exception:  # noqa: BLE001
        pass


def invoke_json(messages, schema=None, temperature: float = 0.2,
                provider: dict | None = None, timeout: int = 120) -> dict:
    """Chamada que retorna um dict.

    Se `schema` (um pydantic BaseModel) for dado e o provedor suportar, usa
    `with_structured_output` (saída garantidamente no formato). Caso contrário
    (ou se falhar), cai no parse manual robusto do texto.

    `messages`: lista de (role, content).
    """
    from relay.transcricoes.summarizer import _parse_json_response

    from relay.ai import usage

    feature = usage.feature_atual(2)
    inicio = time.monotonic()
    try:
        model = get_chat_model(temperature, provider, timeout=timeout)
        mid = _model_id(model)

        if schema is not None and mid not in _NO_STRUCTURED:
            try:
                result = model.with_structured_output(schema).invoke(messages)
                if hasattr(result, "model_dump"):
                    # structured output perde o usage_metadata: estima (P2).
                    _telemetria_estimada(
                        feature, inicio, messages,
                        result.model_dump_json() if hasattr(result, "model_dump_json") else str(result),
                        model=model, prov_explicito=provider)
                    return result.model_dump()
                if isinstance(result, dict):
                    import json as _json

                    _telemetria_estimada(
                        feature, inicio, messages,
                        _json.dumps(result, ensure_ascii=False, default=str),
                        model=model, prov_explicito=provider)
                    return result
                logger.info("structured_output devolveu tipo inesperado (%s); fallback", type(result))
            except Exception as e:  # noqa: BLE001
                logger.info("structured_output indisponível em '%s' (%s); usando fallback", mid, e)
                _NO_STRUCTURED.add(mid)

        resp = model.invoke(messages)
        _telemetria(feature, inicio, resp)
        return _parse_json_response(getattr(resp, "content", str(resp)))
    except Exception as e:  # noqa: BLE001
        _telemetria(feature, inicio, ok=False, erro=str(e)[:300])
        raise
