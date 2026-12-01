#!/bin/bash
# Sobe o portal do professor (Next.js) em http://localhost:3001.
# O portal configura e controla o gerador de dados (ingestao/ingestor.py), que grava no bucket.
# Antes da primeira vez:
#   pip install -r ingestao/requirements.txt   (no Python de INGESTAO_PYTHON)
#   cp portal/instrutor/.env.example portal/instrutor/.env.local   e preencha
# O participante não precisa de nada disto: ele usa só mapa/index.html e os notebooks no Workspace.
# Uso: scripts/portais_local.sh [dev]   (padrão: build de produção + start)
set -eu
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
MODO="${1:-start}"
dir="$RAIZ/portal/instrutor"

if [ ! -f "$dir/.env.local" ]; then
  echo "Falta portal/instrutor/.env.local. Copie de .env.example e preencha." >&2
  exit 1
fi
[ -d "$dir/node_modules" ] || (cd "$dir" && npm install --no-audit --no-fund)
if [ "$MODO" != "dev" ]; then (cd "$dir" && npm run build >/dev/null); fi

echo "professor: http://localhost:3001"
cd "$dir" && exec npm run "$MODO"
