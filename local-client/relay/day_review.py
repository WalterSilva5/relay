"""Reflexão guiada do fechamento do dia.

O usuário cola o doc de daily e o programa devolve perguntas
(autocrítica, pontos a melhorar, tarefas do dia seguinte, bloqueios).
Depois das respostas, gera a síntese de encerramento.

Sem provedor de IA (ou se a chamada falhar), cai em perguntas/síntese
fixas (heurística) — nunca inventa: só organiza o que o usuário escreveu.
"""
from __future__ import annotations

MAX_DOC = 12000

_SYSTEM_PERGUNTAS = """Você conduz o fechamento do dia de um desenvolvedor.
Recebe o DOC DE DAILY de hoje (o que foi feito) e devolve perguntas de reflexão.

Devolva JSON válido:
{
  "questions": [
    {"id": "autocritica", "topic": "Autocrítica", "question": "pergunta", "hint": "exemplo curto"},
    {"id": "melhorar", "topic": "Pontos a melhorar", "question": "pergunta", "hint": "exemplo curto"},
    {"id": "amanha", "topic": "Amanhã", "question": "pergunta", "hint": "exemplo curto"},
    {"id": "bloqueios", "topic": "Bloqueios", "question": "pergunta", "hint": "exemplo curto"}
  ]
}

Regras:
- 4 a 6 perguntas, curtas e diretas, em português do Brasil.
- Cada pergunta ancorada no doc (cite o que a pessoa escreveu, sem inventar fatos novos).
- Pelo menos 1 de autocrítica, 1 de pontos a melhorar e 1 de tarefas para o dia seguinte.
- hint: exemplo de resposta em no máximo 12 palavras (pode ser vazio).
- Responda SOMENTE com o JSON."""

_SYSTEM_SINTESE = """Você fecha o dia de um desenvolvedor a partir do DOC DE DAILY
e das RESPOSTAS dele às perguntas de reflexão.

Devolva markdown em português do Brasil, curto e direto:
## Autocrítica
## Pontos a melhorar
## Para amanhã
## Síntese do dia (2-3 frases)

Regras:
- Use SOMENTE o doc e as respostas; não invente fatos, cards ou números.
- "Para amanhã": lista de até 5 itens acionáveis em bullets "- ".
- Sem moralismo, sem jargão de coaching vazio."""


def _limpar(texto: str, limite: int = MAX_DOC) -> str:
    return " ".join((texto or "").split())[:limite]


def perguntas_padrao() -> list[dict]:
    """Perguntas fixas (sem IA): os 4 temas que o fechamento sempre cobre."""
    return [
        {"id": "autocritica", "topic": "Autocrítica",
         "question": "O que hoje ficou abaixo do seu padrão? O que você faria diferente?",
         "hint": "Ex.: deixei um teste passar sem evidência"},
        {"id": "melhorar", "topic": "Pontos a melhorar",
         "question": "Qual ponto de processo ou técnica você quer melhorar amanhã?",
         "hint": "Ex.: validar a paridade antes do push"},
        {"id": "amanha", "topic": "Amanhã",
         "question": "Quais são as 3 tarefas prioritárias de amanhã?",
         "hint": "Ex.: MIG-123, revisão do PR, daily"},
        {"id": "bloqueios", "topic": "Bloqueios",
         "question": "O que travou hoje ou pode travar amanhã? De quem você precisa?",
         "hint": "Ex.: aguardando tabela em homolog"},
    ]


def gerar_perguntas(daily_doc: str) -> dict:
    """Gera as perguntas a partir do doc colado. Sempre devolve `questions`."""
    texto = _limpar(daily_doc)
    if not texto.strip():
        return {"questions": [], "engine": "empty"}
    try:
        from relay.ai.llm import invoke_json

        dados = invoke_json(
            [("system", _SYSTEM_PERGUNTAS),
             ("user", "DOC DE DAILY:\n" + texto + "\n\nResponda somente com o JSON.")],
            temperature=0.3,
            timeout=120,
        )
        brutas = dados.get("questions") or []
        perguntas = []
        for i, q in enumerate(brutas):
            if not isinstance(q, dict) or not str(q.get("question") or "").strip():
                continue
            perguntas.append({
                "id": str(q.get("id") or f"q{i + 1}"),
                "topic": str(q.get("topic") or "Reflexão"),
                "question": str(q.get("question")).strip(),
                "hint": str(q.get("hint") or ""),
            })
            if len(perguntas) >= 6:
                break
        if perguntas:
            return {"questions": perguntas, "engine": "llm"}
    except Exception:  # noqa: BLE001
        pass
    return {"questions": perguntas_padrao(), "engine": "heuristic"}


def _sintese_heuristica(daily_doc: str, respostas: list[dict]) -> str:
    linhas = ["## Autocrítica", ""]
    por_id = {str(r.get("id")): str(r.get("answer") or "").strip()
              for r in (respostas or []) if isinstance(r, dict)}
    auto = por_id.get("autocritica", "").strip()
    linhas.append(auto if auto else "_Sem registro._")
    linhas += ["", "## Pontos a melhorar", ""]
    melh = por_id.get("melhorar", "").strip()
    linhas.append(melh if melh else "_Sem registro._")
    linhas += ["", "## Para amanhã", ""]
    am = por_id.get("amanha", "").strip()
    if am:
        for item in [x.strip(" -•\t") for x in am.replace(";", "\n").splitlines() if x.strip()]:
            linhas.append(f"- {item}")
    else:
        linhas.append("_Sem registro._")
    bloq = por_id.get("bloqueios", "").strip()
    if bloq:
        linhas += ["", "## Bloqueios", "", bloq]
    linhas += ["", "## Síntese do dia", "",
              "Fechamento registrado a partir do doc de daily e das respostas acima."]
    return "\n".join(linhas)


def gerar_sintese(daily_doc: str, respostas: list[dict]) -> dict:
    """Gera a síntese de encerramento a partir do doc + respostas."""
    texto = _limpar(daily_doc)
    pares = []
    for r in (respostas or []):
        if not isinstance(r, dict):
            continue
        q = str(r.get("question") or r.get("id") or "").strip()
        a = str(r.get("answer") or "").strip()
        if q or a:
            pares.append(f"P: {q}\nR: {a}")
    bloco = "\n\n".join(pares)[:6000]
    try:
        from relay.ai.llm import invoke_text

        sintese = invoke_text(
            [("system", _SYSTEM_SINTESE),
             ("user", f"DOC DE DAILY:\n{texto}\n\nRESPOSTAS:\n{bloco or '(sem respostas)'}")],
            temperature=0.2,
            timeout=120,
        ).strip()
        if sintese:
            return {"closing": sintese, "engine": "llm"}
    except Exception:  # noqa: BLE001
        pass
    return {"closing": _sintese_heuristica(texto, respostas), "engine": "heuristic"}
