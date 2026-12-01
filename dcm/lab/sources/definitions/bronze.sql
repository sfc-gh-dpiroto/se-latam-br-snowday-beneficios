-- Camada bronze: as dimensões e os eventos, com o schema declarado.
-- A tabela de transações não está aqui: no lab você a cria com INFER_SCHEMA, a partir dos próprios arquivos.

DEFINE TABLE VR_LAB.BRONZE.EMPRESAS (
  empresa_id       STRING,
  razao_social     STRING,
  cnpj             STRING,
  segmento         STRING,
  uf               STRING,
  qtd_funcionarios NUMBER
) COMMENT = 'Empresas clientes da VR';

DEFINE TABLE VR_LAB.BRONZE.ESTABELECIMENTOS (
  estabelecimento_id STRING,
  nome_fantasia      STRING,
  mcc                STRING,
  cidade             STRING,
  uf                 STRING
) COMMENT = 'Rede credenciada';

DEFINE TABLE VR_LAB.BRONZE.BENEFICIARIOS (
  beneficiario_id STRING,
  empresa_id      STRING,
  cartao_id       STRING,
  nome            STRING,
  cpf             STRING,
  email           STRING,
  dt_nascimento   DATE,
  uf              STRING
) COMMENT = 'Beneficiários (contém PII)';

DEFINE TABLE VR_LAB.BRONZE.RECARGAS (
  recarga_id      STRING,
  empresa_id      STRING,
  beneficiario_id STRING,
  produto         STRING,
  valor           NUMBER(18, 2),
  dt              DATE
) COMMENT = 'Créditos mensais depositados por produto';

DEFINE TABLE VR_LAB.BRONZE.RECLAMACOES (
  reclamacao_id      STRING,
  beneficiario_id    STRING,
  estabelecimento_id STRING,
  texto              STRING,
  canal              STRING,
  dt                 DATE
) COMMENT = 'Reclamações registradas no app, chat e telefone';

DEFINE TABLE VR_LAB.BRONZE.EVENTOS_APP (
  payload      VARIANT,
  arquivo      STRING,
  carregado_em TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Eventos do app VR em JSON';
