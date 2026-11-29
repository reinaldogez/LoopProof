#!/usr/bin/env bash
# Stop — casca do portao de fim de turno. A decisao inteira esta em `portao.py`, ao lado.
#
# A casca existe para o caso em que o Python nao pode rodar: sem o `uv` no caminho de busca, o
# portao nao tem como verificar nada, e o que segue e um laco que commita sozinho. Com marcador
# de turno ou de codigo, ela retem; sem nenhum, o turno nao tocou codigo nem fila e ela sai em
# silencio. A reverificacao sem `uv` tem o mesmo teto da reverificacao com ele, contado pelo
# mesmo arquivo, para que a sessao nao fique presa num turno que ninguem consegue fechar.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v uv >/dev/null 2>&1; then
  [ -f "$here/.turn-task" ] || [ -f "$here/.build-pending" ] || exit 0
  # shellcheck source=lib-profile.sh
  . "$here/lib-profile.sh"
  carrega_perfil "$here" >/dev/null 2>&1 || true
  vezes="$(cat "$here/.stop-reentradas" 2>/dev/null || echo 0)"
  vezes=$((vezes + 1))
  printf '%s' "$vezes" > "$here/.stop-reentradas"
  if [ "$vezes" -gt "${PERFIL_REENTRADA_TETO:-6}" ]; then
    echo "build-gate: ${vezes} paradas sem uv — teto atingido, liberando sem commit." >&2
    rm -f "$here/.stop-reentradas"
    exit 0
  fi
  echo "build-gate: uv nao esta no caminho de busca — o portao roda em Python e nao pode verificar nada." >&2
  echo "build-gate: turno retido; isto e dependencia de ambiente, nao correcao de codigo." >&2
  echo "build-gate: instale com 'winget install astral-sh.uv', 'brew install uv' ou o" >&2
  echo "build-gate: instalador de https://docs.astral.sh/uv/." >&2
  exit 2
fi

# Sem bytecode gravado: ao lado dos ganchos ele seria arquivo novo na instalacao, que a
# conferencia de integridade acusaria a cada rodada.
PYTHONDONTWRITEBYTECODE=1 exec uv run --no-project --quiet "$here/portao.py" --ganchos "$here"
