#!/usr/bin/env bash
# PostToolUse / matcher Edit|Write — marcador de codigo do turno.
#
# Se o arquivo tocado e codigo (.cs / .csproj), acrescenta o caminho a `.build-pending`, uma
# linha por edicao, para que o portao de Stop saiba quais projetos o turno tocou. Qualquer
# outro arquivo sai com 0. Este gancho NUNCA bloqueia e custa quase nada.
#
# `.build-pending` e um registro de caminhos, nao um sinalizador vazio: a PRESENCA dele
# continua significando "o turno tocou codigo", e o portao remove o arquivo inteiro ao ficar
# verde. Duplicatas nao importam — o portao deduplica ao resolver os projetos.
#
# A tarefa do turno nao e descoberta aqui. Quem a escolhe e o laco, e ele grava `.turn-task`
# com a tarefa e a sessao antes de abrir a sessao. Descobrir a tarefa pela edicao fazia
# qualquer conversa aberta no repositorio herdar a tarefa em andamento do laco, e com ela o
# fechamento, a contagem de tentativas e o commit.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=lib-json.sh
. "$here/lib-json.sh" 2>/dev/null || true

input="$(cat)"
file_path="$(json_string "$input" '.tool_input.file_path' file_path tool_input 2>/dev/null || true)"

case "$file_path" in
  *.cs|*.csproj) printf '%s\n' "$file_path" >> "$here/.build-pending" ;;
esac

exit 0
