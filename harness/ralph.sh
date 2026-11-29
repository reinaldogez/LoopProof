#!/usr/bin/env bash
# Laço de execução da fila. Uma tarefa por iteração, processo novo a cada volta.
#
# Dependências: `git`, `claude` e `uv`. O `uv` roda o leitor da fila do Spec Kit e o estado
# do laço; sem ele o laço não começa, porque não teria como escolher tarefa nem contar
# tentativa. `jq` é opcional — sem ele o laço roda igual, mas a
# renderização legível do fluxo de eventos é substituída por um aviso, e o transcript fica
# só no arquivo de log da iteração. A classificação do fim da iteração não depende dele: ela
# lê o fluxo em Python e decide se a rodada morreu por ambiente ou por tarefa.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=hooks/lib-profile.sh
. "$here/hooks/lib-profile.sh"
perfil_exige "$here"
# shellcheck source=hooks/lib-tasks.sh
. "$here/hooks/lib-tasks.sh"
# shellcheck source=hooks/lib-turno.sh
. "$here/hooks/lib-turno.sh"

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
max="${1:-8}"
stamp="$(date +%Y%m%d-%H%M%S)"
rascunho="${TMPDIR:-/tmp}/ralph-$stamp"; mkdir -p "$rascunho"
sessions="${TMPDIR:-/tmp}/ralph-sessoes.log"

# Os ganchos do portão, a recusa de `git commit` e o contrato chegam à sessão pela linha de
# comando, e só às sessões que o laço abre: nada disso está no `.claude/settings.json` nem no
# `CLAUDE.md` do time. Sem um dos dois arquivos, a sessão rodaria sem portão ou sem contrato,
# e commitaria sozinha mesmo assim.
configuracao_da_sessao="$here/settings.json"
contrato_da_sessao="$here/contrato.md"
# O portão grava aqui o commit que fez. É o que distingue o commit da tarefa de um commit que
# apareceu na sessão por outro caminho.
commit_do_portao="$here/hooks/.commit-do-portao"
for necessario in "$configuracao_da_sessao" "$contrato_da_sessao"; do
  if [ ! -s "$necessario" ]; then
    echo "ralph: falta $necessario — a instalação do harness está incompleta; reinstale." >&2
    exit 1
  fi
done

# A fila é o tasks.md da feature que o Spec Kit aponta, lido pelo `uv`. Sem ele o laço não tem
# como escolher tarefa nem contar tentativa, e não começa.
if ! fila_disponivel; then
  echo "ralph: uv não está no caminho de busca — a fila do Spec Kit não pode ser lida." >&2
  echo "ralph: instale com 'winget install astral-sh.uv', 'brew install uv' ou o instalador" >&2
  echo "ralph: de https://docs.astral.sh/uv/, e rode de novo." >&2
  exit 1
fi
if ! queue="$(tasks_file 2>"$rascunho/fila.err")"; then
  echo "ralph: $(cat "$rascunho/fila.err")" >&2
  exit 1
fi
# O laço commita sozinho: uma fila que ele não sabe ler não é adivinhada.
if ! tasks_valida 2>"$rascunho/fila.err"; then
  echo "ralph: o tasks.md da feature não segue o template do Spec Kit — $(cat "$rascunho/fila.err")" >&2
  echo "ralph: $queue" >&2
  exit 1
fi
aviso_versao="$(fila_aviso_de_versao 2>/dev/null || true)"
[ -n "$aviso_versao" ] && echo "ralph: aviso — $aviso_versao" >&2

# O laço escolhe a tarefa e o implement do Spec Kit a executa, na forma que o repositório
# instalou. Sem nenhuma das formas não há o que chamar.
if ! implement="$(fila_implement 2>"$rascunho/fila.err")"; then
  echo "ralph: $(cat "$rascunho/fila.err")" >&2
  exit 1
fi

# Pré-condição de rodada sem humano. O implement para e pergunta quando uma checklist da
# feature tem item aberto, e uma dúvida marcada no planejamento é uma pergunta que ninguém
# respondeu. Numa sessão sem terminal não há quem responda; a rodada não começa.
if ! pendencias="$(fila_pendencias 2>"$rascunho/fila.err")"; then
  if [ -z "$pendencias" ]; then
    echo "ralph: $(cat "$rascunho/fila.err")" >&2
    exit 1
  fi
  echo "ralph: a rodada não começa — o implement do Spec Kit pararia para perguntar, e não há quem responda:" >&2
  printf '%s\n' "$pendencias" | sed 's/^/  /' >&2
  echo "ralph: feche os itens de checklist e responda as dúvidas do planejamento, e rode de novo." >&2
  exit 1
fi

# Pré-condição de rodada: o Spec Kit não commita por conta própria durante o implement. A
# extensão `git` dele faz isso por um script, e a recusa de `git commit` ao agente não o
# alcança: o commit sairia antes do portão, com tudo o que a árvore tivesse.
if ! por_fora="$(fila_commit_por_fora 2>"$rascunho/fila.err")"; then
  if [ -z "$por_fora" ]; then
    echo "ralph: $(cat "$rascunho/fila.err")" >&2
    exit 1
  fi
  echo "ralph: a rodada não começa — a extensão git do Spec Kit commitaria durante o implement, por fora do portão:" >&2
  printf '%s\n' "$por_fora" | sed 's/^/  /' >&2
  echo "ralph: ponha 'enabled: false' nesses eventos; quem commita a tarefa no laço é o portão." >&2
  exit 1
fi

# Pré-condição de rodada: árvore de trabalho limpa.
#
# O portão prepara para commit todos os rastreados modificados do repositório, e essa
# completude é a escolha certa — tarefa que edita muitos arquivos não pode depender de o
# agente lembrar de listar cada um. Mas num repositório com histórico, e com alguém
# trabalhando nele em paralelo, qualquer edição pendente entraria no commit da tarefa, sob o
# título dela. A defesa é verificar antes de começar, não confiar na disciplina de quem
# soltou a rodada.
#
# O filtro é o mesmo que o portão usa para decidir o que preparar: saída de compilação e os
# diretórios do harness nunca entram num commit de tarefa, então encontrá-los na árvore não
# é motivo para recusar a rodada. Fossem os dois critérios diferentes, um diretório de saída
# de compilação impediria toda rodada de começar sem poder sujar commit nenhum.
if [ -z "${RALPH_PERMITIR_SUJO:-}" ]; then
  sujo=""
  while IFS= read -r linha; do
    [ -n "$linha" ] || continue
    caminho="${linha:3}"
    caminho="${caminho%/}"
    caminho_ignoravel "$caminho" && continue
    sujo="${sujo}${linha}"$'\n'
  done < <(git -C "$repo_root" status --porcelain)
  if [ -n "$sujo" ]; then
    echo "ralph: árvore de trabalho suja — a rodada não começa." >&2
    printf '%s\n' "$sujo" >&2
    echo "ralph: commite, guarde ou descarte o que está acima. Para ignorar, RALPH_PERMITIR_SUJO=1." >&2
    exit 1
  fi
fi


tem_jq() { command -v jq >/dev/null 2>&1; }

# registra_sessao <rotulo> <sid> <desfecho> <detalhe> — uma linha no índice da rodada.
#
# Toda saída escreve, e não só a que commitou: a iteração que morre é a que alguém vai querer
# analisar depois, e o `.jsonl` bruto dela pode sumir antes disso.
registra_sessao() {
  printf '%s  %s  %s  %s\n' "$1" "${2:--}" "$3" "$4" >> "$sessions"
}

# classifica_fim <fluxo.jsonl> — duas linhas: `sem-inicio`, `cortada` ou `indistinto`, e os
# campos do evento de fim separados por tabulação. A regra está em `desfecho.py`.
classifica_fim() {
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$here/hooks/desfecho.py" "$1"
}

# Traduz o fluxo de eventos para texto legível.
#   -R  lê linha crua;  fromjson? descarta linha que não seja JSON válido
#   -j  não acrescenta quebra de linha — os tokens precisam sair colados
# As quebras são explícitas: os tokens saem sem nenhuma, as linhas de ferramenta
# e de resultado abrem e fecham com "\n".
render() {
  if ! tem_jq; then
    cat > /dev/null
    echo "  · jq ausente — fluxo legível desligado; o transcript está no arquivo de log."
    return 0
  fi
  jq -Rj --unbuffered '
    fromjson? // empty
    | if   .type=="stream_event" then
        ( if .event.delta.type? == "text_delta" then (.event.delta.text // "") else empty end )
      elif .type=="assistant" then
        ( .message.content[]? | select(.type=="tool_use")
          | "\n  → \(.name)  \(.input.file_path // .input.command // .input.pattern // .input.path // "")\n" )
      elif .type=="user" then
        ( .message.content[]? | select(.type=="tool_result")
          | "      ← " + ( ( if (.content|type)=="array"
                             then ([.content[]?.text // ""] | join(" "))
                             else (.content // "" | tostring) end )
                           | gsub("\\s+";" ") | .[0:150] ) + "\n" )
      elif .type=="system" and .subtype=="init" then
        "  · sessão iniciada  (\(.model // "?"))\n"
      elif .type=="system" and .subtype=="api_retry" then
        "\n  · nova tentativa de API (\(.attempt // "?")/\(.max_retries // "?"))\n"
      elif .type=="result" then
        "\n  · fim: \(.subtype)  \((((.duration_ms // 0)/1000)|floor))s  US$ \(.total_cost_usd // 0)\n"
      else empty end'
}

# encerra_sessao <desfecho> <detalhe> [campo=valor ...] — o fim da sessão vai para os dois
# registros: o índice da rodada, uma linha por iteração, e a lista de sessões da tarefa no
# estado do laço, que é o que aponta os logs dela. O estado é o registro que dura; uma falha ao
# gravá-lo não muda o desfecho da iteração, que já aconteceu.
encerra_sessao() {
  local desfecho="$1" detalhe="$2" rotulo="$1" campo
  shift 2
  for campo in "$@"; do
    case "$campo" in commit=*) rotulo="${campo#commit=}" ;; esac
  done
  registra_sessao "$stamp-iter$i" "$sid" "$rotulo" "$detalhe"
  fila_fecha "$queue" "$tarefa" "$sid" "$desfecho" "$@" 2>/dev/null || true
}

# commits_por_fora <base> — os commits entre <base> e o HEAD que não são o do portão, um por
# linha. Vazio quando o HEAD não andou, ou quando o único commit novo é o que o portão gravou.
commits_por_fora() {
  local base="$1" novos do_portao
  novos="$(git -C "$repo_root" rev-list "$base..HEAD")" || return 1
  [ -n "$novos" ] || return 0
  do_portao="$(tr -d '\r\n' < "$commit_do_portao" 2>/dev/null)"
  [ "$novos" = "$do_portao" ] && return 0
  git -C "$repo_root" log --oneline "$base..HEAD"
}

# guarda_trabalho <ref> <mensagem> [base] — guarda o que a árvore tem de diferente do último
# commit num commit fora da branch, apontado por <ref>, e só então devolve a árvore a <base>, que
# é o último commit quando omitida. Com uma <base> mais antiga, os commits entre ela e o HEAD vão
# junto para <ref>. Imprime o commit guardado, ou nada quando não havia o que guardar. Falhando
# antes de guardar, sai com não-zero sem ter mexido na árvore.
#
# O índice usado é uma cópia: o de verdade pode ter o que o portão preparou para um commit que
# não aconteceu, e montar o commit guardado nele mudaria o que o humano encontra. O que o
# controle de versão ignora — saída de compilação, o diretório do harness — fica de fora sozinho,
# e a limpeza também não o toca.
guarda_trabalho() {
  local ref="$1" mensagem="$2" base indice="$rascunho/indice-guardado" arvore commit
  base="$(git -C "$repo_root" rev-parse "${3:-HEAD}")" || return 1
  cp "$(git -C "$repo_root" rev-parse --absolute-git-dir)/index" "$indice" || return 1
  GIT_INDEX_FILE="$indice" git -C "$repo_root" add -A || return 1
  arvore="$(GIT_INDEX_FILE="$indice" git -C "$repo_root" write-tree)" || return 1
  rm -f "$indice"
  if [ "$arvore" != "$(git -C "$repo_root" rev-parse 'HEAD^{tree}')" ]; then
    commit="$(git -C "$repo_root" commit-tree "$arvore" -p HEAD -m "$mensagem")" || return 1
  elif [ "$base" != "$(git -C "$repo_root" rev-parse HEAD)" ]; then
    commit="$(git -C "$repo_root" rev-parse HEAD)"
  else
    return 0
  fi
  git -C "$repo_root" update-ref "$ref" "$commit" || return 1
  git -C "$repo_root" reset -q --hard "$base" || return 1
  git -C "$repo_root" clean -fdq || return 1
  printf '%s\n' "$commit"
}

bloqueou_na_anterior=0

echo "ralph: perfil ${PERFIL_NOME:-<sem nome>} · logs por tarefa em .claude/harness/logs/"

for i in $(seq 1 "$max"); do
  # O que a fila permite agora, pelas regras de ordem do Spec Kit. Tarefa bloqueada ou
  # manual só deixa passar a seguinte quando a seguinte é paralela, de outra história e não
  # depende dela; quando não deixa, a rodada termina aqui, dizendo por quê.
  selecao="$(fila_seleciona 2>&1)" || {
    echo "ralph: não consegui decidir a próxima tarefa — $selecao" >&2
    exit 1
  }
  desfecho="$(printf '%s\n' "$selecao" | sed -n '1p')"
  explicacao="$(printf '%s\n' "$selecao" | sed '1d')"
  case "$desfecho" in
    concluida)
      echo; echo "ralph: fila de laço concluída na iteração $i."
      if [ -n "$explicacao" ]; then
        echo "ralph: o que ficou aberto não é do laço:"
        printf '%s\n' "$explicacao" | sed 's/^/  /'
      fi
      exit 0
      ;;
    parada)
      echo; echo "ralph: a fila parou na iteração $i — desbloqueio é humano:"
      printf '%s\n' "$explicacao" | sed 's/^/  /'
      exit 1
      ;;
  esac
  [ -n "$explicacao" ] && printf 'ralph: %s\n' "$explicacao"
  tarefa="${desfecho#executar }"
  bloqueadas_antes="$(blocked_tasks "$queue" 2>/dev/null || true)"

  # A tarefa é do laço desde antes de a sessão abrir: em andamento no estado, e o marcador de
  # turno gravado com o id da sessão que o laço gera e passa ao agente. O portão só reconhece o
  # turno da sessão que o marcador nomeia, então o vínculo nasce aqui, e não da primeira edição.
  #
  # O mesmo registro devolve onde ficam os logs da sessão: por feature e por tarefa, dentro do
  # diretório do harness, onde nem o sistema nem o laço os apagam.
  aberta="$(fila_abre "$queue" "$tarefa" "$stamp" 2>"$rascunho/fila.err")"
  sid="$(printf '%s\n' "$aberta" | sed -n '1p')"
  log="$(printf '%s\n' "$aberta" | sed -n '2p')"
  if [ -z "$sid" ] || [ -z "$log" ]; then
    echo "ralph: não consegui gravar $tarefa em andamento no estado do laço — $(cat "$rascunho/fila.err")" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$log")"
  turno_grava "$here/hooks/.turn-task" "$tarefa" "$sid"
  rm -f "$commit_do_portao"

  head_before="$(git -C "$repo_root" rev-parse HEAD)"
  echo; echo "═══ iteração $i · $tarefa ═══"

  # O implement do Spec Kit faria a fila inteira numa sessão; o pedido o restringe à tarefa que
  # o laço escolheu, e o portão recusa o turno se ele marcar outra.
  prompt="$implement Execute somente a tarefa $tarefa. Não execute nenhuma outra tarefa."
  claude -p "$prompt (ralph $stamp · iteração $i)" \
      --session-id "$sid" \
      --settings "$configuracao_da_sessao" \
      --append-system-prompt-file "$contrato_da_sessao" \
      --permission-mode bypassPermissions \
      --model claude-opus-5-5 \
      --output-format stream-json --verbose --include-partial-messages \
      --debug-file "$log.log" \
    | tee "$log.jsonl" \
    | render
  st="${PIPESTATUS[0]}"

  echo; echo "  ── gate ──"
  grep -h 'build-gate:\|^leak:\|^pre-commit:\|^review:' "$log.log" 2>/dev/null | tail -12 || true

  # O commit da tarefa é um só, e é o do portão. Qualquer outro que tenha aparecido na sessão —
  # um script que commita por dentro, um gancho do repositório, o agente por um caminho que a
  # recusa não pegou — não passou pela verificação e não pode contar como a tarefa feita. Ele é
  # guardado com o nome da tarefa, a branch volta para onde estava, e a rodada para: é defeito
  # de configuração, não da tarefa, e repetir só produziria outro igual.
  if por_fora="$(commits_por_fora "$head_before")" && [ -n "$por_fora" ]; then
    echo "ralph: a sessão de $tarefa produziu commit que não passou pelo portão — a rodada para:" >&2
    printf '%s\n' "$por_fora" | sed 's/^/  /' >&2
    ref="refs/harness/fora-do-portao/$(basename "$(dirname "$queue")")/$tarefa/$sid"
    if ! guarda_trabalho "$ref" "commits de $tarefa por fora do portao, sessao $sid" "$head_before" \
      >/dev/null 2>"$rascunho/guarda.err"; then
      echo "ralph: não consegui guardar esses commits — a branch ficou como a sessão deixou." >&2
      cat "$rascunho/guarda.err" >&2
      encerra_sessao commit-fora-do-portao "-"
      exit 1
    fi
    echo "ralph: os commits ficaram guardados em $ref, e a branch voltou para $(git -C "$repo_root" rev-parse --short HEAD)." >&2
    echo "ralph: descubra quem commitou (o log da sessão está em ${log#"$repo_root"/}.log) antes de rodar de novo." >&2
    encerra_sessao commit-fora-do-portao "-" "trabalho_guardado=$ref"
    exit 1
  fi

  # Tarefa bloqueada nesta iteração não é iteração sem commit: o portão chegou ao teto e
  # liberou o turno de propósito. Ela é anunciada com o motivo, e a próxima volta decide pela
  # seleção se a fila ainda anda — o bloqueio só para a rodada quando segura o que vem depois.
  bloqueadas="$(blocked_tasks "$queue" 2>/dev/null || true)"
  if [ "$bloqueadas" != "$bloqueadas_antes" ] && [ -n "$bloqueadas" ]; then
    echo "ralph: tarefa bloqueada — desbloqueio é humano:"
    for b in $bloqueadas; do
      printf '  %s: %s\n' "$b" "$(task_field "$queue" "$b" Bloqueio)"
    done

    # O que a bloqueada deixou na árvore não pode seguir para a próxima tarefa: entraria no
    # commit dela, sob o título dela, sem ter passado pelo portão como parte dela — e uma
    # dependência que o tasks.md não declara passaria a compilar em cima de código reprovado.
    # O trabalho é guardado com o nome da tarefa, para o humano recuperar ao desbloquear, e a
    # árvore volta ao último commit. Sem conseguir guardar, a rodada para em vez de limpar.
    ref="refs/harness/bloqueadas/$(basename "$(dirname "$queue")")/$tarefa/$sid"
    if ! guardado="$(guarda_trabalho "$ref" "trabalho de $tarefa, bloqueada na sessao $sid" 2>"$rascunho/guarda.err")"; then
      echo "ralph: não consegui guardar o trabalho de $tarefa — a rodada para, com a árvore como ficou." >&2
      cat "$rascunho/guarda.err" >&2
      encerra_sessao bloqueada "-"
      exit 1
    fi
    if [ -n "$guardado" ]; then
      echo "ralph: o trabalho de $tarefa ficou guardado em $ref, e a árvore voltou ao último commit."
      echo "  · para recuperar ao desbloquear: git cherry-pick --no-commit $ref && git reset -q"
      encerra_sessao bloqueada "-" "trabalho_guardado=$ref"
    else
      encerra_sessao bloqueada "-"
    fi

    # Duas bloqueadas seguidas na mesma rodada costumam ser uma só causa: a segunda dependia da
    # primeira de um jeito que o tasks.md não declara. Seguir só gastaria mais sessões nela.
    if [ "$bloqueou_na_anterior" -eq 1 ]; then
      echo "ralph: duas tarefas bloquearam em sequência — a rodada para."
      echo "ralph: é o sinal mais comum de uma dependência que o tasks.md não declara; confira as duas antes de rodar de novo."
      exit 1
    fi
    bloqueou_na_anterior=1
    continue
  fi

  if [ "$(git -C "$repo_root" rev-parse HEAD)" = "$head_before" ]; then
    # HEAD parado tem duas causas muito diferentes, e tratá-las igual esconde a única que
    # não é problema de código: o portão liberar o turno por infraestrutura ausente. Quem
    # sabe distinguir é o próprio portão, que anuncia o veredito antes de soltar.
    if grep -qs 'build-gate:.*INFRAESTRUTURA' "$log.log"; then
      echo "ralph: iteração $i liberada por infraestrutura, sem commit — ambiente, não código."
      encerra_sessao infra-portao "-"
      exit 2
    fi

    # Falha da camada de API é ambiente, não código — a mesma classe do veredito de
    # infraestrutura acima, e por isso o mesmo código de saída. O que muda é a mensagem:
    # nos dois casos o trabalho pode estar íntegro na árvore, e anunciar isso como tarefa
    # que falhou é o que leva alguém a refazer o que já está no disco.
    fim="$(classifica_fim "$log.jsonl" 2>/dev/null)"
    classe="$(printf '%s\n' "$fim" | sed -n '1p')"
    detalhe="$(printf '%s\n' "$fim" | sed -n '2p')"
    if [ "$classe" = "sem-inicio" ]; then
      echo "ralph: iteração $i — a sessão não chegou a começar (API), nada foi executado."
      # Sessão que morreu antes de começar não chega a emitir evento de fim, então não há
      # detalhe a mostrar; a contagem de novas tentativas fica no log da iteração.
      case "$detalhe" in
        *[!$'\t'-]*) printf '  · motivo registrado: %s\n' "$(printf '%s' "$detalhe" | tr '\t' ' ')" ;;
      esac
      echo "  · a fila está intacta; repita a rodada."
      encerra_sessao api-sem-inicio "$detalhe"
      exit 2
    fi
    if [ "$classe" = "cortada" ]; then
      echo "ralph: iteração $i — a sessão foi cortada no meio (API), sem chegar ao portão."
      printf '  · motivo registrado: %s\n' "$(printf '%s' "$detalhe" | tr '\t' ' ')"
      echo "  · o trabalho pode estar íntegro na árvore — confira antes de refazer."
      [ -n "$sid" ] && echo "  · sessão: $sid  (claude --resume $sid)"
      echo "  · marcadores de turno podem ter ficado; a próxima rodada exige árvore limpa."
      encerra_sessao api-cortada "$detalhe"
      exit 2
    fi

    # Nada casou: o fim não se declarou erro e houve trabalho de assistente. Continua sendo a
    # mensagem indistinta de antes, de propósito — atribuir à tarefa o que não foi diagnosticado
    # é o defeito que os dois ramos acima consertam, e ele voltaria aqui por um chute.
    echo "ralph: iteração $i não produziu commit (saída do claude: $st) — parando."
    encerra_sessao sem-commit "-"
    exit 1
  fi
  commit="$(git -C "$repo_root" log -1 --pretty=%h)"
  echo "  ✓ $(git -C "$repo_root" log -1 --pretty=%s)"
  echo "  · sessão: $sid  (claude --resume $sid)"
  echo "  · log: ${log#"$repo_root"/}.jsonl"
  encerra_sessao commit "$(git -C "$repo_root" log -1 --pretty=%s)" "commit=$commit"
  bloqueou_na_anterior=0
done

echo; echo "ralph: teto de $max iterações atingido."
