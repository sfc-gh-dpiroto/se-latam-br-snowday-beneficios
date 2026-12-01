# Dashboard da Gold · Snowday VR

App Streamlit local que lê a camada Gold do banco do lab, `VR_LAB`. Ele mostra:

- o gasto mensal;
- o gasto por categoria;
- o saldo não utilizado por empresa.

O seletor **Ver como** troca a role da conexão:

| Perfil | Role | O que vê |
|---|---|---|
| ACCOUNTADMIN | `ACCOUNTADMIN` | Todas as empresas |
| Analista | `LAB_ANALISTA` | Só a carteira dele (`GOVERNANCA.CARTEIRA`) |
| Diretor | `LAB_DIRETOR` | Todas as empresas, sem dados pessoais |

O dashboard não filtra nada por conta própria. Quem decide as linhas é a row access policy `RAP_CARTEIRA` do bloco 5, aplicada às Dynamic Tables da Gold. Cada perfil usa uma conexão própria, porque a policy é avaliada pela role da sessão.

## Rodar

```bash
pip install -r requirements.txt
cp secrets.toml.example .streamlit/secrets.toml   # conta, usuário e senha (ou chave) da sua trial
streamlit run app.py                              # http://localhost:8503
```

## Pré-requisitos no lab

- Bloco 3, **Gold com Dynamic Tables**: cria `DT_TENDENCIA_MENSAL`, `DT_GASTO_CATEGORIA` e `DT_SALDO_EMPRESA`.
- Bloco 5, **Filtro de linhas por carteira**: aplica a `RAP_CARTEIRA`.
- Bloco 6, **Publicar para o diretor**: concede SELECT nas DTs ao analista e ao diretor. Antes disso, esses perfis mostram um aviso com o passo que falta.

## Regras de cálculo

- **Indicadores:** usam o último mês fechado. O mês corrente ainda está acumulando e distorceria a comparação.
- **Valores:** chegam como `NUMBER(18,2)` e ficam em `Decimal` em toda a conta dos indicadores. Nulo conta como 0,00 e divisão por crédito zero vira vazio. A conversão para float acontece só nos gráficos.

## Testes

```bash
pytest   # lógica (gold.py) e UI (AppTest), sem conectar ao Snowflake
```
