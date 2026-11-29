#!/usr/bin/env bash
# Instala o harness num repositorio consumidor. A instalacao inteira esta em `instalar.py`, ao
# lado; esta casca existe para o nome que a documentacao e o fixture usam, e para dizer o que
# fazer quando falta o `uv`.
#
# Uso: harness/instalar.sh <perfil> <caminho-do-repositorio>
#      harness/instalar.sh --do-repositorio <caminho-do-repositorio>
#      harness/instalar.sh --listar
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v uv >/dev/null 2>&1; then
  echo "instalar: uv nao esta no caminho de busca — o instalador e o portao rodam em Python." >&2
  echo "instalar: instale com 'winget install astral-sh.uv', 'brew install uv' ou o" >&2
  echo "instalar: instalador de https://docs.astral.sh/uv/, e rode de novo." >&2
  exit 1
fi

PYTHONDONTWRITEBYTECODE=1 exec uv run --no-project --quiet "$here/instalar.py" "$@"
