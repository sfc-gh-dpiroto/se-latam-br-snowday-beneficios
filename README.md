# Snowday VR Benefícios: lab de dados na Snowflake

Lab prático para uma pessoa, na própria conta trial. O participante monta no banco `VR_LAB` um pipeline Bronze, Silver e Gold sobre transações de vale-refeição. A silver é PySpark, a gold são Dynamic Tables, o pipeline vira um notebook agendado e orquestrado por tasks, e tudo é governado por políticas de acesso e consumido por dashboard, IA e agente.

Os dados sintéticos ficam num bucket S3 público, uma pasta por tabela, gravados pelo gerador do instrutor (`ingestao/`).

## Para o participante: nada para instalar

1. Abra `mapa/index.html` no navegador. É um arquivo só, que funciona offline. O progresso fica salvo no próprio navegador, e **Salvar progresso** leva o progresso para outra máquina.
2. No Snowsight, em **Workspaces**, crie um workspace a partir do repositório do lab e abra os notebooks `notebooks/00_conta.ipynb` a `10_agente.ipynb`, na ordem. A história: preparar a conta, ingerir, processar bronze, silver e gold, montar e agendar o pipeline, orquestrar com tasks, governar, voltar no tempo, entregar relatórios e um agente.
3. O capítulo 0 prepara a trial:
   - as roles de negócio `LAB_ANALISTA` e `LAB_DIRETOR` (o resto do lab roda como ACCOUNTADMIN);
   - o banco `VR_LAB`;
   - o Git repository do lab;
   - o stage externo sobre o bucket público do lab (`s3://se-br-oregon-snowday-680819126187-us-west-2-an/beneficios/`), sem storage integration nem credencial.

   Os dados vêm sempre do bucket S3 do lab: o gerador do instrutor grava lá, e nenhum notebook gera dados.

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

Tudo nasce de um arquivo: **`mapa/lab-map.yml`**. O build gera o mapa interativo, os diagramas e os notebooks.

```bash
.venv/bin/pip install pyyaml
.venv/bin/python scripts/build_mapa.py            # valida e gera
.venv/bin/python scripts/build_mapa.py --check-links
```

Não edite os arquivos gerados à mão (`notebooks/`, `mapa/index.html`): altere o mapa e rode o build. O build falha se algum caminho citado no mapa não existir.

## Blocos, notebooks e arquivos

<!-- blocos:inicio (gerado por scripts/build_mapa.py) -->
| Bloco | Notebook | Arquivos |
|---|---|---|
| 0. Sua conta | `notebooks/00_conta.ipynb` | — |
| 1. Ingestão | `notebooks/01_ingestao.ipynb` | — |
| 2. Bronze | `notebooks/02_bronze.ipynb` | — |
| 3a. Silver com Snowpark | `notebooks/03a_silver_snowpark.ipynb` | — |
| 3b. Silver com SQL | `notebooks/03b_silver_sql.ipynb` | — |
| 3c. Silver com Spark | `notebooks/03c_silver_spark.ipynb` | — |
| 4. Gold com Dynamic Tables | `notebooks/04_gold.ipynb` | — |
| 5. Pipeline | `notebooks/05_pipeline.ipynb` | — |
| 6. Orquestração | `notebooks/06_orquestracao.ipynb` | — |
| 7. Governança | `notebooks/07_governanca.ipynb` | — |
| 8. Time Travel e Clone | `notebooks/08_time_travel.ipynb` | — |
| 9. Relatórios | `notebooks/09_relatorios.ipynb` | — |
| 10. Agente | `notebooks/10_agente.ipynb` | — |
| 99. Resultado | `notebooks/99_resultado.ipynb` | — |
<!-- blocos:fim -->

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `mapa/` | Fonte (`lab-map.yml`), template e o mapa gerado (`index.html`, autocontido) |
| `notebooks/` | Os notebooks 00 a 10 (Workspace notebooks), um por capítulo; a silver tem três (03a, 03b e 03c) |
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

Conecta com o seu usuário da trial e permite trocar entre as roles `ACCOUNTADMIN`, `LAB_ANALISTA` e `LAB_DIRETOR`. As máscaras e a row access policy do capítulo 7 mudam o que cada uma enxerga. O mesmo painel existe como dashboard nativo do Workspace, no capítulo 9.

## Segredos

Nada sensível vai para o git: `.env.local`, `secrets.toml`, chaves (`*.p8`, `*.pem`), `ingestao/estado.json` e `ingestao/ingestor.log` estão no `.gitignore`. Os arquivos `.env.example` mostram as variáveis esperadas.
