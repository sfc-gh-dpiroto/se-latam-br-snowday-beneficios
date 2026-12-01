# Portal do professor · Snowday VR

Aplicação Next.js local, em http://localhost:3001, protegida por senha. Ela configura e controla o gerador de dados sintéticos (`ingestao/`), que grava no bucket do lab em `<tabela>/<AAAA-MM-DD>/<HH-MI-SS>/`.

O portal não conecta ao Snowflake. Ele edita `ingestao/config.yml` e chama `ingestao/ingestor.py` com argumentos fixos, sem shell. A gravação no bucket acontece dentro do Snowflake, pela storage integration.

## Rodar

```bash
pip install -r ../../ingestao/requirements.txt   # no Python que vai rodar o ingestor
cp .env.example .env.local                       # PORTAL_SENHA, PORTAL_SEGREDO, INGESTAO_PYTHON
npm install
npm run dev                                      # ou: npm run build && npm start
```

## Tela

- **Ações:**
  - **Setup** cria o banco do gerador, o stage sobre o bucket e a procedure `GERAR_LOTE`;
  - **Seed** grava o histórico: 12 meses fechados e o mês corrente;
  - **Um lote agora** grava um lote avulso;
  - **Iniciar** e **Parar** controlam o loop.
- **Loop:**
  - roda em segundo plano, independente do portal;
  - grava `ingestao/estado.json` e `ingestao/ingestor.log`;
  - Parar encerra depois do lote em andamento;
  - a frequência nova vale já no ciclo seguinte.
- **Configuração:** destino (**Snowflake → bucket S3** ou **Snowflake → diretório local**), conexão, storage integration, bucket, diretório local, banco, warehouse, frequência, limite de lotes, volume e tabelas de cada modo. A validação é a do próprio ingestor, e um valor inválido não é gravado.
- **Diretório local:** **Procurar...** abre um navegador de pastas (só subpastas, sempre dentro do seu home), com **Criar pasta** e **Usar esta pasta**. No modo local, a mesma `GERAR_LOTE` grava num stage interno (`VR_GERADOR.LOCAL.STG_LOCAL`) e o ingestor baixa cada lote com `GET`, na estrutura `<tabela>/<AAAA-MM-DD>/<HH-MI-SS>/`, e limpa o stage.

## Segurança

- A senha (`PORTAL_SENHA`, definida por você no `.env.local`) gera um cookie httpOnly assinado com HMAC (`PORTAL_SEGREDO`), válido por 12 horas.
- Nenhuma credencial Snowflake passa pelo portal. O ingestor usa a conexão nomeada de `~/.snowflake/connections.toml`.
