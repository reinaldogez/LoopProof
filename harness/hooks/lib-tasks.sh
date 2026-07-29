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
#
# A linha `Bloqueio:` e parte do estado, nao anotacao livre: ela e escrita quando a tarefa
# atinge o teto de tentativas e removida assim que o estado deixa de ser bloqueada.

# tasks_file — imprime o caminho da fila e retorna zero se ela existir; nao-zero se ausente
# ou nao declarada no perfil. O nome do arquivo vem do perfil do repositorio: nenhum `.sh`
# do harness cita o nome de um repositorio.
tasks_file() {
  local root f
  [ -n "${PERFIL_FILA:-}" ] || return 1
  root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  f="$root/$PERFIL_FILA"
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
#
# O conteudo entra pelo ambiente, e nao por `-v`: `awk` interpreta sequencias de escape no
# valor de uma atribuicao de linha de comando, entao um texto com barra invertida chega
# adulterado — um caminho do Windows perde cada `\U`, `\A`, `\T`, sobra a letra sozinha, e
# ainda sai um aviso por escape no fluxo de erro. `ENVIRON` nao passa por essa expansao.
_rewrite_line() {
  local file="$1" n="$2" content="$3" tmp
  tmp="$(mktemp)"
  TAREFAS_AWK_CONTEUDO="$content" \
    awk -v n="$n" 'NR == n { print ENVIRON["TAREFAS_AWK_CONTEUDO"]; next } { print }' \
    "$file" > "$tmp"
  mv "$tmp" "$file"
}

# remove_line_from_block <arquivo> <id> <prefixo> — apaga do bloco a linha que comeca com o
# prefixo, se houver. Silencioso quando nao ha.
remove_line_from_block() {
  local file="$1" id="$2" prefix="$3" range start end tmp
  range="$(task_block_range "$file" "$id")" || return 0
  [ -n "$range" ] || return 0
  start="${range% *}"; end="${range#* }"
  tmp="$(mktemp)"
  awk -v s="$start" -v e="$end" -v p="$prefix" '
    NR >= s && NR <= e && index($0, p) == 1 { next }
    { print }
  ' "$file" > "$tmp"
  mv "$tmp" "$file"
}

# set_field <arquivo> <id> <campo> <valor> — substitui a linha "Campo:" dentro do bloco.
# Retorna nao-zero se o bloco nao existir ou o campo nao estiver presente nele.
#
# Efeito colateral deliberado: mover Estado para qualquer valor que nao seja bloqueada apaga
# a linha Bloqueio do bloco. Ela descreve por que a tarefa parou, e uma tarefa que voltou a
# andar nao tem por que parou. Deixada para tras, ela fazia toda rodada seguinte morrer na
# primeira iteracao, porque a verificacao do laco varria o arquivo inteiro atras dessa linha.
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
  if [ "$field" = "Estado" ] && [ "$value" != "bloqueada" ]; then
    remove_line_from_block "$file" "$id" "Bloqueio:"
  fi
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
  # Pelo ambiente, e nao por `-v`, pelo mesmo motivo de `_rewrite_line`: a linha inserida aqui
  # e o resumo da falha, que carrega caminho absoluto.
  TAREFAS_AWK_LINHA="$line" \
    awk -v n="$insert" 'NR == n { print; print ENVIRON["TAREFAS_AWK_LINHA"]; next } { print }' \
    "$file" > "$tmp"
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

# blocked_tasks <arquivo> — imprime, um por linha, o id de cada tarefa bloqueada.
# O laco usa isto para nomear a tarefa ao parar. A pergunta e sobre o campo Estado da
# tarefa, nunca sobre a presenca da linha Bloqueio em qualquer ponto do arquivo.
blocked_tasks() {
  awk '
    /^## / { id = $2 }
    /^Estado: *bloqueada/ && id { print id }
  ' "$1"
}

# ha_trabalho_pendente <arquivo> — 0 quando existe tarefa de laco que o agente pode pegar
# nesta iteracao, 1 quando nao existe.
#
# A pergunta NAO e "existe tarefa de laco pendente": e "existe tarefa de laco que a regra de
# selecao escolheria". As duas divergem quando uma tarefa de laco depende de tarefa que nunca
# conclui — dependencia manual, por exemplo. Sem avaliar a dependencia, o laco acredita que
# ha trabalho, gasta uma iteracao inteira para o agente descobrir que nao ha, e encerra pelo
# caminho de erro anunciando que a iteracao nao produziu commit. O desfecho correto e a fila
# ter acabado.
ha_trabalho_pendente() {
  awk '
    function trim(s) { gsub(/^[ \t]+|[ \t]+$/, "", s); return s }
    /^## /          { id = $2; ordem[++n] = id; next }
    /^Fila: /       { if (id) fila[id]   = trim(substr($0, 7));  next }
    /^Estado: /     { if (id) estado[id] = trim(substr($0, 9));  next }
    /^Depende de: / { if (id) dep[id]    = trim(substr($0, 13)); next }
    END {
      for (i = 1; i <= n; i++) {
        t = ordem[i]
        if (fila[t] != "loop") continue
        if (estado[t] == "em-andamento") exit 0
        if (estado[t] != "pendente") continue
        elegivel = 1
        m = split(dep[t], ds, ",")
        for (j = 1; j <= m; j++) {
          d = trim(ds[j])
          if (d == "" || d == "—" || d == "-") continue
          if (estado[d] != "concluída") { elegivel = 0; break }
        }
        if (elegivel) exit 0
      }
      exit 1
    }
  ' "$1"
}

# tarefas_inelegiveis <arquivo> — tarefas de laco pendentes que a regra de selecao nunca
# escolheria, com a dependencia que as trava. Serve para o laco explicar por que parou.
tarefas_inelegiveis() {
  awk '
    function trim(s) { gsub(/^[ \t]+|[ \t]+$/, "", s); return s }
    /^## /          { id = $2; ordem[++n] = id; next }
    /^Fila: /       { if (id) fila[id]   = trim(substr($0, 7));  next }
    /^Estado: /     { if (id) estado[id] = trim(substr($0, 9));  next }
    /^Depende de: / { if (id) dep[id]    = trim(substr($0, 13)); next }
    END {
      for (i = 1; i <= n; i++) {
        t = ordem[i]
        if (fila[t] != "loop" || estado[t] != "pendente") continue
        m = split(dep[t], ds, ",")
        for (j = 1; j <= m; j++) {
          d = trim(ds[j])
          if (d == "" || d == "—" || d == "-") continue
          if (estado[d] != "concluída")
            print t " (depende de " d ", que esta " (fila[d] == "manual" ? "na fila manual" : estado[d]) ")"
        }
      }
    }
  ' "$1"
}

# registrar_tentativa <arquivo> <id> <resumo> — conta uma tentativa na tarefa e decide se
# ela ainda tem folga ou se bateu o teto.
#
# Este e o unico lugar que sabe o que "terceira falha" significa. Antes, so a reprovacao de
# build, estilo e teste checava o teto; as reprovacoes por vazamento e por finding de revisao
# incrementavam o contador e nunca bloqueavam, entao um falso positivo teimoso queimava a
# rodada inteira numa tarefa so, com a contagem subindo e nenhuma linha de Bloqueio escrita.
#
# Retorna:
#   0  — contou a tentativa, ainda ha folga (o chamador retem o turno)
#   10 — atingiu o teto; a tarefa foi marcada bloqueada com linha de Bloqueio
registrar_tentativa() {
  local file="$1" id="$2" resumo="$3" attempts next teto
  teto="${PERFIL_TENTATIVAS_TETO:-3}"
  attempts="$(task_field "$file" "$id" Tentativas)"
  [ -n "$attempts" ] || attempts=0
  next=$((attempts + 1))
  if [ "$next" -ge "$teto" ]; then
    set_field "$file" "$id" Estado "bloqueada"
    set_field "$file" "$id" Tentativas "$next"
    [ -n "$resumo" ] || resumo="falha repetida sem resumo"
    remove_line_from_block "$file" "$id" "Bloqueio:"
    append_line_to_block "$file" "$id" "Bloqueio: $resumo"
    return 10
  fi
  set_field "$file" "$id" Tentativas "$next"
  return 0
}

# caminho_ignoravel <caminho> — 0 quando o caminho e artefato que o harness nunca prepara
# para commit. Definido num lugar so porque duas decisoes dependem dele e precisam
# concordar: o que o portao recusa preparar, e o que a pre-condicao de arvore limpa aceita
# encontrar. Se elas discordarem, saida de compilacao no diretorio de trabalho impede toda
# rodada de comecar, mesmo sem poder entrar em commit nenhum.
caminho_ignoravel() {
  case "$1" in
    */bin/*|*/obj/*|bin/*|obj/*|*/publish/*|publish/*|*.zip) return 0 ;;
    .specify/*|*/.specify/*|.claude/*|*/.claude/*) return 0 ;;
    */bin|bin|*/obj|obj) return 0 ;;
  esac
  return 1
}

# leak_scan_staged — roda os tres checks de nao-vazamento contra o indice atual. Imprime o
# que achou no stderr e retorna nao-zero se houver vazamento.
#
# A regra de nao-vazamento e variavel de perfil, nao invariante de metodo: ela existe onde os
# artefatos de planejamento sao excluidos do controle de versao, e nao existe no repositorio
# que versiona o proprio metodo. Perfil com a regra desligada devolve limpo sem varrer nada.
#
# Os checks 1 e 2 varrem o repositorio inteiro, nao o diff preparado, entao uma violacao
# pre-existente reprova todo commit ate ser saneada. Isso e deliberado — mas significa que
# instalar o harness num repositorio com historico exige varrer o HEAD antes da primeira
# rodada, e sanear em tarefa propria se acusar.
leak_scan_staged() {
  [ "${PERFIL_NAO_VAZAMENTO:-0}" = "1" ] || return 0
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
