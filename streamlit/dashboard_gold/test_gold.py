"""Testes da lógica do dashboard (sem Snowflake). Rode: pytest streamlit/dashboard_gold"""
import datetime as dt
from decimal import Decimal

import pandas as pd
import pytest

import gold


def tendencia():
    return gold.normalizar(pd.DataFrame({
        "MES": ["2026-10-01", "2026-10-01", "2026-11-01", "2026-11-01", "2026-12-01"],
        "EMPRESA_ID": ["E001", "E002", "E001", "E002", "E001"],
        "GASTO": [Decimal("100.10"), Decimal("200.20"), Decimal("150.15"), None, Decimal("5.00")],
        "TRANSACOES": [10, 20, 15, 0, 1],
    }))


def saldo():
    return gold.normalizar(pd.DataFrame({
        "MES": ["2026-11-01", "2026-11-01"],
        "EMPRESA_ID": ["E001", "E002"],
        "CREDITO": [Decimal("1000.00"), Decimal("0")],
        "GASTO": [Decimal("150.15"), Decimal("0")],
        "SALDO_NAO_UTILIZADO": [Decimal("849.85"), Decimal("0")],
    }))


def test_mes_corrente_fica_de_fora():
    assert gold.mes_fechado([dt.date(2026, 11, 1), dt.date(2026, 12, 1)], dt.date(2026, 12, 15)) == dt.date(2026, 11, 1)
    assert gold.mes_fechado([dt.date(2026, 12, 1)], dt.date(2026, 12, 15)) is None


def test_kpis_em_decimal_e_nulo_como_zero():
    k = gold.kpis(tendencia(), saldo(), dt.date(2026, 12, 15))
    assert k.mes == dt.date(2026, 11, 1)
    assert k.gasto == Decimal("150.15") and isinstance(k.gasto, Decimal)  # GASTO nulo da E002 conta como 0,00
    assert k.gasto_anterior == Decimal("300.30")
    assert k.variacao == Decimal("-50.0")
    assert k.pct_nao_utilizado == Decimal("85.0")


def test_divisao_por_zero_nao_quebra():
    df = gold.saldo_por_empresa(saldo(), dt.date(2026, 11, 1))
    assert df.loc[df["empresa"] == "E002", "pct_nao_utilizado"].isna().all()


def test_consultas_no_banco_do_lab():
    assert all(" FROM VR_LAB.GOLD.DT_" in sql for sql in gold.consultas().values())


def test_brl():
    assert gold.brl(Decimal("1234567.891")) == "R$ 1.234.567,89"
