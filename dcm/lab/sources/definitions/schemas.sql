-- Arquitetura medalhão do seu banco, mais a camada de governança. O schema ADMIN (onde vive
-- este projeto) você cria antes, à mão.
DEFINE SCHEMA VR_LAB.BRONZE
  COMMENT = 'Dados como chegam do bucket';
DEFINE SCHEMA VR_LAB.SILVER
  COMMENT = 'Dados limpos, tipados e enriquecidos (Snowpark)';
DEFINE SCHEMA VR_LAB.GOLD
  COMMENT = 'Métricas de negócio (Spark e Dynamic Tables) para BI, IA e apps';
DEFINE SCHEMA VR_LAB.GOVERNANCA
  COMMENT = 'Tags, políticas de mascaramento e de linhas, e a carteira do analista';

-- Registro das execuções do pipeline: uma linha por execução do task graph.
DEFINE TABLE VR_LAB.ADMIN.QUALIDADE (
  execucao             STRING,
  verificado_em        TIMESTAMP_LTZ,
  linhas_silver        NUMBER,
  linhas_gold          NUMBER,
  gasto_silver         NUMBER(18, 2),
  gasto_gold           NUMBER(18, 2),
  valores_invalidos    NUMBER
) COMMENT = 'Checagem de qualidade de cada execução do pipeline';
