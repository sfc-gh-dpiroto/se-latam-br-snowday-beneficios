-- Camada silver, escrita pelo Snowpark (code_bundles/transformacoes/silver.py).
-- O schema é declarado aqui, com dinheiro em NUMBER(18,2). O Snowpark faz TRUNCATE + append,
-- então a tabela nunca é recriada: grants e políticas continuam aplicados.

DEFINE TABLE VR_LAB.SILVER.TRANSACOES (
  transacao_id        STRING,
  cartao_id           STRING,
  beneficiario_id     STRING,
  empresa_id          STRING,
  estabelecimento_id  STRING,
  produto             STRING,
  valor               NUMBER(18, 2),
  mcc                 STRING,
  ts                  TIMESTAMP_NTZ,
  dt                  DATE,
  latitude            DOUBLE,
  longitude           DOUBLE
) COMMENT = 'Transações limpas: valor presente e positivo, sem duplicados';

DEFINE TABLE VR_LAB.SILVER.TRANSACOES_ENRIQ (
  transacao_id        STRING,
  cartao_id           STRING,
  beneficiario_id     STRING,
  empresa_id          STRING,
  estabelecimento_id  STRING,
  produto             STRING,
  valor               NUMBER(18, 2),
  mcc                 STRING,
  ts                  TIMESTAMP_NTZ,
  dt                  DATE,
  latitude            DOUBLE,
  longitude           DOUBLE,
  nome_fantasia       STRING,
  cidade              STRING,
  uf                  STRING,
  categoria           STRING,
  gasto_acumulado_mes NUMBER(18, 2)
) COMMENT = 'Transações com estabelecimento, categoria e gasto acumulado no mês';
