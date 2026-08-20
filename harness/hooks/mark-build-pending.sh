#!/usr/bin/env bash
# PostToolUse / matcher Edit|Write — marcador de turno.
#
# Se o arquivo tocado e codigo (.cs / .csproj), acrescenta o caminho a `.build-pending`, uma
# linha por edicao, para que o portao de Stop saiba quais projetos o turno tocou. Qualquer
# outro arquivo sai com 0. Este gancho NUNCA bloqueia e custa quase nada.
#
# `.build-pending` e um registro de caminhos, nao um sinalizador vazio: a PRESENCA dele
# continua significando "o turno tocou codigo", e o portao remove o arquivo inteiro ao ficar
# verde. Duplicatas nao importam — o portao deduplica ao resolver os projetos.
#
# Ele tambem grava `.turn-task`, o id da tarefa que estava em andamento durante o turno. O
# registro precisa ser escrito aqui, no meio do turno, e nao no Stop: quando o agente comeca
# e termina a mesma tarefa dentro de um turno, na hora em que o portao roda nao ha mais
# tarefa em andamento para observar, e a verificacao de fechamento e o commit por tarefa
# seriam pulados por inteiro. Rodando a cada edicao — inclusive na edicao que move a tarefa
# para em-andamento — o id e capturado enquanto ainda esta visivel.
#
# Junto do id da tarefa vai o id da sessao que editou. `.turn-task` e arquivo do repositorio,
# nao da conversa: sem esse vinculo, qualquer sessao aberta no mesmo diretorio herda o
# marcador como se o turno fosse dela — inclusive a que nao editou nada e nao tem tarefa
# nenhuma a fechar. O vinculo nasce aqui porque e aqui que o marcador nasce, e a carga de
# PostToolUse traz o campo pelo mesmo caminho que ja traz o arquivo tocado.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
turn_task_file="$here/.turn-task"

# shellcheck source=lib-json.sh
. "$here/lib-json.sh" 2>/dev/null || true
# shellcheck source=lib-profile.sh
. "$here/lib-profile.sh" 2>/dev/null || true
carrega_perfil "$here" 2>/dev/null || true
# shellcheck source=lib-tasks.sh
. "$here/lib-tasks.sh" 2>/dev/null || true
# shellcheck source=lib-turno.sh
. "$here/lib-turno.sh" 2>/dev/null || true

input="$(cat)"
file_path="$(json_string "$input" '.tool_input.file_path' file_path tool_input 2>/dev/null || true)"
# Ancorado no topo: `session_id` e campo da carga, nao de `tool_input`. A carga de PostToolUse
# traz o resultado da ferramenta junto, e um homonimo vindo de la nao e a sessao deste turno.
session_id="$(json_string "$input" '.session_id' session_id . 2>/dev/null || true)"

case "$file_path" in
  *.cs|*.csproj) printf '%s\n' "$file_path" >> "$here/.build-pending" ;;
esac

# Registra a tarefa do turno, uma vez so e so quando ha uma a registrar. Toda falha e
# engolida: este gancho nao pode bloquear o turno, qualquer que seja o estado da fila.
if [ ! -f "$turn_task_file" ]; then
  {
    queue="$(tasks_file)" || queue=""
    if [ -n "$queue" ]; then
      current="$(in_progress_task "$queue" 2>/dev/null)" || current=""
      [ -n "$current" ] && turno_grava "$turn_task_file" "$current" "$session_id"
    fi
  } 2>/dev/null || true
fi

exit 0
