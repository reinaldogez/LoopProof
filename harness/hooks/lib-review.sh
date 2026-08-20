#!/usr/bin/env bash
# Biblioteca da segunda passada de revisao, carregada com source pelo gate de build.
#
# Nada aqui roda ao ser carregado: sao apenas definicoes de funcao. Espelha a forma de
# lib-tasks.sh (leak_scan_staged) — uma verificacao sobre o indice que, se falhar, deixa
# o chamador manter a tarefa viva. A diferenca e que esta verificacao chama um modelo.
#
# Contrato com o gate:
#   review_gate <repo_root> — retorna 0 se limpo (ou indisponivel por infra), nao-zero
#   se houver finding. Escreve os findings em .review-pending ao lado dos outros
#   marcadores; remove .review-pending quando limpa. O gate decide o que fazer com o
#   nao-zero (mesma mecanica do leak: tarefa volta para em-andamento, conta tentativa).
#
# A passada roda os revisores que o perfil declara, um por vez, sobre o mesmo indice. O
# veredito e a disjuncao: finding de qualquer um retem o turno. Nao ha peso nem severidade —
# quem emite decide que vale reter, e essa e a unica pergunta.
#
# Classificacao infra-vs-codigo: se a invocacao do modelo falhar por rede/rate-limit/
# binario ausente, isso NAO e o agente falhando — a funcao devolve 0 (libera o turno) e
# registra o motivo, para nao travar o loop por indisponibilidade. So um finding real
# devolve nao-zero. Simetrico ao exit 1 de infra do build-gate.

# O formato do marcador de turno e lido aqui para achar o bloco da tarefa. A carga e propria
# porque esta biblioteca tem chamadores que nao sao o gate — a calibracao e a prova do
# revisor —, e depender de o chamador ter carregado a dependencia antes faria o bloco da
# tarefa sumir em silencio justamente nesses.
# shellcheck source=lib-turno.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib-turno.sh"

# review_pending_path <here> — caminho do marcador efemero, irmao de .build-pending.
review_pending_path() {
  printf '%s/.review-pending\n' "$1"
}

# _review_invoke <agente> <diff_file> <task_block_file> <precedentes_file> [modo] — chama o
# revisor headless e imprime o relatorio na saida padrao. Retorna:
#   0  reviewer respondeu (relatorio no stdout — pode ou nao ter finding)
#   3  reviewer indisponivel por infra (rede/binario) — NAO e veredito
# O prompt passa diff, bloco da tarefa e os precedentes do repositorio.
#
# O nome do revisor e parametro porque o harness traz mais de um, e cada um le o mesmo diff
# por um eixo diferente. O que nao varia — insumos do prompt, modo de saida, teto de tempo,
# classificacao de infra — fica aqui uma vez so: um segundo revisor invocado por um caminho
# proprio divergiria em silencio do que o portao de fato roda.
#
# O modo default e `auto`, que e o unico que o portao usa: leitor e o proximo turno do
# agente, que nao pode editar o arquivo de precedentes, entao a linha de supressao so
# confundiria. O modo `manual` existe para leitura humana e e o que a calibracao pede — o
# conteudo do finding e identico nos dois, muda so a presenca daquela linha. Ter os dois
# atras da MESMA funcao e o que garante que a calibracao meca o que vai rodar: mesmo
# binario, mesmos sinalizadores, mesmo teto de tempo, mesma classificacao de infra.
#
# Os precedentes viajam no prompt, e nao dentro da definicao do agente, porque sao variavel
# de repositorio: o mesmo sinalizador de build que um projeto desliga de proposito, o
# vizinho liga de proposito. Definicao com precedente embutido reprova, na primeira volta,
# exatamente as decisoes conscientes do repositorio novo — e reprovacao de revisao conta
# tentativa, entao tres delas bloqueiam uma tarefa correta.
_review_invoke() {
  local agente="$1" diff_file="$2" block_file="$3" prec_file="$4" modo="${5:-auto}" out st
  command -v claude >/dev/null 2>&1 || return 3

  # O corpo do prompt: instrucoes de modo + os dois insumos. A definicao do agente carrega
  # os proprios eixos e exclusoes; aqui so entregamos os dados e fixamos o modo de saida.
  local prompt
  if [ "$modo" = "manual" ]; then
    prompt="$(cat <<'EOF'
Modo: manual. Emita o relatorio COM a linha de supressao depois de cada finding (o leitor
e um humano decidindo o que vira precedente do repositorio). Revise o diff abaixo contra o
bloco da tarefa. Reporte apenas findings com confianca >= 0.8. Se nao houver, diga isso em
uma linha.

=== BLOCO DA TAREFA ===
EOF
)"
  else
    prompt="$(cat <<'EOF'
Modo: auto. Emita o relatorio SEM a linha de supressao (o leitor e o proximo turno do
agente, nao um humano). Revise o diff preparado abaixo contra o bloco da tarefa.
Reporte apenas findings com confianca >= 0.8. Se nao houver, diga isso em uma linha.

=== BLOCO DA TAREFA ===
EOF
)"
  fi
  prompt+=$'\n'"$(cat "$block_file" 2>/dev/null)"
  prompt+=$'\n\n=== PRECEDENTES DO REPOSITÓRIO ===\n'
  if [ -n "$prec_file" ] && [ -s "$prec_file" ]; then
    prompt+="$(cat "$prec_file" 2>/dev/null)"
  else
    prompt+='(nenhum arquivo de precedentes declarado no perfil deste repositório)'
  fi
  prompt+=$'\n\n=== DIFF PREPARADO ===\n'
  prompt+="$(cat "$diff_file" 2>/dev/null)"

  # --agent seleciona o subagente; --print roda headless. Falha de processo (rede,
  # rate-limit) cai no ramo de infra.
  #
  # RALPH_IN_REVIEW marca a reentrancia: a invocacao aninhada carrega o mesmo hook de Stop
  # do projeto e reentraria no gate ao terminar, gerando outra revisao sem fundo. O gate
  # le essa variavel no primeiro guarda e sai.
  #
  # O limite de tempo existe porque o gate inteiro tem teto de execucao e a revisao e o
  # unico passo sem limite proprio: sem ele, uma revisao presa consome o teto e derruba o
  # gate antes do commit, em vez de degradar. Estourar o limite devolve status diferente de
  # zero, que ja cai no ramo de infra abaixo e libera o turno sem veredito.
  if command -v timeout >/dev/null 2>&1; then
    out="$(printf '%s' "$prompt" \
      | RALPH_IN_REVIEW=1 timeout 300 claude --print --agent "$agente" 2>/dev/null)"
  else
    out="$(printf '%s' "$prompt" \
      | RALPH_IN_REVIEW=1 claude --print --agent "$agente" 2>/dev/null)"
  fi
  st=$?
  if [ "$st" -ne 0 ]; then
    return 3
  fi
  printf '%s' "$out"
  return 0
}

# _review_has_finding <report> — heuristica de veredito sobre o texto do relatorio.
# O reviewer emite cabecalhos "# Finding <n>:" so quando ha finding >= 0.8; a ausencia
# deles e o sinal de limpo. Deliberadamente simples e textual — nenhuma analise do
# conteudo, que e trabalho do humano na leitura.
_review_has_finding() {
  printf '%s' "$1" | grep -qE '^# Finding [0-9]+:'
}

# review_gate <repo_root> <here> — orquestra a segunda passada sobre o indice atual.
#   here = diretorio dos marcadores (mesmo de .build-pending/.turn-task).
# Retorna 0 = liberado (limpo, ou infra), nao-zero = finding presente.
review_gate() {
  local repo_root="$1" here="$2"
  local pending; pending="$(review_pending_path "$here")"

  # Sempre reescreve do zero: o marcador reflete a ULTIMA rodada, nunca acumula finding
  # velho de uma tarefa ja resolvida por fora. Mesmo principio do .build-pending, que o
  # gate remove por inteiro ao ficar verde.
  rm -f "$pending"

  # O diff a revisar e o que esta preparado agora (pre-commit, dentro do gate).
  local diff_file block_file report st turn_task
  diff_file="$(mktemp)"; block_file="$(mktemp)"
  git -C "$repo_root" diff --cached > "$diff_file" 2>/dev/null

  # Bloco da tarefa do turno, para o eixo de escopo. Sem fila, segue com bloco vazio —
  # o reviewer ainda avalia os demais eixos e declara a lacuna.
  turn_task="$(turno_tarefa "$here/.turn-task")"
  if [ -n "$turn_task" ]; then
    local queue range start end
    queue="$(tasks_file 2>/dev/null || true)"
    if [ -n "$queue" ]; then
      range="$(task_block_range "$queue" "$turn_task")"
      if [ -n "$range" ]; then
        start="${range% *}"; end="${range#* }"
        sed -n "${start},${end}p" "$queue" > "$block_file" 2>/dev/null
      fi
    fi
  fi

  # Precedentes do repositorio, quando o perfil declara um arquivo. O caminho e relativo ao
  # diretorio do harness instalado, irmao dos ganchos.
  local prec_file=""
  if [ -n "${PERFIL_PRECEDENTES:-}" ] && [ -f "$here/../${PERFIL_PRECEDENTES}" ]; then
    prec_file="$here/../${PERFIL_PRECEDENTES}"
  elif [ -n "${PERFIL_PRECEDENTES:-}" ] && [ -f "$here/${PERFIL_PRECEDENTES}" ]; then
    prec_file="$here/${PERFIL_PRECEDENTES}"
  fi

  # Um revisor de cada vez, sobre o MESMO indice e os mesmos insumos. Cada relatorio entra sob
  # um cabecalho que nomeia quem falou: dois relatorios empilhados sem dono viram um texto que
  # o proximo turno nao sabe atribuir, e atribuir errado manda corrigir o eixo errado. O
  # cabecalho e de nivel dois de proposito, para nao colidir com o ancoramento do veredito.
  local -a revisores=() indisponiveis=() revisaram=()
  local r relatos="" tem_finding=0
  while IFS= read -r r; do
    [ -n "$r" ] && revisores+=("$r")
  done < <(perfil_revisores_ou_padrao)

  for r in "${revisores[@]}"; do
    report="$(_review_invoke "$r" "$diff_file" "$block_file" "$prec_file")"; st=$?
    if [ "$st" -eq 3 ]; then
      indisponiveis+=("$r")
      continue
    fi
    revisaram+=("$r")
    _review_has_finding "$report" && tem_finding=1
    relatos+="## Revisor: $r"$'\n\n'"$report"$'\n\n'
  done
  rm -f "$diff_file" "$block_file"

  # Infra: reviewer indisponivel. Nao e veredito — libera o turno, registra e sai limpo.
  if [ "${#revisaram[@]}" -eq 0 ]; then
    echo "review: indisponivel (rede/rate-limit/binario) para ${indisponiveis[*]} — liberando o turno sem veredito." >&2
    return 0
  fi

  # Um revisor fora nao apaga o que o outro achou, e tambem nao conta como eixo revisado. O
  # turno segue com o que houve, e a lacuna fica dita — silenciar aqui faria cobertura parcial
  # parecer revisao completa, que e o modo caro de degradar.
  if [ "${#indisponiveis[@]}" -gt 0 ]; then
    echo "review: indisponivel para ${indisponiveis[*]} — cobertura parcial neste turno." >&2
  fi

  if [ "$tem_finding" -eq 1 ]; then
    {
      echo "# Pendencias de revisao — transitorio"
      echo
      echo "Findings da revisao da tarefa ${turn_task:-atual} que reprovaram o ultimo turno."
      echo "Corrija-os; a tarefa permanece em-andamento ate a revisao passar. Se algum for"
      echo "falso positivo, rode a revisao em modo manual sobre este commit para obter a"
      echo "linha de supressao e cole-a no arquivo de precedentes do repositorio."
      echo
      printf '%s\n' "$relatos"
    } > "$pending"
    echo "review: finding(s) registrados em .review-pending por ${revisaram[*]} — turno retido." >&2
    return 1
  fi

  # Limpo: garante ausencia do marcador e libera.
  #
  # O veredito nomeia quem o produziu. Sem isso, um perfil que declara revisores a menos — ou
  # que erra um nome, que cai em indisponibilidade e libera — sai identico a uma revisao
  # completa, e a diferenca so aparece garimpando registro de sessao. Quem le a linha limpa
  # precisa saber sobre quantos eixos ela fala.
  rm -f "$pending"
  echo "review: sem findings >= 0.8 (${revisaram[*]})." >&2
  return 0
}
