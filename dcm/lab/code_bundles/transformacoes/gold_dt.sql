-- Gerado de mapa/lab-map.yml: o mesmo SQL do notebook 03, executado pelo task graph.
-- Rode com: EXECUTE IMMEDIATE FROM '<este arquivo>';

-- Gold com Dynamic Tables
-- ## Dynamic tables de relatório: tendência mensal, gasto por categoria e saldo por empresa
CREATE DYNAMIC TABLE IF NOT EXISTS VR_LAB.GOLD.DT_TENDENCIA_MENSAL
  TARGET_LAG = DOWNSTREAM
  WAREHOUSE = WH_LAB
AS
  SELECT mes, empresa_id,
         SUM(gasto)::NUMBER(18,2) AS gasto,
         SUM(transacoes) AS transacoes
    FROM VR_LAB.GOLD.GASTO_MENSAL
   GROUP BY mes, empresa_id;
CREATE DYNAMIC TABLE IF NOT EXISTS VR_LAB.GOLD.DT_GASTO_CATEGORIA
  TARGET_LAG = DOWNSTREAM
  WAREHOUSE = WH_LAB
AS
  SELECT mes, empresa_id, categoria,
         SUM(gasto)::NUMBER(18,2) AS gasto
    FROM VR_LAB.GOLD.GASTO_MENSAL
   GROUP BY mes, empresa_id, categoria;
CREATE DYNAMIC TABLE IF NOT EXISTS VR_LAB.GOLD.DT_SALDO_EMPRESA
  TARGET_LAG = DOWNSTREAM
  WAREHOUSE = WH_LAB
AS
  SELECT mes, empresa_id, credito, gasto, saldo_nao_utilizado
    FROM VR_LAB.GOLD.SALDO_MENSAL;
-- ## Atualização: as três tabelas recalculadas com o que o Spark acabou de gravar
-- Atualiza agora, com o que o Spark acabou de gravar.
ALTER DYNAMIC TABLE VR_LAB.GOLD.DT_TENDENCIA_MENSAL REFRESH;
ALTER DYNAMIC TABLE VR_LAB.GOLD.DT_GASTO_CATEGORIA REFRESH;
ALTER DYNAMIC TABLE VR_LAB.GOLD.DT_SALDO_EMPRESA REFRESH;
