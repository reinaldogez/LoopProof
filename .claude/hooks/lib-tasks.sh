#!/usr/bin/env bash
# Biblioteca da fila de trabalho, para ser carregada com source pelo gate de build.
#
# Nada aqui roda ao ser carregado: sao apenas definicoes de funcao. Toda escrita na fila
# e por substituicao de linha dentro do bloco de uma tarefa; o arquivo nunca e regravado
# por inteiro, para que o texto livre de cada tarefa sobreviva intacto.
#
# Contrato do bloco:
#   ## <id> — <titulo>
#   Fila: loop | manual
#   Estado: pendente | em-andamento | concluída | bloqueada
#   Tentativas: <n>
#   Depende de: ...
#   (texto livre)
# O bloco vai do cabecalho ate a linha antes do proximo cabecalho de nivel dois, ou o fim.

# tasks_file — imprime o caminho da fila e retorna zero se ela existir; nao-zero se ausente.
tasks_file() {
  local root f
  root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  f="$root/.specify/tasks-fcg-notifications-fn.md"
  [ -f "$f" ] || return 1
  printf '%s\n' "$f"
}

# task_block_range <arquivo> <id> — imprime "linha_inicial linha_final" (base 1, inclusivo)
# do bloco da tarefa. Retorna nao-zero se o bloco nao existir.
task_block_range() {
  local file="$1" id="$2"
  awk -v id="$id" '
    $0 ~ "^## " id " " || $0 == "## " id {
      start = NR; next
    }
    start && /^## / && !found {
      print start, NR - 1; found = 1; exit
    }
    { last = NR }
    END {
      if (start && !found) print start, last
    }
  ' "$file"
}

# task_field <arquivo> <id> <campo> — imprime o valor do campo dentro do bloco.
task_field() {
  local file="$1" id="$2" field="$3" range start end
  range="$(task_block_range "$file" "$id")" || return 1
  [ -n "$range" ] || return 1
  start="${range% *}"; end="${range#* }"
  awk -v s="$start" -v e="$end" -v f="$field" '
    NR >= s && NR <= e && $0 ~ "^" f ":" {
      sub("^" f ": *", ""); print; exit
    }
  ' "$file"
}

# task_title <arquivo> <id> — imprime o titulo (tudo apos "— " no cabecalho do bloco).
task_title() {
  local file="$1" id="$2" range start
  range="$(task_block_range "$file" "$id")" || return 1
  start="${range% *}"
  # separador em travessao; recorta apos a primeira ocorrencia.
  sed -n "${start}p" "$file" | sed 's/^## [^—]*— //'
}

# task_queue <arquivo> <id> — imprime a fila (loop | manual | vazio).
task_queue() {
  task_field "$1" "$2" "Fila"
}

# _rewrite_line <arquivo> <n> <conteudo> — troca a linha n do arquivo, preservando o resto.
# Copia linha a linha para um temporario e move por cima; nunca edicao no lugar.
_rewrite_line() {
  local file="$1" n="$2" content="$3" tmp
  tmp="$(mktemp)"
  awk -v n="$n" -v c="$content" 'NR == n { print c; next } { print }' "$file" > "$tmp"
  mv "$tmp" "$file"
}

# set_field <arquivo> <id> <campo> <valor> — substitui a linha "Campo:" dentro do bloco.
# Retorna nao-zero se o bloco nao existir ou o campo nao estiver presente nele.
set_field() {
  local file="$1" id="$2" field="$3" value="$4" range start end target
  range="$(task_block_range "$file" "$id")" || return 1
  [ -n "$range" ] || return 1
  start="${range% *}"; end="${range#* }"
  target="$(awk -v s="$start" -v e="$end" -v f="$field" '
    NR >= s && NR <= e && $0 ~ "^" f ":" { print NR; exit }
  ' "$file")"
  [ -n "$target" ] || return 1
  _rewrite_line "$file" "$target" "$field: $value"
}

# append_line_to_block <arquivo> <id> <linha> — insere uma linha logo apos o ultimo campo
# do bloco (a ultima linha nao vazia entre o cabecalho e a primeira linha em branco),
# antes do texto livre, sem tocar no que ja existe.
append_line_to_block() {
  local file="$1" id="$2" line="$3" range start end insert tmp
  range="$(task_block_range "$file" "$id")" || return 1
  start="${range% *}"; end="${range#* }"
  # ponto de insercao: primeira linha em branco a partir do cabecalho; se nao houver
  # dentro do bloco, ao fim do bloco.
  insert="$(awk -v s="$start" -v e="$end" '
    NR > s && NR <= e && $0 == "" { print NR - 1; exit }
    NR == e { print e }
  ' "$file")"
  tmp="$(mktemp)"
  awk -v n="$insert" -v l="$line" 'NR == n { print; print l; next } { print }' "$file" > "$tmp"
  mv "$tmp" "$file"
}

# in_progress_task <arquivo> — imprime o id da unica tarefa em-andamento.
# Nenhuma → imprime nada, retorna zero. Duas ou mais → erro no stderr, retorna 2.
in_progress_task() {
  local file="$1" ids
  ids="$(awk '
    /^## / { id = $2 }
    /^Estado: *em-andamento/ && id { print id }
  ' "$file")"
  local count
  count="$(printf '%s' "$ids" | grep -c . || true)"
  if [ "$count" -gt 1 ]; then
    echo "lib-tasks: mais de uma tarefa em-andamento; a fila deve ter no maximo uma:" >&2
    printf '%s\n' "$ids" >&2
    return 2
  fi
  printf '%s' "$ids"
}

# leak_scan_staged — roda os tres checks de nao-vazamento contra o indice atual, com os
# mesmos padroes do gancho de pre-commit, para paridade exata. Imprime o que achou no
# stderr e retorna nao-zero se houver vazamento. Serve ao gate, cuja cadeia de pre-commit
# nao dispara para comando originado de dentro de outro gancho.
leak_scan_staged() {
  local leak=0 hits1 hits2 hits3
  hits1="$(git ls-files | grep -E 'CLAUDE\.md|\.specify|\.claude' || true)"
  if [ -n "$hits1" ]; then
    echo "leak: nomes rastreados citam caminhos de planejamento:" >&2
    printf '%s\n' "$hits1" >&2
    leak=1
  fi
  hits2="$(git ls-files -z | xargs -r -0 grep -lE '\.claude|\.specify|CLAUDE\.md' 2>/dev/null || true)"
  if [ -n "$hits2" ]; then
    echo "leak: conteudo rastreado cita caminhos de planejamento:" >&2
    printf '%s\n' "$hits2" >&2
    leak=1
  fi
  hits3="$(git diff --cached | grep -E 'plan §|service-spec §|naming §|spec §|research §|\(D[0-9]\)|\bT[0-9]{2}\b' || true)"
  if [ -n "$hits3" ]; then
    echo "leak: diff preparado carrega marcadores de processo:" >&2
    printf '%s\n' "$hits3" >&2
    leak=1
  fi
  return "$leak"
}
