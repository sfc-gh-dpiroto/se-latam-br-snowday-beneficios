-- Seu warehouse: sempre X-Small e com um único cluster.
-- O tamanho é fixo aqui de propósito: se alguém aumentar o warehouse, o próximo DEPLOY volta para XS.
DEFINE WAREHOUSE WH_LAB
  WITH WAREHOUSE_SIZE = 'XSMALL'
       AUTO_SUSPEND = 60
       AUTO_RESUME = TRUE
       INITIALLY_SUSPENDED = TRUE
       COMMENT = 'Snowday VR: warehouse do lab (X-Small)';
