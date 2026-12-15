"""timeutil: convenção de tempo do modelo do dia (ADR-0003).

Banco em UTC naive; dia local via day_bounds/data_local/hoje_local.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta


def test_hoje_local_eh_o_dia_local():
    from relay.timeutil import hoje_local

    assert hoje_local() == date.today()


def test_day_bounds_cobre_o_dia_inteiro_local():
    from relay.timeutil import data_local, day_bounds, hoje_local

    hoje = hoje_local()
    inicio, fim = day_bounds(hoje)
    # naive (mesmo formato do banco)
    assert inicio.tzinfo is None and fim.tzinfo is None
    # meio-dia local cai dentro da janela e converte de volta para hoje
    meio = (inicio + (fim - inicio) / 2)
    assert data_local(meio) == hoje
    # 22h local (caso que quebrava: virava dia seguinte em UTC)
    noite = datetime.now().replace(hour=22, minute=0, second=0, microsecond=0)
    assert inicio <= noite <= fim or data_local(noite) == hoje


def test_data_local_converte_noite_para_dia_local():
    from relay.timeutil import data_local

    # 22h local cai no dia seguinte em UTC quando o fuso atrasa (ex.: BRT):
    # o dia local continua sendo o anterior, qualquer que seja o fuso.
    from datetime import timezone

    fuso = datetime.now().astimezone().tzinfo
    noite_local = datetime(2026, 12, 14, 22, 0, tzinfo=fuso)
    utc = noite_local.astimezone(timezone.utc).replace(tzinfo=None)
    assert data_local(utc) == date(2026, 12, 14)


def test_janela_relativa_nao_precisa_de_conversao():
    # janelas relativas ("há N dias") comparam UTC com UTC: sanidade do corte
    from relay.timeutil import local

    tres_dias = datetime.utcnow() - timedelta(days=3)
    assert local(tres_dias) is not None
