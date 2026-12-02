"""Leitura da Gold do lab e os cálculos do dashboard (sem Streamlit: testável com pytest).

Os valores chegam do Snowflake como NUMBER(18,2) -> Decimal e ficam Decimal em toda a conta dos KPIs.
A conversão para float acontece só na hora de desenhar o gráfico.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

# As Dynamic Tables do capítulo 4 ("Gold com Dynamic Tables"), no banco do lab.
GASTO = "VR_LAB.GOLD.GASTO_MENSAL"
SALDO = "VR_LAB.GOLD.SALDO_MENSAL"

# Perfil -> (role, warehouse). O ACCOUNTADMIN usa o warehouse do lab; as roles de negócio consultam no COMPUTE_WH.
PERFIS = {
    "ACCOUNTADMIN": ("ACCOUNTADMIN", "WH_LAB"),
    "Analista": ("LAB_ANALISTA", "COMPUTE_WH"),
    "Diretor": ("LAB_DIRETOR", "COMPUTE_WH"),
}

ZERO = Decimal("0.00")


def consultas() -> dict[str, str]:
    """SQL fixo: nada digitado pelo usuário entra no texto."""
    return {
        "tendencia": f"SELECT mes, empresa_id, SUM(gasto) AS gasto, SUM(transacoes) AS transacoes FROM {GASTO} GROUP BY mes, empresa_id",
        "categoria": f"SELECT mes, empresa_id, categoria, SUM(gasto) AS gasto FROM {GASTO} GROUP BY mes, empresa_id, categoria",
        "saldo": f"SELECT mes, empresa_id, credito, gasto, saldo_nao_utilizado FROM {SALDO}",
    }


def normalizar(df: pd.DataFrame) -> pd.DataFrame:
    """Colunas em minúsculas, mês como date e valores monetários como Decimal com 2 casas (nulo vira 0,00)."""
    df = df.rename(columns=str.lower).copy()
    if "mes" in df:
        df["mes"] = pd.to_datetime(df["mes"]).dt.date
    for c in ("gasto", "credito", "saldo_nao_utilizado"):
        if c in df:
            df[c] = df[c].map(lambda v: ZERO if v is None or (isinstance(v, float) and pd.isna(v)) else Decimal(str(v)).quantize(ZERO))
    if "transacoes" in df:
        df["transacoes"] = df["transacoes"].fillna(0).astype("int64")
    return df


def mes_fechado(meses: list[dt.date], hoje: dt.date) -> dt.date | None:
    """Último mês completo: o mês corrente ainda está acumulando e distorce a comparação."""
    inicio_mes_atual = hoje.replace(day=1)
    fechados = sorted(m for m in meses if m < inicio_mes_atual)
    return fechados[-1] if fechados else None


@dataclass(frozen=True)
class Kpis:
    mes: dt.date
    gasto: Decimal
    gasto_anterior: Decimal | None
    transacoes: int
    empresas: int
    credito: Decimal
    saldo_nao_utilizado: Decimal

    @property
    def variacao(self) -> Decimal | None:
        if not self.gasto_anterior:
            return None
        return ((self.gasto - self.gasto_anterior) / self.gasto_anterior * 100).quantize(Decimal("0.1"))

    @property
    def pct_nao_utilizado(self) -> Decimal | None:
        if not self.credito:
            return None
        return (self.saldo_nao_utilizado / self.credito * 100).quantize(Decimal("0.1"))


def soma(serie: pd.Series) -> Decimal:
    return sum(serie, ZERO)


def kpis(tendencia: pd.DataFrame, saldo: pd.DataFrame, hoje: dt.date) -> Kpis | None:
    mes = mes_fechado(sorted(set(tendencia["mes"])), hoje)
    if mes is None:
        return None
    anteriores = sorted(m for m in set(tendencia["mes"]) if m < mes)
    no_mes = tendencia[tendencia["mes"] == mes]
    s = saldo[saldo["mes"] == mes]
    return Kpis(
        mes=mes,
        gasto=soma(no_mes["gasto"]),
        gasto_anterior=soma(tendencia[tendencia["mes"] == anteriores[-1]]["gasto"]) if anteriores else None,
        transacoes=int(no_mes["transacoes"].sum()),
        empresas=int(no_mes["empresa_id"].nunique()),
        credito=soma(s["credito"]),
        saldo_nao_utilizado=soma(s["saldo_nao_utilizado"]),
    )


def serie_mensal(tendencia: pd.DataFrame) -> pd.DataFrame:
    """Gasto total por mês, para o gráfico (float só aqui)."""
    g = tendencia.groupby("mes", as_index=False)["gasto"].agg(soma).sort_values("mes")
    return pd.DataFrame({"mes": g["mes"].astype(str), "gasto": g["gasto"].astype(float)})


def por_categoria(categoria: pd.DataFrame, mes: dt.date) -> pd.DataFrame:
    g = categoria[categoria["mes"] == mes].groupby("categoria", as_index=False)["gasto"].agg(soma)
    g = g.sort_values("gasto", ascending=False)
    return pd.DataFrame({"categoria": g["categoria"], "gasto": g["gasto"].astype(float)})


def saldo_por_empresa(saldo: pd.DataFrame, mes: dt.date) -> pd.DataFrame:
    s = saldo[saldo["mes"] == mes].copy()
    s["pct_nao_utilizado"] = [
        float((n / c * 100).quantize(Decimal("0.1"))) if c else None for n, c in zip(s["saldo_nao_utilizado"], s["credito"])
    ]
    s = s.sort_values("saldo_nao_utilizado", ascending=False)
    return pd.DataFrame({
        "empresa": s["empresa_id"],
        "credito": s["credito"].astype(float),
        "gasto": s["gasto"].astype(float),
        "saldo_nao_utilizado": s["saldo_nao_utilizado"].astype(float),
        "pct_nao_utilizado": s["pct_nao_utilizado"],
    })


def brl(v: Decimal | float) -> str:
    """R$ 1.234.567,89 sem depender do locale da máquina."""
    s = f"{Decimal(str(v)).quantize(ZERO):,.2f}"
    return "R$ " + s.replace(",", "_").replace(".", ",").replace("_", ".")
