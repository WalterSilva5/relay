"""Conversão de timestamps do banco para data/hora local.

Convenção de tempo do Relay (ver ADR-0003 — modelo do dia):

- O banco grava `created_at`/`updated_at`/`done_at` com `datetime.utcnow()`
  (naive, em UTC). Comparar `.date()` disso com `date.today()` (local) erra o dia
  sempre que o fuso não é UTC — no Brasil, uma entrega às 22h cai no dia seguinte
  em UTC, e o relatório semanal a colocava na semana errada.
- Regra: **janela de dia local sempre via `limites_utc`/`day_bounds`** (converte
  o dia local para UTC antes de filtrar); **exibição/agrupamento por dia sempre
  via `data_local`** (converte o timestamp UTC para o dia local).
- Exceções justificadas: janelas **relativas** ("últimos N dias", "há 3+ dias")
  comparam UTC com UTC (`datetime.utcnow() - timedelta(...)`) e não precisam de
  conversão; `ai_usage.at` é gravado em **hora local naive** de propósito (a
  análise é por horário de trabalho — cadência ao longo do dia).
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone


def local(dt: datetime | None) -> datetime | None:
    """Converte um timestamp naive-UTC para datetime com fuso local."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).astimezone()
    return dt.astimezone()


def data_local(dt: datetime | None) -> date | None:
    """Data local de um timestamp gravado em UTC."""
    convertido = local(dt)
    return convertido.date() if convertido else None


def hoje_local() -> date:
    """Dia atual no fuso local (para chaves `date` e agrupamentos por dia).

    Evita `datetime.utcnow().date()`, que vira o dia seguinte após as 21h
    no Brasil.
    """
    return date.today()


def limites_utc(inicio: date, fim: date) -> tuple[datetime, datetime]:
    """Intervalo de datas locais -> timestamps naive-UTC (para filtrar no banco)."""
    fuso = datetime.now().astimezone().tzinfo
    inicio_dt = datetime.combine(inicio, time.min, tzinfo=fuso).astimezone(timezone.utc)
    fim_dt = datetime.combine(fim, time.max, tzinfo=fuso).astimezone(timezone.utc)
    return inicio_dt.replace(tzinfo=None), fim_dt.replace(tzinfo=None)


def day_bounds(dia: date) -> tuple[datetime, datetime]:
    """Janela de um dia local em timestamps naive-UTC (para filtrar no banco)."""
    return limites_utc(dia, dia)
