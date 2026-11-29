#!/usr/bin/env bash
# Varre o HEAD de um repositorio com o harness instalado, antes da primeira rodada.
#
# Uso: harness/verificar-nao-vazamento.sh <caminho-do-repositorio>
#
# Duas perguntas, com pesos diferentes.
#
# Arquivo de planejamento rastreado, quando o perfil liga a regra de nao-vazamento. Essa
# varredura cobre o repositorio inteiro, nao o diff preparado: uma violacao que ja esta no HEAD
# reprova TODO commit, para sempre, contando uma tentativa a cada volta — tres voltas bloqueiam
# uma tarefa correta, e a causa nao esta no diff dela. Se acusar, o saneamento e tarefa propria,
# anterior a fila, com sessao propria; nunca de brinde dentro de outra tarefa, que e exatamente
# o que o eixo de escopo do revisor reprova. Com a regra desligada — todo consumidor Spec Kit,
# que versiona o planejamento — nao ha o que varrer.
#
# Comentario que cita procedencia de planejamento. O portao so le as linhas que o turno
# acrescenta, entao o que ja esta no HEAD nao trava rodada nenhuma; o achado aqui e
# informativo. Mas o invariante vale para o repositorio, e o comentario antigo e o modelo que
# o agente imita ao escrever o proximo.
#
# As duas regras estao em Python e sao lidas pelo `uv`; sem ele nada e conferido, e o script
# diz isso em vez de aprovar o HEAD.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
destino="${1:-.}"
if [ ! -d "$destino/.git" ]; then
  echo "verificar: $destino nao e a raiz de um repositorio git." >&2
  exit 1
fi
cd "$destino" || exit 1
destino="$(pwd)"

perfil="$destino/.claude/harness/perfil.sh"
if [ ! -f "$perfil" ]; then
  echo "verificar: nenhum perfil instalado em $destino — instale o harness antes." >&2
  exit 1
fi
if ! command -v uv >/dev/null 2>&1; then
  echo "verificar: uv nao esta no caminho de busca — nada foi conferido." >&2
  echo "verificar: instale com 'winget install astral-sh.uv', 'brew install uv' ou o" >&2
  echo "verificar: instalador de https://docs.astral.sh/uv/." >&2
  exit 1
fi

python_do_harness() { PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$@"; }

falhou=0

echo "== arquivo de planejamento rastreado (nao-vazamento) =="
ligada="$(
  # shellcheck source=/dev/null
  . "$perfil" >/dev/null 2>&1
  printf '%s' "${PERFIL_NAO_VAZAMENTO:-0}"
)"
if [ "$ligada" != "1" ]; then
  echo "  desligada no perfil: o planejamento e versionado."
elif python_do_harness "$here/hooks/nao_vazamento.py" --raiz "$destino" --perfil "$perfil"; then
  echo "  (vazio)"
else
  falhou=1
fi

echo "== comentario que cita procedencia de planejamento (informativo) =="
if achados="$(python_do_harness "$here/hooks/procedencia.py" --raiz "$destino" arvore)"; then
  echo "  (vazio)"
else
  printf '%s\n' "$achados" | sed 's/^/  /'
  echo "  nao trava a rodada; saneie quando puder, em tarefa propria."
fi

echo
if [ "$falhou" -ne 0 ]; then
  echo "verificar: ha vazamento pre-existente. Saneie em tarefa propria ANTES da primeira rodada."
  exit 1
fi
echo "verificar: nada no HEAD trava a primeira rodada."
exit 0
