-- Gerador de dados sintéticos do Snowday VR (conta com a storage integration do bucket).
-- Template: {{database}}, {{integracao}} e {{bucket}} são preenchidos e validados por ingestao/ingestor.py,
-- que em seguida cria a procedure de gerar_lote.sql em {{database}}.ADMIN.
-- Grava em <bucket>/<tabela>/<AAAA-MM-DD>/<HH-MI-SS>/ (data e hora da ingestão).
-- Dados 100% sintéticos: CPF, nomes e e-mails gerados; nenhum dado real.

CREATE DATABASE IF NOT EXISTS {{database}} COMMENT = 'Snowday VR: gerador de dados sintéticos';
CREATE SCHEMA IF NOT EXISTS {{database}}.ADMIN;

CREATE STAGE IF NOT EXISTS {{database}}.ADMIN.STG_VR
  URL = '{{bucket}}'
  STORAGE_INTEGRATION = {{integracao}}
  COMMENT = 'Snowday VR: bucket de ingestão';
