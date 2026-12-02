-- Procedure GERAR_LOTE do Snowday VR: grava dados sintéticos num stage, uma pasta por tabela e horário.
-- Template com {{schema}} (onde ficam a procedure e a auditoria) e {{stage}} (destino dos arquivos).
-- Usado de dois jeitos:
--   * ingestao/ingestor.py, na conta com a storage integration (stage externo sobre o bucket),
--     ou num stage interno da mesma conta quando o destino é um diretório local.
-- O lab do participante não usa esta procedure: os notebooks sempre leem o bucket.
-- Dados 100% sintéticos: CPF, nomes e e-mails gerados; nenhum dado real.

-- Registro de cada lote gravado (auditoria do loop).
CREATE TABLE IF NOT EXISTS {{schema}}.LOTES (
  ingerido_em TIMESTAMP_NTZ,
  modo        STRING,
  tabela      STRING,
  pasta       STRING,
  linhas      NUMBER
);

CREATE OR REPLACE PROCEDURE {{schema}}.GERAR_LOTE(P_TS TIMESTAMP_NTZ, P_MODO STRING, P_QTD NUMBER, P_TABELAS ARRAY)
RETURNS STRING
LANGUAGE SQL
COMMENT = 'Snowday VR: grava um lote (ou o histórico, modo seed) no bucket, uma pasta por tabela e horário de ingestão'
EXECUTE AS CALLER
AS
$$
DECLARE
  ts      TIMESTAMP_NTZ DEFAULT COALESCE(P_TS, CURRENT_TIMESTAMP()::TIMESTAMP_NTZ);
  d       DATE DEFAULT TO_DATE(ts);
  modo    STRING DEFAULT UPPER(P_MODO);
  qtd     NUMBER DEFAULT COALESCE(P_QTD, 2000);
  tabs    ARRAY DEFAULT COALESCE(P_TABELAS, ARRAY_CONSTRUCT('transacoes', 'recargas', 'eventos_app', 'reclamacoes',
                                                            'empresas', 'estabelecimentos', 'beneficiarios'));
  sufixo  STRING;
  pasta   STRING;
  prefixo STRING;
  n       NUMBER;
  resumo  STRING DEFAULT '';
  n_ev    NUMBER DEFAULT 2000;
  n_rc    NUMBER DEFAULT 20;
BEGIN
  -- No seed, eventos e reclamações crescem com as transações (600 mil: 50 mil eventos e 500 reclamações).
  IF (modo = 'SEED') THEN
    n_ev := GREATEST(1, FLOOR(qtd / 12));
    n_rc := GREATEST(1, FLOOR(qtd / 1200));
  END IF;
  IF (modo NOT IN ('SEED', 'LOTE')) THEN
    RETURN 'ERRO: modo deve ser seed ou lote.';
  END IF;
  IF (qtd < 1 OR qtd > 20000000) THEN
    RETURN 'ERRO: quantidade de transações entre 1 e 20.000.000.';
  END IF;
  sufixo := TO_VARCHAR(d, 'YYYY-MM-DD') || '/' || TO_VARCHAR(ts, 'HH24-MI-SS') || '/';
  prefixo := IFF(modo = 'SEED', 'S', 'B' || TO_VARCHAR(ts, 'YYYYMMDDHH24MISS'));

  -- Transações: no seed, 12 meses fechados + mês corrente; no lote, o dia da ingestão até o horário dela.
  IF (ARRAY_CONTAINS('transacoes'::VARIANT, :tabs)) THEN
    CREATE OR REPLACE TEMPORARY TABLE {{schema}}.TMP_TRX AS
      SELECT :prefixo || LPAD(i::STRING, 8, '0') AS transacao_id,
             'C' || LPAD(b::STRING, 5, '0') AS cartao_id,
             'B' || LPAD(b::STRING, 5, '0') AS beneficiario_id,
             'E' || LPAD((MOD(b - 1, 40) + 1)::STRING, 3, '0') AS empresa_id,
             'L' || LPAD(e::STRING, 4, '0') AS estabelecimento_id,
             ARRAY_CONSTRUCT('VR Refeição', 'VR Refeição', 'VR Alimentação', 'VR Alimentação',
                             'VR Multi', 'VR Mobilidade', 'VR Alimentação')[MOD(e, 7)]::STRING AS produto,
             -- Tipos reais no Parquet: valor NUMBER(18,2) (DECIMAL, nunca FLOAT), ts TIMESTAMP_NTZ, dt DATE.
             -- 0,2% sem valor de propósito (NULL), como chega quando a origem não informa.
             IFF(sujo <= 2, NULL, ROUND(lo + r * (hi - lo), 2))::NUMBER(18, 2) AS valor,
             ARRAY_CONSTRUCT('5812', '5814', '5411', '5462', '5912', '4121', '5499')[MOD(e, 7)]::STRING AS mcc,
             instante::TIMESTAMP_NTZ AS ts,
             TO_DATE(instante) AS dt,
             -- Onde a compra aconteceu: a cidade do estabelecimento, com até ~5 km de variação (DOUBLE).
             (ARRAY_CONSTRUCT(-23.5505, -22.9068, -19.9167, -25.4284, -30.0346, -12.9777, -8.0476, -27.5954, -16.6869, -15.7939)[MOD(e * 3, 10)]::DOUBLE
               + (UNIFORM(-500, 500, RANDOM()) / 10000)::DOUBLE)::DOUBLE AS latitude,
             (ARRAY_CONSTRUCT(-46.6333, -43.1729, -43.9345, -49.2733, -51.2177, -38.5016, -34.8770, -48.5480, -49.2648, -47.8828)[MOD(e * 3, 10)]::DOUBLE
               + (UNIFORM(-500, 500, RANDOM()) / 10000)::DOUBLE)::DOUBLE AS longitude
        FROM (
          SELECT g.*,
                 ARRAY_CONSTRUCT(18, 12, 40, 6, 15, 9, 15)[MOD(e, 7)]::NUMBER(18, 2) AS lo,
                 ARRAY_CONSTRUCT(85, 48, 250, 40, 150, 60, 120)[MOD(e, 7)]::NUMBER(18, 2) AS hi,
                 IFF(:modo = 'SEED',
                     DATEADD(second, segs, DATEADD(day, -dd, :d)::TIMESTAMP_NTZ),
                     DATEADD(second, -UNIFORM(0, 3599, RANDOM()), :ts)) AS instante
            FROM (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS i,
                         UNIFORM(1, 3000, RANDOM()) AS b,
                         UNIFORM(1, 400, RANDOM()) AS e,
                         UNIFORM(1, {{dias}}, RANDOM()) AS dd,
                         UNIFORM(25200, 79199, RANDOM()) AS segs,
                         UNIFORM(0, 10000, RANDOM()) / 10000 AS r,
                         UNIFORM(1, 1000, RANDOM()) AS sujo
                    FROM TABLE(GENERATOR(ROWCOUNT => :qtd))) g);
    IF (modo = 'SEED') THEN
      DELETE FROM {{schema}}.TMP_TRX WHERE dt < DATEADD(month, -{{meses}}, DATE_TRUNC('month', :d)) OR dt > :d;
    END IF;
    -- Duplicados de propósito: o mesmo registro reenviado pela origem.
    INSERT INTO {{schema}}.TMP_TRX SELECT * FROM {{schema}}.TMP_TRX WHERE MOD(RIGHT(transacao_id, 8)::NUMBER, 400) = 0;
    pasta := 'transacoes/' || sufixo;
    EXECUTE IMMEDIATE 'COPY INTO @{{stage}}/' || pasta || ' FROM {{schema}}.TMP_TRX FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE MAX_FILE_SIZE = 32000000';
    n := (SELECT COUNT(*) FROM {{schema}}.TMP_TRX);
    INSERT INTO {{schema}}.LOTES VALUES (:ts, :modo, 'transacoes', :pasta, :n);
    resumo := resumo || 'transacoes=' || n || ' ';
  END IF;

  -- Eventos do app em JSON: 2.000 no lote, 50.000 no seed (um ano).
  IF (ARRAY_CONTAINS('eventos_app'::VARIANT, :tabs)) THEN
    CREATE OR REPLACE TEMPORARY TABLE {{schema}}.TMP_EV AS
      SELECT OBJECT_CONSTRUCT(
               'evento_id', 'EV' || :prefixo || LPAD(i::STRING, 7, '0'),
               'tipo', ARRAY_CONSTRUCT('login', 'consulta_saldo', 'consulta_saldo', 'extrato', 'pagamento_qr', 'busca_estabelecimento')[UNIFORM(0, 5, RANDOM())]::STRING,
               'beneficiario_id', 'B' || LPAD(UNIFORM(1, 3000, RANDOM())::STRING, 5, '0'),
               'ts', TO_VARCHAR(IFF(:modo = 'SEED',
                                    DATEADD(second, UNIFORM(0, {{segundos}}, RANDOM()), DATEADD(day, -{{dias_ano}}, :d)::TIMESTAMP_NTZ),
                                    DATEADD(second, -UNIFORM(0, 3599, RANDOM()), :ts)), 'YYYY-MM-DD"T"HH24:MI:SS'),
               'dispositivo', OBJECT_CONSTRUCT('so', IFF(UNIFORM(0, 9, RANDOM()) < 6, 'Android', 'iOS'),
                                               'versao_app', '5.' || UNIFORM(0, 9, RANDOM())::STRING)) AS evento
        FROM (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS i FROM TABLE(GENERATOR(ROWCOUNT => :n_ev)))
       WHERE i <= :n_ev;
    pasta := 'eventos_app/' || sufixo;
    EXECUTE IMMEDIATE 'COPY INTO @{{stage}}/' || pasta || ' FROM {{schema}}.TMP_EV FILE_FORMAT = (TYPE = JSON)';
    n := (SELECT COUNT(*) FROM {{schema}}.TMP_EV);
    INSERT INTO {{schema}}.LOTES VALUES (:ts, :modo, 'eventos_app', :pasta, :n);
    resumo := resumo || 'eventos_app=' || n || ' ';
  END IF;

  -- Reclamações em texto livre (base das funções de IA): 500 no seed, 20 por lote.
  IF (ARRAY_CONTAINS('reclamacoes'::VARIANT, :tabs)) THEN
    CREATE OR REPLACE TEMPORARY TABLE {{schema}}.TMP_RC AS
      SELECT 'RC' || :prefixo || LPAD(i::STRING, 5, '0') AS reclamacao_id,
             'B' || LPAD((MOD(i * 37 + UNIFORM(0, 2999, RANDOM()), 3000) + 1)::STRING, 5, '0') AS beneficiario_id,
             'L' || LPAD((MOD(i * 53, 400) + 1)::STRING, 4, '0') AS estabelecimento_id,
             ARRAY_CONSTRUCT(
               'O cartão foi recusado no caixa mesmo com saldo disponível. Passei vergonha.',
               'Atendimento excelente, resolveram meu problema de bloqueio em minutos.',
               'O estabelecimento não aceita mais o VR e o app ainda mostra ele como credenciado.',
               'A recarga do mês caiu com dois dias de atraso.',
               'Gostei muito do novo extrato no app, ficou bem mais claro.',
               'Cobraram uma taxa a mais quando paguei com o VR Refeição.',
               'O app trava toda vez que tento consultar o saldo.',
               'Consegui pagar por QR code sem problema nenhum, muito prático.',
               'O restaurante disse que a maquininha não reconhece o cartão VR.',
               'Pedi a segunda via do cartão há 15 dias e ainda não chegou.',
               'O saldo do VR Alimentação sumiu depois da atualização do app.',
               'Ótima experiência, a busca de estabelecimentos próximos funciona bem.')[MOD(i * 7 + UNIFORM(0, 11, RANDOM()), 12)]::STRING AS texto,
             ARRAY_CONSTRUCT('app', 'chat', 'telefone')[MOD(i, 3)]::STRING AS canal,
             IFF(:modo = 'SEED', DATEADD(day, -MOD(i * 11, {{dias_ano}}), :d), :d) AS dt
        FROM (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS i FROM TABLE(GENERATOR(ROWCOUNT => :n_rc)))
       WHERE i <= :n_rc;
    pasta := 'reclamacoes/' || sufixo;
    EXECUTE IMMEDIATE 'COPY INTO @{{stage}}/' || pasta || ' FROM {{schema}}.TMP_RC FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE';
    n := (SELECT COUNT(*) FROM {{schema}}.TMP_RC);
    INSERT INTO {{schema}}.LOTES VALUES (:ts, :modo, 'reclamacoes', :pasta, :n);
    resumo := resumo || 'reclamacoes=' || n || ' ';
  END IF;

  IF (modo = 'LOTE') THEN
    RETURN 'OK: lote ' || TO_VARCHAR(ts, 'YYYY-MM-DD HH24:MI:SS') || ' ' || TRIM(resumo);
  END IF;

  -- ------------------------------------------------------------------ só no seed
  -- Dimensões e recargas mensais só no seed; o lote periódico traz apenas fatos novos.
  IF (ARRAY_CONTAINS('empresas'::VARIANT, :tabs)) THEN
    CREATE OR REPLACE TEMPORARY TABLE {{schema}}.TMP_EMP AS
      WITH g AS (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS i FROM TABLE(GENERATOR(ROWCOUNT => 40)))
      SELECT 'E' || LPAD(i::STRING, 3, '0') AS empresa_id,
             ARRAY_CONSTRUCT('Alfa', 'Horizonte', 'Atlântica', 'Paulista', 'Cerrado', 'Pampa', 'Litoral', 'Serra', 'Aurora', 'Vale')[MOD(i, 10)]::STRING
               || ' ' || ARRAY_CONSTRUCT('Logística', 'Tecnologia', 'Varejo', 'Saúde', 'Engenharia', 'Alimentos', 'Serviços', 'Indústria')[MOD(i * 3, 8)]::STRING
               || ' Ltda' AS razao_social,
             SUBSTR(LPAD(MOD(i * 7919 + 1048573, 99999999)::STRING, 8, '0'), 1, 2) || '.' ||
             SUBSTR(LPAD(MOD(i * 7919 + 1048573, 99999999)::STRING, 8, '0'), 3, 3) || '.' ||
             SUBSTR(LPAD(MOD(i * 7919 + 1048573, 99999999)::STRING, 8, '0'), 6, 3) || '/0001-' ||
             LPAD(MOD(i * 37, 100)::STRING, 2, '0') AS cnpj,
             ARRAY_CONSTRUCT('Logística', 'Tecnologia', 'Varejo', 'Saúde', 'Engenharia', 'Alimentos', 'Serviços', 'Indústria')[MOD(i * 3, 8)]::STRING AS segmento,
             ARRAY_CONSTRUCT('SP', 'RJ', 'MG', 'PR', 'RS', 'BA', 'PE', 'SC', 'GO', 'DF')[MOD(i * 7, 10)]::STRING AS uf,
             (50 + MOD(i * 97, 950))::NUMBER AS qtd_funcionarios
        FROM g;
    pasta := 'empresas/' || sufixo;
    EXECUTE IMMEDIATE 'COPY INTO @{{stage}}/' || pasta || ' FROM {{schema}}.TMP_EMP FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE';
    INSERT INTO {{schema}}.LOTES VALUES (:ts, :modo, 'empresas', :pasta, 40);
    resumo := resumo || 'empresas=40 ';
  END IF;

  IF (ARRAY_CONTAINS('estabelecimentos'::VARIANT, :tabs)) THEN
    CREATE OR REPLACE TEMPORARY TABLE {{schema}}.TMP_EST AS
      WITH g AS (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS i FROM TABLE(GENERATOR(ROWCOUNT => 400)))
      SELECT 'L' || LPAD(i::STRING, 4, '0') AS estabelecimento_id,
             ARRAY_CONSTRUCT(
               ARRAY_CONSTRUCT('Restaurante', 'Cantina', 'Bistrô'),
               ARRAY_CONSTRUCT('Lanchonete', 'Burger', 'Pastelaria'),
               ARRAY_CONSTRUCT('Supermercado', 'Atacadão', 'Mercado'),
               ARRAY_CONSTRUCT('Padaria', 'Panificadora', 'Confeitaria'),
               ARRAY_CONSTRUCT('Drogaria', 'Farmácia', 'Drogasil'),
               ARRAY_CONSTRUCT('Táxi', 'Transporte', 'Mobilidade'),
               ARRAY_CONSTRUCT('Mercearia', 'Hortifrúti', 'Empório'))[MOD(i, 7)][MOD(i, 3)]::STRING
               || ' ' || ARRAY_CONSTRUCT('Bom Sabor', 'Central', 'da Praça', 'São Jorge', 'Primavera', 'do Bairro', 'Estrela', 'Boa Vista', 'Real', 'Popular')[MOD(i * 7, 10)]::STRING
               AS nome_fantasia,
             ARRAY_CONSTRUCT('5812', '5814', '5411', '5462', '5912', '4121', '5499')[MOD(i, 7)]::STRING AS mcc,
             ARRAY_CONSTRUCT('São Paulo', 'Rio de Janeiro', 'Belo Horizonte', 'Curitiba', 'Porto Alegre', 'Salvador', 'Recife', 'Florianópolis', 'Goiânia', 'Brasília')[MOD(i * 3, 10)]::STRING AS cidade,
             ARRAY_CONSTRUCT('SP', 'RJ', 'MG', 'PR', 'RS', 'BA', 'PE', 'SC', 'GO', 'DF')[MOD(i * 3, 10)]::STRING AS uf
        FROM g;
    pasta := 'estabelecimentos/' || sufixo;
    EXECUTE IMMEDIATE 'COPY INTO @{{stage}}/' || pasta || ' FROM {{schema}}.TMP_EST FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE';
    INSERT INTO {{schema}}.LOTES VALUES (:ts, :modo, 'estabelecimentos', :pasta, 400);
    resumo := resumo || 'estabelecimentos=400 ';
  END IF;

  IF (ARRAY_CONTAINS('beneficiarios'::VARIANT, :tabs)) THEN
    CREATE OR REPLACE TEMPORARY TABLE {{schema}}.TMP_BEN AS
      WITH g AS (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS b FROM TABLE(GENERATOR(ROWCOUNT => 3000))),
      n AS (
        SELECT b,
               ARRAY_CONSTRUCT('Ana', 'Bruno', 'Carla', 'Diego', 'Elisa', 'Fábio', 'Gabriela', 'Heitor', 'Isabela', 'João',
                               'Karina', 'Lucas', 'Mariana', 'Nicolas', 'Olívia', 'Paulo', 'Rafaela', 'Samuel', 'Tânia', 'Vítor',
                               'Juliana', 'Marcos', 'Patrícia', 'Rodrigo', 'Beatriz', 'Felipe', 'Larissa', 'Thiago', 'Camila', 'André')[MOD(b * 7, 30)]::STRING AS nome1,
               ARRAY_CONSTRUCT('Silva', 'Santos', 'Oliveira', 'Souza', 'Rodrigues', 'Ferreira', 'Alves', 'Pereira', 'Lima', 'Gomes',
                               'Costa', 'Ribeiro', 'Martins', 'Carvalho', 'Almeida', 'Lopes', 'Soares', 'Fernandes', 'Vieira', 'Barbosa',
                               'Rocha', 'Dias', 'Nascimento', 'Andrade', 'Moreira', 'Nunes', 'Marques', 'Machado', 'Mendes', 'Freitas')[MOD(b * 13, 30)]::STRING AS sobrenome1,
               ARRAY_CONSTRUCT('Silva', 'Santos', 'Oliveira', 'Souza', 'Rodrigues', 'Ferreira', 'Alves', 'Pereira', 'Lima', 'Gomes',
                               'Costa', 'Ribeiro', 'Martins', 'Carvalho', 'Almeida', 'Lopes', 'Soares', 'Fernandes', 'Vieira', 'Barbosa',
                               'Rocha', 'Dias', 'Nascimento', 'Andrade', 'Moreira', 'Nunes', 'Marques', 'Machado', 'Mendes', 'Freitas')[MOD(b * 17 + 5, 30)]::STRING AS sobrenome2,
               LPAD(MOD(b * 7919 + 104729, 999999999)::STRING, 9, '0') AS base_cpf
          FROM g)
      SELECT 'B' || LPAD(b::STRING, 5, '0') AS beneficiario_id,
             'E' || LPAD((MOD(b - 1, 40) + 1)::STRING, 3, '0') AS empresa_id,
             'C' || LPAD(b::STRING, 5, '0') AS cartao_id,
             nome1 || ' ' || sobrenome1 || ' ' || sobrenome2 AS nome,
             SUBSTR(base_cpf, 1, 3) || '.' || SUBSTR(base_cpf, 4, 3) || '.' || SUBSTR(base_cpf, 7, 3) || '-' ||
               LPAD(MOD(b * 97, 100)::STRING, 2, '0') AS cpf,
             TRANSLATE(LOWER(nome1 || '.' || sobrenome1), 'áàâãéêíóôõúç', 'aaaaeeiooouc') || b::STRING || '@email.com' AS email,
             DATEADD(day, -(8000 + MOD(b * 131, 12000)), :d) AS dt_nascimento,
             ARRAY_CONSTRUCT('SP', 'RJ', 'MG', 'PR', 'RS', 'BA', 'PE', 'SC', 'GO', 'DF')[MOD(b * 3, 10)]::STRING AS uf
        FROM n;
    pasta := 'beneficiarios/' || sufixo;
    EXECUTE IMMEDIATE 'COPY INTO @{{stage}}/' || pasta || ' FROM {{schema}}.TMP_BEN FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE';
    INSERT INTO {{schema}}.LOTES VALUES (:ts, :modo, 'beneficiarios', :pasta, 3000);
    resumo := resumo || 'beneficiarios=3000 ';
  END IF;

  -- Recargas mensais de crédito por beneficiário e produto (NUMBER(18,2)).
  IF (ARRAY_CONTAINS('recargas'::VARIANT, :tabs)) THEN
    CREATE OR REPLACE TEMPORARY TABLE {{schema}}.TMP_REC AS
      WITH meses AS (
        SELECT DATEADD(month, ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1, DATEADD(month, -{{meses}}, DATE_TRUNC('month', :d))) AS dt
          FROM TABLE(GENERATOR(ROWCOUNT => {{meses}} + 1))),
      benef AS (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS b FROM TABLE(GENERATOR(ROWCOUNT => 3000))),
      produtos AS (SELECT column1 AS produto, column2 AS base, column3 AS faixa
                     FROM VALUES ('VR Refeição', 550, 350), ('VR Alimentação', 280, 220))
      SELECT 'R' || TO_CHAR(m.dt, 'YYYYMM') || LPAD(b.b::STRING, 5, '0') || IFF(p.produto = 'VR Refeição', '1', '2') AS recarga_id,
             'E' || LPAD((MOD(b.b - 1, 40) + 1)::STRING, 3, '0') AS empresa_id,
             'B' || LPAD(b.b::STRING, 5, '0') AS beneficiario_id,
             p.produto,
             (p.base + MOD(b.b * 31, p.faixa))::NUMBER(18, 2) AS valor,
             m.dt
        FROM meses m CROSS JOIN benef b CROSS JOIN produtos p
       WHERE m.dt <= :d;
    pasta := 'recargas/' || sufixo;
    EXECUTE IMMEDIATE 'COPY INTO @{{stage}}/' || pasta || ' FROM {{schema}}.TMP_REC FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE MAX_FILE_SIZE = 32000000';
    n := (SELECT COUNT(*) FROM {{schema}}.TMP_REC);
    INSERT INTO {{schema}}.LOTES VALUES (:ts, :modo, 'recargas', :pasta, :n);
    resumo := resumo || 'recargas=' || n || ' ';
  END IF;

  RETURN 'OK: seed ' || TO_VARCHAR(ts, 'YYYY-MM-DD HH24:MI:SS') || ' ' || TRIM(resumo);
END;
$$;
