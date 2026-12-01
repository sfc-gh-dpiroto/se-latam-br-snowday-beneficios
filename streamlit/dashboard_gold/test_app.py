"""Testes de UI do dashboard com AppTest (sem Snowflake: a conexão é substituída)."""
import datetime as dt
from decimal import Decimal
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

SECRETS = {"connections": {"snowflake": {"account": "x", "user": "EU", "password": "x"}}}


class ConexaoFalsa:
    def __init__(self, erro=None):
        self.erro = erro

    def query(self, sql, ttl=None):
        if self.erro:
            raise Exception(self.erro)
        meses = [dt.date(2026, 10, 1), dt.date(2026, 11, 1)]
        if "DT_TENDENCIA" in sql:
            return pd.DataFrame({"MES": meses, "EMPRESA_ID": ["E001", "E001"], "GASTO": [Decimal("100.00"), Decimal("110.00")], "TRANSACOES": [5, 6]})
        if "DT_GASTO_CATEGORIA" in sql:
            return pd.DataFrame({"MES": meses, "EMPRESA_ID": ["E001", "E001"], "CATEGORIA": ["Padaria", "Padaria"], "GASTO": [Decimal("100.00"), Decimal("110.00")]})
        return pd.DataFrame({"MES": meses, "EMPRESA_ID": ["E001", "E001"], "CREDITO": [Decimal("200.00")] * 2,
                             "GASTO": [Decimal("100.00"), Decimal("110.00")], "SALDO_NAO_UTILIZADO": [Decimal("100.00"), Decimal("90.00")]})


def rodar(conexao):
    at = AppTest.from_file("app.py", default_timeout=30)
    at.secrets["connections"] = SECRETS["connections"]
    with patch("streamlit.connection", return_value=conexao):
        at.run()
    return at


def test_sem_permissao_mostra_o_passo_do_lab():
    at = rodar(ConexaoFalsa("Object 'VR_LAB.GOLD.DT_TENDENCIA_MENSAL' does not exist or not authorized."))
    assert not at.exception
    assert at.warning and "Publicar para o executivo" in at.warning[0].value


def test_kpis_com_dados():
    at = rodar(ConexaoFalsa())
    assert not at.exception
    valores = {m.label: m.value for m in at.metric}
    assert valores["Gasto no mês"] == "R$ 110,00"
    assert valores["Saldo não utilizado"] == "R$ 90,00"


def test_sem_conexao_configurada():
    at = AppTest.from_file("app.py", default_timeout=30)
    at.secrets["connections"] = {"snowflake": {"account": "x"}}
    at.run()
    assert at.error and not at.exception
