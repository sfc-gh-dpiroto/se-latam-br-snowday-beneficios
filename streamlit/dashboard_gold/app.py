"""Dashboard da camada Gold do lab · Snowday VR Benefícios.

Lê as três Dynamic Tables da Gold com a role escolhida (ACCOUNTADMIN, analista ou diretor). A row access policy
RAP_CARTEIRA decide o que cada uma enxerga: o dashboard não filtra nada por conta própria.
Credenciais em .streamlit/secrets.toml ([connections.snowflake]), fora do git.
"""
import datetime as dt

import pandas as pd
import streamlit as st

import gold

st.set_page_config(page_title="Gold · Snowday VR", page_icon=":material/insights:", layout="wide")

cfg = dict(st.secrets.get("connections", {}).get("snowflake", {}))
if not cfg.get("account") or not cfg.get("user"):
    st.error("Configure `.streamlit/secrets.toml` com a conta e o usuário da sua trial (veja `secrets.toml.example`).",
             title="Conexão não configurada")
    st.stop()


def conexao(perfil: str):
    """Uma conexão por role: a policy é avaliada pela role da sessão, então cada perfil tem a sua."""
    role, wh = gold.PERFIS[perfil]
    base = {k: v for k, v in cfg.items() if k not in ("role", "warehouse", "database", "schema")}
    return st.connection(f"gold_{perfil.lower()}", type="snowflake", **base, role=role, warehouse=wh)


@st.cache_data(ttl=600, show_spinner=False)  # 10 minutos
def carregar(perfil: str) -> dict[str, pd.DataFrame]:
    conn = conexao(perfil)
    return {k: gold.normalizar(conn.query(sql, ttl=0)) for k, sql in gold.consultas().items()}


# ---------------------------------------------------------------- cabeçalho e perfil
st.caption("Snowday VR Benefícios · camada Gold de VR_LAB")
st.title("Gasto, categorias e saldo dos benefícios")

with st.container(horizontal=True, vertical_alignment="bottom"):
    perfil = st.segmented_control(
        "Ver como", list(gold.PERFIS), default="ACCOUNTADMIN", key="perfil", required=True,
        help="Cada perfil conecta com uma role diferente. A row access policy do capítulo 7 decide quais empresas aparecem.",
    )
    if st.button("Atualizar", icon=":material/refresh:", key="atualizar"):
        carregar.clear()

try:
    with st.spinner("Lendo a Gold no Snowflake..."):
        dados = carregar(perfil)
except Exception as e:  # noqa: BLE001 - o detalhe vai para o terminal, a tela explica o que fazer
    msg = str(e).lower()
    print("[dashboard]", perfil, e)
    if "does not exist or not authorized" in msg:
        st.warning(
            "Esta role ainda não lê as Dynamic Tables da Gold. Crie as tabelas no passo **As visões da gold** "
            "(notebook 04) e conceda o acesso no passo **Dar acesso às roles de negócio** (notebook 07).",
            title=f"Gold indisponível para o perfil {perfil.lower()}",
        )
    elif "password" in msg or "authentication" in msg or "jwt" in msg:
        st.error("O Snowflake recusou o login. Confira o usuário e a credencial em `.streamlit/secrets.toml`.", title="Falha de login")
    else:
        st.error("Não foi possível ler a Gold agora. Veja o terminal do Streamlit para o detalhe.", title="Erro ao consultar")
    st.stop()

tendencia, categoria, saldo = dados["tendencia"], dados["categoria"], dados["saldo"]
hoje = dt.date.today()
k = gold.kpis(tendencia, saldo, hoje)
if k is None:
    st.info("A Gold ainda não tem um mês fechado. Rode o pipeline do capítulo 5 e volte aqui.", title="Sem dados")
    st.stop()

role = gold.PERFIS[perfil][0]
st.caption(f"Conectado como **{role}**: {k.empresas} {'empresa visível' if k.empresas == 1 else 'empresas visíveis'}. "
           f"Último mês fechado: **{k.mes:%m/%Y}**. O mês corrente fica fora dos indicadores porque ainda está acumulando.")

# ---------------------------------------------------------------- KPIs
with st.container(horizontal=True):
    st.metric("Gasto no mês", gold.brl(k.gasto),
              delta=None if k.variacao is None else f"{k.variacao}%".replace(".", ","),
              delta_description="vs. mês anterior", border=True)
    st.metric("Transações", f"{k.transacoes:,}".replace(",", "."), border=True)
    st.metric("Crédito disponibilizado", gold.brl(k.credito), border=True)
    st.metric("Saldo não utilizado", gold.brl(k.saldo_nao_utilizado),
              delta=None if k.pct_nao_utilizado is None else f"{k.pct_nao_utilizado}% do crédito".replace(".", ","),
              delta_color="off", border=True)

# ---------------------------------------------------------------- gráficos
mensal = gold.serie_mensal(tendencia)
cats = gold.por_categoria(categoria, k.mes)
col1, col2 = st.columns([3, 2])
with col1, st.container(border=True):
    st.subheader("Gasto mensal")
    st.echarts_chart(
        {
            "tooltip": {"trigger": "axis", "valueFormatter": "R$ %,.2f"},
            "dataset": {"source": mensal},
            "xAxis": {"type": "category"},
            "yAxis": {"type": "value"},
            "dataZoom": [{"type": "inside"}],
            "series": [{"type": "line", "smooth": True, "areaStyle": {"opacity": 0.15}, "encode": {"x": "mes", "y": "gasto"}}],
        },
        alt="Gasto total por mês das empresas visíveis para este perfil",
        key="grafico_mensal",
    )
with col2, st.container(border=True):
    st.subheader(f"Por categoria em {k.mes:%m/%Y}")
    st.echarts_chart(
        {
            "tooltip": {"trigger": "axis", "valueFormatter": "R$ %,.2f"},
            "dataset": {"source": cats},
            "xAxis": {"type": "value"},
            "yAxis": {"type": "category", "inverse": True},
            "series": [{"type": "bar", "encode": {"x": "gasto", "y": "categoria"}}],
        },
        alt=f"Gasto por categoria no mês, maior em {cats['categoria'].iloc[0]}" if len(cats) else "Gasto por categoria no mês",
        key="grafico_categoria",
    )

# ---------------------------------------------------------------- saldo por empresa
with st.container(border=True):
    st.subheader(f"Saldo por empresa em {k.mes:%m/%Y}")
    st.dataframe(
        gold.saldo_por_empresa(saldo, k.mes),
        hide_index=True,
        alt="Crédito, gasto e saldo não utilizado por empresa no último mês fechado",
        column_config={
            "empresa": st.column_config.TextColumn("Empresa"),
            "credito": st.column_config.NumberColumn("Crédito", format="R$ %.2f"),
            "gasto": st.column_config.NumberColumn("Gasto", format="R$ %.2f"),
            "saldo_nao_utilizado": st.column_config.NumberColumn("Saldo não utilizado", format="R$ %.2f"),
            "pct_nao_utilizado": st.column_config.ProgressColumn("% não utilizado", format="%.1f%%", min_value=0, max_value=100),
        },
    )
