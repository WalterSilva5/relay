"""Motivo obrigatório ao mover um card entre colunas.

Regra do board: nenhum card muda de coluna sem justificativa registrada — o
texto vira um comentário ``MOVE`` no card e entra no activity_log. Vale para
arrastar, para o botão "Mover →" e para o seletor de coluna do detalhe da
tarefa; não existe movimento em massa sem motivo por card.
"""
from PySide6.QtWidgets import QInputDialog

from relay.i18n import t as _t


def pedir_motivo_movimento(parent, origem: str, destino: str) -> str | None:
    """Pergunta a motivação do movimento. Retorna None se cancelar/vazio."""
    texto, ok = QInputDialog.getMultiLineText(
        parent,
        _t("Mover card"),
        _t("Motivação do movimento ({origem} → {destino}) — fica no histórico do card:").format(
            origem=origem, destino=destino
        ),
        "",
    )
    motivo = (texto or "").strip()
    if not ok or len(motivo) < 3:
        return None
    return motivo
