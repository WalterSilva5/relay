"""Provedor Claude Code (assinatura) via CLI oficial — sem API key.

O Relay executa o Claude Code em modo headless (`claude -p`) e usa a assinatura
Claude Pro/Max já autenticada na máquina. Não é a API da Anthropic: não precisa
de `api_key`, e o consumo entra na assinatura (sujeito aos limites dela).

Limitações assumidas (em troca de não exigir chave):
- sem streaming: cada chamada devolve o texto completo;
- latência maior por chamada (o CLI inicia um processo a cada pedido);
- sem function-calling nativo: `with_structured_output` pede JSON no prompt e
  valida no retorno (o `llm.py` ainda tem o fallback de parse manual);
- visão não suportada (imagem em mensagem gera erro claro);
- o binário `claude` precisa estar instalado e logado nesta máquina.
"""
from __future__ import annotations

import json
import shutil
import subprocess

DEFAULT_COMMAND = "claude"
# Aliases aceitos pelo CLI; vazio = modelo padrão da assinatura.
MODEL_ALIASES = ["", "sonnet", "opus", "haiku"]


def cli_path(command: str | None = None) -> str | None:
    return shutil.which((command or DEFAULT_COMMAND).strip() or DEFAULT_COMMAND)


def status(command: str | None = None) -> dict:
    """Estado do CLI: encontrado, caminho e versão (sem gastar tokens)."""
    caminho = cli_path(command)
    if not caminho:
        return {
            "found": False,
            "path": None,
            "version": None,
            "message": (
                "CLI do Claude Code não encontrado. Instale com "
                "`npm install -g @anthropic-ai/claude-code` e rode `claude` uma vez para logar."
            ),
        }
    try:
        proc = subprocess.run(
            [caminho, "--version"], capture_output=True, text=True, timeout=20
        )
        versao = (proc.stdout or proc.stderr or "").strip().splitlines()[0][:120]
        return {"found": True, "path": caminho, "version": versao, "message": "CLI encontrado."}
    except Exception as e:  # noqa: BLE001
        return {"found": True, "path": caminho, "version": None, "message": f"CLI sem resposta: {e}"}


def _content_to_text(content) -> str:
    """Converte o content de uma mensagem (str ou lista multimodal) em texto."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        partes = []
        for bloco in content:
            if isinstance(bloco, str):
                partes.append(bloco)
            elif isinstance(bloco, dict):
                tipo = bloco.get("type")
                if tipo in ("text", "input_text"):
                    partes.append(str(bloco.get("text") or ""))
                elif tipo in ("image_url", "image", "input_image"):
                    raise ValueError(
                        "O provedor Claude Code (CLI) não suporta imagens. "
                        "Use um provedor OpenAI-compatível com visão para este recurso."
                    )
        return "\n".join(p for p in partes if p)
    return str(content)


def _papel(msg) -> str:
    """Normaliza o papel da mensagem (tuple, dict ou BaseMessage)."""
    if isinstance(msg, (tuple, list)) and len(msg) == 2:
        return str(msg[0]).lower()
    if isinstance(msg, dict):
        return str(msg.get("role") or msg.get("type") or "user").lower()
    return str(getattr(msg, "type", "user") or "user").lower()


def _texto(msg) -> str:
    if isinstance(msg, (tuple, list)) and len(msg) == 2:
        return _content_to_text(msg[1])
    if isinstance(msg, dict):
        return _content_to_text(msg.get("content", ""))
    return _content_to_text(getattr(msg, "content", ""))


def messages_to_prompt(messages) -> str:
    """Achata o histórico no prompt de um turno do CLI.

    O CLI não recebe a lista de mensagens: ele recebe um prompt único. Papéis
    viram marcadores para preservar o contexto (system/user/assistant).
    """
    if isinstance(messages, (str, bytes)):
        return messages if isinstance(messages, str) else messages.decode()
    linhas: list[str] = []
    for msg in messages or []:
        papel = _papel(msg)
        texto = _texto(msg).strip()
        if not texto:
            continue
        if papel in ("system", "developer"):
            linhas.append(f"Instruções de sistema:\n{texto}")
        elif papel in ("ai", "assistant", "model"):
            linhas.append(f"Assistente: {texto}")
        else:
            linhas.append(f"Usuário: {texto}")
    linhas.append("Responda como assistente, em português do Brasil, sem repetir as instruções.")
    return "\n\n".join(linhas)


def run_prompt_com_uso(provider: dict, prompt: str, timeout: int = 120) -> dict:
    """Executa `claude -p` e devolve texto + uso informado pelo CLI."""
    caminho = cli_path(provider.get("command"))
    if not caminho:
        raise RuntimeError(
            "CLI do Claude Code não encontrado. Instale com "
            "`npm install -g @anthropic-ai/claude-code` e faça login (`claude`)."
        )
    cmd = [caminho, "-p", prompt, "--output-format", "json"]
    modelo = (provider.get("model") or "").strip()
    if modelo:
        cmd += ["--model", modelo]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Claude Code excedeu {timeout}s sem responder.")
    saida = (proc.stdout or "").strip()
    erro = (proc.stderr or "").strip()
    if proc.returncode != 0:
        raise RuntimeError(erro[:600] or f"Claude Code saiu com código {proc.returncode}.")
    uso = {"text": "", "input_tokens": 0, "output_tokens": 0, "duration_ms": 0}
    try:
        dados = json.loads(saida)
    except json.JSONDecodeError:
        if saida:
            uso["text"] = saida
            return uso
        raise RuntimeError(erro[:600] or "Claude Code não devolveu texto.")
    if isinstance(dados, dict):
        if dados.get("is_error"):
            raise RuntimeError(str(dados.get("result") or dados.get("subtype") or "erro no CLI"))
        resultado = dados.get("result")
        if resultado is None and isinstance(dados.get("message"), dict):
            resultado = dados["message"].get("content")
        uso["text"] = str(resultado if resultado is not None else saida)
        detalhe = dados.get("usage") or {}
        if isinstance(detalhe, dict):
            try:
                uso["input_tokens"] = int(detalhe.get("input_tokens") or 0)
                uso["output_tokens"] = int(detalhe.get("output_tokens") or 0)
            except (TypeError, ValueError):
                pass
        try:
            uso["duration_ms"] = int(dados.get("duration_ms") or 0)
        except (TypeError, ValueError):
            pass
        return uso
    uso["text"] = saida
    return uso


def run_prompt(provider: dict, prompt: str, timeout: int = 120) -> str:
    """Executa `claude -p` e devolve o texto. Levanta RuntimeError com o motivo."""
    return run_prompt_com_uso(provider, prompt, timeout=timeout)["text"]


class _Structured:
    """`with_structured_output` sem function-calling: pede JSON no prompt."""

    def __init__(self, modelo: "ClaudeCliChatModel", schema):
        self.modelo = modelo
        self.schema = schema

    def invoke(self, messages, config=None, **kwargs):
        schema_json = json.dumps(self.schema.model_json_schema(), ensure_ascii=False)
        prompt = (
            messages_to_prompt(messages)
            + "\n\nResponda APENAS com um objeto JSON válido, sem markdown, "
            + "seguindo este JSON Schema:\n" + schema_json
        )
        texto = run_prompt(self.modelo.provider, prompt, timeout=self.modelo.timeout)
        from relay.transcricoes.summarizer import _parse_json_response

        dados = _parse_json_response(texto)
        try:
            return self.schema(**dados)
        except Exception:  # noqa: BLE001
            return dados


class ClaudeCliChatModel:
    """Objeto mínimo compatível com o que o Relay usa de um chat model.

    `llm.py` chama `.invoke(messages)` e, quando há schema, `.with_structured_output`.
    O agente com ferramentas (LangGraph) não é suportado — `agent.py` detecta
    o provedor CLI e responde sem ferramentas.
    """

    def __init__(self, provider: dict, temperature: float = 0.3, timeout: int = 120):
        self.provider = provider
        self.temperature = temperature
        self.timeout = timeout

    @property
    def model_name(self) -> str:
        modelo = (self.provider.get("model") or "").strip() or "default"
        return f"claude-cli:{modelo}"

    def invoke(self, messages, config=None, **kwargs):
        from langchain_core.messages import AIMessage

        prompt = messages_to_prompt(messages)
        uso = run_prompt_com_uso(self.provider, prompt, timeout=self.timeout)
        entrada = int(uso.get("input_tokens") or 0)
        saida = int(uso.get("output_tokens") or 0)
        return AIMessage(
            content=uso.get("text") or "",
            usage_metadata={
                "input_tokens": entrada,
                "output_tokens": saida,
                "total_tokens": entrada + saida,
            },
        )

    def with_structured_output(self, schema, **kwargs):
        return _Structured(self, schema)
