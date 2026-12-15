"""Contexto canônico da gravação (P2).

Fonte única da verdade para "de que é esta gravação":

- ``context`` ∈ {"none", "project", "person"} — campo canônico.
- ``project_id`` / ``person_id`` — onde o vínculo vive no banco.
- ``kind`` ∈ {"meeting", "study", "one_on_one"} — *o que* foi gravado
  (reunião/estudo/1:1). Mantido por compatibilidade; "one_on_one" implica
  contexto de pessoa.
- ``contextMode`` ∈ {"workshop", "project", "one_on_one"} — alias legado da
  API/UI para o contexto (workshop = sem vínculo). Mantido como alias de
  leitura/escrita; não é armazenado.

Regra de derivação (ordem de precedência): person_id > project_id > none.
``kind="one_on_one"`` sem person_id é normalizado para "meeting" na leitura.
"""
from __future__ import annotations

CONTEXTS = ("none", "project", "person")
KINDS = ("meeting", "study", "one_on_one")
CONTEXT_MODES = ("workshop", "project", "one_on_one")


def normalize_kind(kind: str | None) -> str:
    k = (kind or "meeting").strip().lower()
    return k if k in KINDS else "meeting"


def resolve_context(*, project_id=None, person_id=None,
                    kind: str | None = None,
                    context: str | None = None,
                    context_mode: str | None = None) -> str:
    """Devolve o contexto canônico ("none"|"project"|"person").

    Aceita os aliases legados: ``context_mode`` ("workshop"|"project"|
    "one_on_one") e ``kind="one_on_one"``. IDs vencem aliases explícitos.
    """
    if person_id:
        return "person"
    if project_id:
        return "project"
    c = (context or "").strip().lower()
    if c in CONTEXTS:
        return c
    m = (context_mode or "").strip().lower()
    if m == "one_on_one":
        return "person"
    if m == "project":
        return "project"
    if m == "workshop":
        return "none"
    if normalize_kind(kind) == "one_on_one":
        return "person"
    return "none"


def context_mode_of(*, project_id=None, person_id=None,
                    kind: str | None = None,
                    context: str | None = None) -> str:
    """Alias legado para a UI: "one_on_one"|"project"|"workshop"."""
    ctx = resolve_context(project_id=project_id, person_id=person_id,
                          kind=kind, context=context)
    return {"person": "one_on_one", "project": "project"}.get(ctx, "workshop")


def apply_context(rec, *, context=None, project_id=None, person_id=None,
                  context_mode: str | None = None,
                  kind: str | None = None) -> None:
    """Aplica o contexto unificado num objeto Recording (sem commit).

    Aceita o campo canônico ``context`` e todos os aliases legados
    (``project_id``/``person_id``/``context_mode``/``kind``). Quando ``context``
    (ou ``context_mode``) é dado sem IDs, limpa o vínculo oposto para não
    deixar a gravação em estado ambíguo (ex.: trocar para "none" zera ambos).
    """
    ctx_explicit = None
    if context is not None or context_mode is not None:
        # Alias explícito vence o estado atual; IDs passados como argumento
        # vencem o alias (tratados abaixo). Sem IDs no argumento, o alias
        # decide e limpa o lado oposto (ex.: "none" zera ambos).
        ctx_explicit = resolve_context(
            context=context, context_mode=context_mode,
            kind=kind if kind is not None else getattr(rec, "kind", None))
        if project_id is None and person_id is None:
            if ctx_explicit == "none":
                rec.project_id = None
                rec.person_id = None
            elif ctx_explicit == "project":
                rec.person_id = None
            elif ctx_explicit == "person":
                rec.project_id = None
    if project_id is not None:
        rec.project_id = project_id
        if project_id:
            rec.person_id = None
    if person_id is not None:
        rec.person_id = person_id
        if person_id:
            rec.project_id = None
    if kind is not None:
        rec.kind = normalize_kind(kind)
    # kind="one_on_one" implica pessoa; sem person_id, vira meeting.
    if normalize_kind(getattr(rec, "kind", None)) == "one_on_one" \
            and not getattr(rec, "person_id", None):
        rec.kind = "meeting"
