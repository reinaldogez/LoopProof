#!/usr/bin/env bash
# Atravessa cada ramo de decisao do harness no repositorio de prova, sob os perfis Spec Kit.
#
# Uso: fixture/verificar.sh [perfil] [destino] [opcoes do pytest...]
#      sem perfil (ou com ""), os dois — speckit e speckit-sem-testes. O destino e onde cada
#      processo materializa as proprias copias; sem ele, uma pasta temporaria. O que vem depois
#      vai para o pytest: `-k limite` roda so os cenarios com "limite" no nome, `-x` para no
#      primeiro que falha. VERIFICAR_SEQUENCIAL=1 roda tudo num processo so, como quando se
#      depura um cenario.
#
# A travessia em si mora em `travessia/`, um teste do pytest por cenario: o que ela prova e o
# que ela nao prova esta escrito em `travessia/apoio.py`. Este script so a chama, porque o
# caminho e as opcoes de sempre ficam aqui e nao na memoria de quem roda.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

perfil="${1:-}"
destino="${2:-${TMPDIR:-/tmp}/prova-verificacao}"
shift $(( $# < 2 ? $# : 2 ))

# A travessia e os scripts que ela dirige chamam Python pelo `uv`. Sem ele nada roda, e seguir
# faria cada cenario falhar por um motivo que nao e do harness.
if ! command -v uv >/dev/null 2>&1; then
  echo "verificar: uv nao esta no caminho de busca — a travessia roda em Python por ele." >&2
  echo "verificar: instale com 'winget install astral-sh.uv', 'brew install uv' ou o" >&2
  echo "verificar: instalador de https://docs.astral.sh/uv/ e rode de novo." >&2
  exit 1
fi

# No Windows o Python recebe os caminhos no formato do sistema, e o `bash` que ele chama tem de
# ser este, e nao o atalho do sistema que abre outro ambiente.
nativo() { if command -v cygpath >/dev/null 2>&1; then cygpath -w "$1"; else printf '%s' "$1"; fi; }
export TRAVESSIA_BASH="$(nativo "$BASH")"

opcoes=(-n auto --dist loadgroup)
[ -n "${VERIFICAR_SEQUENCIAL:-}" ] && opcoes=(-n 0)
[ -n "$perfil" ] && opcoes+=(--perfil "$perfil")

# Um processo por nucleo fisico: o `-n auto` do pytest-xdist so conta nucleos fisicos com o
# `psutil` presente, e com um processo por nucleo logico os cenarios disputam a maquina e a
# travessia demora mais. O pytest 9 quebrou o agrupamento do pytest-xdist 3.8: os cenarios com o
# `dotnet` de verdade deixam de cair no mesmo processo e disputam a maquina do mesmo jeito.
exec uv run --no-project --quiet --with "pytest<9" --with pytest-xdist --with psutil \
  pytest -p no:cacheprovider -q "${opcoes[@]}" "$(nativo "$here/travessia")" \
  --destino "$(nativo "$destino")" "$@"
