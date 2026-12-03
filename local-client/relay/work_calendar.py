"""Calendário de dias úteis por workspace: grade mensal, feriados e ritmo.

Dias úteis = segunda a sexta, menos os feriados cadastrados no workspace.
Tudo aqui é data pura (sem timezone): os registros de tempo usam a data de
`created_at`, e o "hoje" é a data local do servidor.
"""
from __future__ import annotations

import calendar as _calendar
from datetime import date as _date


def month_days(year: int, month: int) -> list[_date]:
    """Todos os dias do mês (valida ano/mês, levanta ValueError se inválido)."""
    if not (1 <= month <= 12 and 1970 <= year <= 2100):
        raise ValueError("mês inválido (use AAAA-MM)")
    _, ndays = _calendar.monthrange(year, month)
    return [_date(year, month, d) for d in range(1, ndays + 1)]


def is_business_day(day: _date, holidays: set[str]) -> bool:
    """Dia útil = seg–sex e fora da lista de feriados (AAAA-MM-DD)."""
    return day.weekday() < 5 and day.isoformat() not in holidays


def business_days(year: int, month: int, holidays: set[str]) -> list[str]:
    """Dias úteis do mês em AAAA-MM-DD (feriado no fim de semana não desconta duas vezes)."""
    return [d.isoformat() for d in month_days(year, month) if is_business_day(d, holidays)]


def split_business_days(days: list[str], today_iso: str) -> tuple[list[str], list[str]]:
    """Separa (decorridos, restantes) em relação a hoje; passado/futuro caem num lado só."""
    past = [d for d in days if d < today_iso]
    rest = [d for d in days if d >= today_iso]
    return past, rest
