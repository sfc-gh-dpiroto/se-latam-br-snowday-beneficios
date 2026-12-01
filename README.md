# Snowday VR Benefícios: lab de dados na Snowflake

Lab prático para uma pessoa, na própria conta trial. O participante monta no banco `VR_LAB` um pipeline Bronze, Silver e Gold sobre transações de vale-refeição. O pipeline é orquestrado pelo Pipeline Builder, governado por políticas de acesso e consumido por dashboard, IA e agente.

Os dados sintéticos chegam a um bucket S3, gravados periodicamente pelo gerador do instrutor (`ingestao/`), em `<tabela>/<AAAA-MM-DD>/<HH-MI-SS>/`.

## Para o participante: nada para instalar

1. Abra `mapa/index.html` no navegador. É um arquivo só, que funciona offline. O progresso fica salvo no próprio navegador, e **Salvar progresso** leva o progresso para outra máquina.
2. No Snowsight, em **Workspaces**, crie um workspace a partir do repositório do lab e abra os notebooks `notebooks/00_conta.ipynb` a `06_consumo.ipynb`, na ordem.
3. O bloco 0 prepara a trial:
   - as roles de negócio `LAB_ANALISTA` e `LAB_DIRETOR` (o resto do lab roda como ACCOUNTADMIN);
   - o banco `VR_LAB`;
   - o Git repository do lab;
   - o stage externo sobre o bucket público do lab (`s3://se-br-oregon-snowday-680819126187-us-west-2-an/beneficios/`), sem storage integration nem credencial.

   Se o bucket não liberar a tempo, use o **plano B** do bloco 0: os mesmos dados gerados dentro da conta, num stage interno.

## Para o instrutor: gerador de dados e portal

O gerador roda na conta que tem a storage integration com escrita no bucket. A gravação é um `COPY INTO @stage` dentro do Snowflake, então a máquina local só precisa da conexão Snowflake, sem credencial AWS.

```bash
python3 -m venv .venv && .venv/bin/pip install -r ingestao/requirements.txt
# ingestao/config.yml (criado de config.example.yml na 1ª execução): conexão, storage integration, bucket, banco, warehouse, frequência, volumes e tabelas
.venv/bin/python ingestao/ingestor.py setup    # banco, stage sobre o bucket, procedure GERAR_LOTE e auditoria
.venv/bin/python ingestao/ingestor.py seed     # histórico: 12 meses fechados + mês corrente
.venv/bin/python ingestao/ingestor.py loop     # um lote a cada frequencia_segundos, até Ctrl+C
.venv/bin/python ingestao/ingestor.py status   # pastas gravadas por tabela e estado do loop
```

Pela tela, o portal do professor (`scripts/portais_local.sh`, http://localhost:3001, senha `PORTAL_SENHA`) edita o `config.yml` e faz setup, seed, lote avulso, iniciar e parar o loop, com log ao vivo. Veja `portal/instrutor/README.md`.

As trials leem o bucket sem integração: ele precisa liberar `s3:ListBucket` e `s3:GetObject` para leitura pública no prefixo `beneficios/`. O gerador grava nesse mesmo prefixo (ajuste `bucket` no `config.yml`).

## Build

Tudo nasce de um arquivo: **`mapa/lab-map.yml`**. O build gera o mapa interativo, os notebooks e os arquivos de cada camada do code bundle.

```bash
.venv/bin/pip install pyyaml
.venv/bin/python scripts/build_mapa.py            # valida e gera
.venv/bin/python scripts/build_mapa.py --check-links
```

Não edite os arquivos gerados à mão (`notebooks/`, `dcm/lab/code_bundles/transformacoes/`, `mapa/index.html`): altere o mapa e rode o build. O build falha se algum caminho citado no mapa não existir.

## Blocos, notebooks e arquivos

<!-- blocos:inicio (gerado por scripts/build_mapa.py) -->
| Bloco | Notebook | Arquivos |
|---|---|---|
| 0. Sua conta | `notebooks/00_conta.ipynb` | — |
| 1. Preparação | `notebooks/01_preparacao.ipynb` | `dcm/lab/manifest.yml`<br>`dcm/lab/sources/definitions/warehouse.sql`<br>`dcm/lab/sources/definitions/schemas.sql`<br>`dcm/lab/sources/definitions/bronze.sql`<br>`dcm/lab/sources/definitions/silver.sql`<br>`dcm/lab/sources/definitions/gold.sql`<br>`dcm/lab/sources/definitions/governanca.sql`<br>`dcm/lab/sources/definitions/acessos.sql`<br>`dcm/lab/sources/definitions/pipeline.yml` |
| 2. Ingestão | `notebooks/02_ingestao.ipynb` | `dcm/lab/sources/definitions/bronze.sql` |
| 3. Processamento | `notebooks/03_processamento.ipynb` | `dcm/lab/code_bundles/transformacoes/bronze.sql`<br>`dcm/lab/code_bundles/transformacoes/silver.py`<br>`dcm/lab/sources/definitions/silver.sql`<br>`dcm/lab/code_bundles/transformacoes/gold_spark.ipynb`<br>`dcm/lab/sources/definitions/gold.sql`<br>`dcm/lab/code_bundles/transformacoes/gold_dt.sql` |
| 4. Orquestração | `notebooks/04_orquestracao.ipynb` | `dcm/lab/code_bundles/transformacoes/`<br>`dcm/lab/sources/definitions/pipeline.yml` |
| 5. Governança | `notebooks/05_governanca.ipynb` | `dcm/lab/sources/definitions/governanca.sql` |
| 6. Consumo de dados | `notebooks/06_consumo.ipynb` | `streamlit/dashboard_gold/` |
<!-- blocos:fim -->

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `mapa/` | Fonte (`lab-map.yml`), template e o mapa gerado (`index.html`, autocontido) |
| `notebooks/` | Os notebooks 00 a 06 (Workspace notebooks), um por bloco |
| `dcm/lab/` | Projeto DCM do banco `VR_LAB`: warehouse, schemas, tabelas, acessos e pipeline |
| `ingestao/` | Gerador de dados: `config.yml`, `ingestor.py` e os templates SQL (`sql/`) |
| `portal/instrutor/` | Portal do professor (Next.js, local, com senha): configura e controla o gerador |
| `streamlit/dashboard_gold/` | Dashboard da camada Gold, respeitando a governança |
| `dados/docs/` | Documentos usados nos passos de IA |
| `scripts/` | Build do mapa, geração dos documentos e o atalho para subir o portal |

## Dashboard da Gold (opcional, local)

```bash
cd streamlit/dashboard_gold && pip install -r requirements.txt
streamlit run app.py
```

Conecta com o seu usuário da trial e permite trocar entre as roles `ACCOUNTADMIN`, `LAB_ANALISTA` e `LAB_DIRETOR`. As máscaras e a row access policy do bloco 5 mudam o que cada uma enxerga. O mesmo painel existe como dashboard nativo do Workspace, no bloco 6.

## Segredos

Nada sensível vai para o git: `.env.local`, `secrets.toml`, chaves (`*.p8`, `*.pem`), `ingestao/estado.json` e `ingestao/ingestor.log` estão no `.gitignore`. Os arquivos `.env.example` mostram as variáveis esperadas.
