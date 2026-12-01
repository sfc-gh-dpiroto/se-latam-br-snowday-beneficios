-- Camada gold.
-- Estas duas tabelas são escritas pelo Spark (code_bundles/transformacoes/gold_spark.ipynb), com TRUNCATE + append.
-- As Dynamic Tables de relatório, que leem estas tabelas, nascem em code_bundles/transformacoes/gold_dt.sql.

DEFINE TABLE VR_LAB.GOLD.GASTO_MENSAL (
  empresa_id   STRING,
  categoria    STRING,
  mes          DATE,
  gasto        NUMBER(18, 2),
  transacoes   NUMBER,
  ticket_medio NUMBER(18, 2)
) COMMENT = 'Gasto por empresa, categoria e mês (Spark)';

DEFINE TABLE VR_LAB.GOLD.SALDO_MENSAL (
  empresa_id          STRING,
  mes                 DATE,
  credito             NUMBER(18, 2),
  gasto               NUMBER(18, 2),
  saldo_nao_utilizado NUMBER(18, 2)
) COMMENT = 'Crédito recebido, gasto e saldo não utilizado por empresa e mês (Spark)';
