"""Módulo 1:1 — pessoas, encontros, checklists e documentos.

Não é reunião de projeto: não injeta board, métricas ou tarefas. O conteúdo é
de carreira/desenvolvimento e fica no diretório de documentos da pessoa
(preparação, plano, roteiro, análise, transcrição, PDI).

Fonte da verdade (P2): o **vault é canônico** — os arquivos
`plano-1-1-<slug>-<mm>-<aaaa>.md` e `analise-1-1-<slug>-<mm>-<aaaa>.md` no
`doc_dir` da pessoa. O banco (`OneOnOne.plan_md/analysis_md` +
`plan_path/analysis_path`) é só **índice** para listagem rápida. Todo caminho
de geração (API `plan`/`analyze`) persiste o arquivo primeiro e atualiza o
índice na mesma transação; sem `doc_dir` válido o arquivo não existe e o
índice carrega um aviso de que o vault está ausente.

Conteúdo sensível (P2): `OneOnOne.sensitive=True` bloqueia o envio à nuvem —
plano/análise caem na heurística local com aviso, a menos que o chamador passe
um provedor explicitamente local (`is_local_provider`) ou `allow_sensitive`.
A IA é opcional por chamada (plano/análise) e usa o provedor do workspace.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

# Checklist padrão de quem CONDUZ o 1:1 (baseado no ciclo do vault).
CHECKLIST_LEAD = [
    {"id": "antes-pdi", "phase": "antes", "label": "Reler o PDI atual e as evidências recentes"},
    {"id": "antes-evidencia", "phase": "antes", "label": "Escolher 1 reconhecimento e 1 ponto de desenvolvimento (fato + data + efeito)"},
    {"id": "antes-pauta", "phase": "antes", "label": "Pedir 2–3 pontos ao liderado e enviar a pauta 24h antes"},
    {"id": "antes-ambiente", "phase": "antes", "label": "Reservar 45 min sem interrupção, câmera aberta, notificações desligadas"},
    {"id": "antes-gravacao", "phase": "antes", "label": "Se for gravar, pedir autorização e explicar o uso"},
    {"id": "durante-abertura", "phase": "durante", "label": "Abertura: explicar o formato e devolver a palavra"},
    {"id": "durante-escuta", "phase": "durante", "label": "Escutar a autoavaliação antes de falar (meta: 70% do liderado)"},
    {"id": "durante-feedback", "phase": "durante", "label": "Dar 1 feedback específico e 1 reconhecimento"},
    {"id": "durante-metas", "phase": "durante", "label": "Converter metas vagas em metas observáveis, com evidência"},
    {"id": "durante-apoio", "phase": "durante", "label": "Combinar o apoio da liderança, com prazo"},
    {"id": "depois-resumo", "phase": "depois", "label": "Resumir o que ficou combinado e confirmar com a pessoa"},
    {"id": "depois-analise", "phase": "depois", "label": "Registrar análise (proporção de fala, ajustes) e próximo encontro"},
    {"id": "depois-pdi", "phase": "depois", "label": "Atualizar o PDI com metas e evidências"},
]

# Checklist de quem é ENTREVISTADO (você leva seus pontos).
CHECKLIST_PARTICIPANT = [
    {"id": "antes-evidencias", "phase": "antes", "label": "Escolher 3 evidências com fato + data + efeito (não uma lista de cards)"},
    {"id": "antes-tese", "phase": "antes", "label": "Ensaiar a tese em 1 minuto, em voz alta, sem ler"},
    {"id": "antes-perguntas", "phase": "antes", "label": "Preparar 3 perguntas para o líder"},
    {"id": "antes-reconhecimento", "phase": "antes", "label": "Preparar 1 reconhecimento e 1 pedido"},
    {"id": "antes-metas", "phase": "antes", "label": "Revisar as metas do PDI e a evidência de cada uma"},
    {"id": "durante-tese", "phase": "durante", "label": "Abrir com a tese (o fio da conversa)"},
    {"id": "durante-evidencias", "phase": "durante", "label": "Usar evidência, não adjetivo"},
    {"id": "durante-perguntas", "phase": "durante", "label": "Fazer as 3 perguntas"},
    {"id": "depois-registro", "phase": "depois", "label": "Registrar o que ficou combinado e o próximo passo"},
    {"id": "depois-pdi", "phase": "depois", "label": "Atualizar o PDI com o retorno da conversa"},
]


def checklist_padrao(mode: str) -> list[dict]:
    base = CHECKLIST_PARTICIPANT if (mode or "").upper() == "PARTICIPANT" else CHECKLIST_LEAD
    return [{**item, "done": False} for item in base]


def slug(nome: str) -> str:
    limpo = re.sub(r"[^a-z0-9]+", "-", (nome or "").lower()).strip("-")
    return limpo or "pessoa"


def doc_dir_valido(caminho: str | None) -> Path | None:
    bruto = (caminho or "").strip()
    if not bruto:
        return None
    destino = Path(bruto).expanduser()
    return destino if destino.is_dir() else None


def arquivos_do_diretorio(caminho: str | None) -> list[dict]:
    """Lista .md/.pdf do diretório da pessoa (metadados; conteúdo sob demanda)."""
    pasta = doc_dir_valido(caminho)
    if pasta is None:
        return []
    itens = []
    for arq in sorted(pasta.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not arq.is_file() or arq.suffix.lower() not in (".md", ".pdf"):
            continue
        info = arq.stat()
        itens.append({
            "name": arq.name,
            "size": info.st_size,
            "modified": datetime.fromtimestamp(info.st_mtime).isoformat(),
            "kind": "pdf" if arq.suffix.lower() == ".pdf" else "md",
        })
    return itens


def ler_documento(caminho: str | None, nome: str, max_chars: int = 40000) -> str | None:
    pasta = doc_dir_valido(caminho)
    if pasta is None:
        return None
    # só o nome, nunca caminho relativo/absoluto vindo do cliente
    alvo = pasta / Path(nome).name
    if not alvo.is_file():
        return None
    try:
        return alvo.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except OSError:
        return None


def contexto_documentos(caminho: str | None, limite_total: int = 18000) -> str:
    """Junta os .md mais recentes para servir de base ao plano/análise."""
    pasta = doc_dir_valido(caminho)
    if pasta is None:
        return ""
    partes, total = [], 0
    for arq in sorted(pasta.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            texto = arq.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        trecho = texto[:6000]
        if total + len(trecho) > limite_total:
            break
        partes.append(f"--- {arq.name} ---\n{trecho}")
        total += len(trecho)
    return "\n\n".join(partes)


def salvar_documento(caminho: str | None, prefixo: str, pessoa: str, quando: date,
                     texto: str) -> str | None:
    """Grava `prefixo-1-1-<slug>-<mm>-<aaaa>.md` no diretório da pessoa."""
    pasta = doc_dir_valido(caminho)
    if pasta is None:
        return None
    nome = f"{prefixo}-1-1-{slug(pessoa)}-{quando.strftime('%m-%Y')}.md"
    destino = pasta / nome
    try:
        destino.write_text(texto, encoding="utf-8")
        return str(destino)
    except OSError:
        return None


_SISTEMA_PLANO = """Você prepara um 1:1 de carreira (45 minutos), no padrão do ciclo de 1:1/PDI.
Regras: a meta é o liderado falar ~70%; a conversa é sobre desenvolvimento, não status de projeto;
feedback com fato + data + efeito; meta vaga vira meta observável com evidência.
Estrutura em markdown:
# Plano — 1:1 com {pessoa}
## Objetivo da conversa
## Antes da conversa (checklist)
## Mapa da conversa (tabela: bloco | tempo | o que fazer | pergunta que abre — 6 blocos)
## Roteiro por bloco
## Perguntas para o liderado
## Fechamento
Use SOMENTE os documentos e dados fornecidos. Não invente fatos, números ou nomes."""

_SISTEMA_ANALISE = """Você analisa um 1:1 de carreira já realizado.
Escreva em português, direto, em markdown:
# Análise — 1:1 com {pessoa}
## Resumo (até 6 linhas)
## O que funcionou
## O que ajustar
## Proporção de fala (só se a transcrição permitir estimar)
## Acordos e próximos passos
## PDI — metas e evidências
Use somente o que está na transcrição/notas e nos documentos. Não invente."""


def _user_plano(person, encontro, docs: str) -> str:
    modo = "Você conduz a conversa" if (encontro.mode or "LEAD") != "PARTICIPANT" else "Você é o entrevistado"
    return (
        f"Pessoa: {person.name} ({person.role or 'papel não informado'}).\n"
        f"Data: {encontro.date}. Papel: {modo}.\n"
        f"Notas já escritas:\n{encontro.notes or '(nenhuma)'}\n\n"
        f"Documentos de base:\n{docs or '(nenhum documento no diretório)'}\n\n"
        "Escreva o plano do 1:1."
    )


def _user_analise(person, encontro, docs: str, material: str) -> str:
    return (
        f"Pessoa: {person.name} ({person.role or 'papel não informado'}).\n"
        f"Data: {encontro.date}.\n\n"
        f"Transcrição/notas da conversa:\n{material or '(vazio)'}\n\n"
        f"Documentos de base:\n{docs or '(nenhum)'}\n\n"
        "Escreva a análise do 1:1."
    )


def gerar_plano(person, encontro, docs: str, timeout: int = 180,
                provider: dict | None = None) -> str:
    from relay.ai.llm import invoke_text

    return invoke_text(
        [("system", _SISTEMA_PLANO.format(pessoa=person.name)),
         ("user", _user_plano(person, encontro, docs))],
        temperature=0.3, timeout=timeout, provider=provider,
    ).strip()


def gerar_analise(person, encontro, docs: str, material: str, timeout: int = 240,
                  provider: dict | None = None) -> str:
    from relay.ai.llm import invoke_text

    return invoke_text(
        [("system", _SISTEMA_ANALISE.format(pessoa=person.name)),
         ("user", _user_analise(person, encontro, docs, material))],
        temperature=0.2, timeout=timeout, provider=provider,
    ).strip()


AVISO_SENSIVEL = (
    "> Conteúdo marcado como sensível: gerado localmente (heurística), "
    "sem envio à nuvem. Para usar IA, escolha um provedor local ou "
    "confirme explicitamente.\n\n"
)


def plano_heuristico(person, encontro) -> str:
    """Plano local sem IA (encontro sensível ou sem provedor)."""
    nome = getattr(person, "name", "pessoa")
    return (
        f"{AVISO_SENSIVEL}# Plano — 1:1 com {nome}\n\n"
        "## Objetivo da conversa\n"
        f"- Data: {getattr(encontro, 'date', '')}. "
        "Alinhar expectativas, reconhecer 1 ponto e combinar 1 próximo passo observável.\n\n"
        "## Antes da conversa (checklist)\n"
        "- Reler o PDI e 1 evidência recente (fato + data + efeito).\n"
        "- Enviar a pauta 24h antes e reservar 45 min sem interrupção.\n\n"
        "## Mapa da conversa\n"
        "| Bloco | Tempo | O que fazer |\n"
        "|---|---|---|\n"
        "| Abertura | 5 min | Explicar o formato e devolver a palavra |\n"
        "| Escuta | 20 min | Ouvir a autoavaliação antes de falar (meta: 70% do liderado) |\n"
        "| Feedback | 10 min | 1 fato + data + efeito e 1 reconhecimento |\n"
        "| Metas | 5 min | Converter meta vaga em meta observável com evidência |\n"
        "| Apoio | 3 min | Combinar apoio da liderança com prazo |\n"
        "| Fechamento | 2 min | Resumir acordos e confirmar o próximo encontro |\n"
    )


def analise_heuristica(person, encontro, material: str) -> str:
    """Análise local sem IA (encontro sensível ou sem provedor)."""
    nome = getattr(person, "name", "pessoa")
    trecho = " ".join((material or "").split())[:1200]
    return (
        f"{AVISO_SENSIVEL}# Análise — 1:1 com {nome}\n\n"
        "## Resumo\n"
        f"- Data: {getattr(encontro, 'date', '')}. "
        "Conversa registrada sem envio à nuvem (conteúdo sensível).\n\n"
        "## Material registrado (trecho)\n"
        f"{trecho or '(sem material)'}\n\n"
        "## Acordos e próximos passos\n"
        "- Preencher manualmente a partir das notas acima.\n"
    )


def provedor_explicito(provider_id: str | None) -> dict | None:
    """Resolve um provedor pelo id (opção explícita p/ conteúdo sensível)."""
    pid = (provider_id or "").strip()
    if not pid:
        return None
    try:
        from relay.config import list_ai_providers

        for p in list_ai_providers():
            if p.get("id") == pid:
                return p
    except Exception:  # noqa: BLE001
        return None
    return None
