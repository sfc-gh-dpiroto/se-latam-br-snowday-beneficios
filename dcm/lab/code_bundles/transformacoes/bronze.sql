-- Gerado de mapa/lab-map.yml: o mesmo SQL do notebook 03, executado pelo task graph.
-- Rode com: EXECUTE IMMEDIATE FROM '<este arquivo>';

-- Bronze: carga incremental
-- Pastas novas de transações. O COPY ignora os arquivos já carregados.
COPY INTO VR_LAB.BRONZE.TRANSACOES
  FROM @VR_LAB.RAW.STG_VR/transacoes/
  PATTERN = '.*[.]parquet'
  FILE_FORMAT = (FORMAT_NAME = 'VR_LAB.RAW.FF_PARQUET')
  MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE;
