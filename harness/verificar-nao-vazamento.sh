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
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
destino="${1:-.}"
if [ ! -d "$destino/.git" ]; then
  echo "verificar: $destino nao e a raiz de um repositorio git." >&2
  exit 1
fi
cd "$destino" || exit 1
destino="$(pwd)"

# shellcheck source=hooks/lib-profile.sh
. "$here/hooks/lib-profile.sh"
if ! carrega_perfil "$destino/.claude/harness" && ! carrega_perfil "$destino/.claude"; then
  echo "verificar: nenhum perfil instalado em $destino — instale o harness antes." >&2
  exit 1
fi
# shellcheck source=hooks/lib-tasks.sh
. "$here/hooks/lib-tasks.sh"

falhou=0

echo "== arquivo de planejamento rastreado (nao-vazamento) =="
if [ "${PERFIL_NAO_VAZAMENTO:-0}" != "1" ]; then
  echo "  desligada no perfil: o planejamento e versionado."
elif leak_scan_staged; then
  echo "  (vazio)"
else
  falhou=1
fi

echo "== comentario que cita procedencia de planejamento (informativo) =="
if ! fila_disponivel; then
  echo "  uv ausente — nao conferido."
elif achados="$(PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet \
  "$here/hooks/procedencia.py" --raiz "$destino" arvore)"; then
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
