#!/usr/bin/env bash
# Laço de execução da fila. Uma tarefa por iteração, processo novo a cada volta.
set -uo pipefail

max="${1:-8}"
queue=".specify/tasks-fcg-notifications-fn.md"
stamp="$(date +%Y%m%d-%H%M%S)"
logdir="/tmp/ralph-$stamp"; mkdir -p "$logdir"
sessions="/tmp/ralph-sessoes.log"

prompt='Siga o contrato de leitura e a regra de seleção do contrato do repositório.
Execute exatamente uma tarefa: a próxima elegível. Não execute uma segunda.'

# Traduz o fluxo de eventos para texto legível.
#   -R  lê linha crua;  fromjson? descarta linha que não seja JSON válido
#   -j  não acrescenta quebra de linha — os tokens precisam sair colados
# As quebras são explícitas: os tokens saem sem nenhuma, as linhas de ferramenta
# e de resultado abrem e fecham com "\n".
render() {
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

echo "ralph: log em $logdir"

for i in $(seq 1 "$max"); do
  if ! awk '
      /^## /      { f=""; e="" }
      /^Fila: /   { f=$2 }
      /^Estado: / { e=$2 }
      f=="loop" && (e=="pendente" || e=="em-andamento") { found=1 }
      END { exit(found?0:1) }' "$queue"; then
    echo; echo "ralph: fila de laço concluída na iteração $i."; exit 0
  fi

  head_before="$(git rev-parse HEAD)"
  echo; echo "═══ iteração $i ═══"

  claude -p "$prompt (ralph $stamp · iteração $i)" \
      --permission-mode bypassPermissions \
      --model claude-opus-5 \
      --output-format stream-json --verbose --include-partial-messages \
      --debug-file "$logdir/iter-$i.log" \
    | tee "$logdir/iter-$i.jsonl" \
    | render
  st="${PIPESTATUS[0]}"

  sid="$(jq -Rrs --unbuffered '
      split("\n")[] | fromjson? // empty
      | select(.type=="system" and .subtype=="init") | .session_id' \
      "$logdir/iter-$i.jsonl" 2>/dev/null | head -1)"

  echo; echo "  ── gate ──"
  grep -h 'build-gate:\|^leak:' "$logdir/iter-$i.log" 2>/dev/null | tail -12 || true

  if grep -q '^Bloqueio:' "$queue"; then
    echo "ralph: tarefa bloqueada — desbloqueio é humano."; exit 1
  fi
  if [ "$(git rev-parse HEAD)" = "$head_before" ]; then
    # HEAD parado tem duas causas muito diferentes, e tratá-las igual esconde a única que
    # não é problema de código: o portão liberar o turno por infraestrutura ausente. Quem
    # sabe distinguir é o próprio portão, que anuncia o veredito antes de soltar.
    if grep -qs 'build-gate:.*INFRAESTRUTURA' "$logdir/iter-$i.log"; then
      echo "ralph: iteração $i liberada por infraestrutura, sem commit — ambiente, não código."
      exit 2
    fi
    echo "ralph: iteração $i não produziu commit (saída do claude: $st) — parando."; exit 1
  fi
  commit="$(git log -1 --pretty=%h)"
  echo "  ✓ $(git log -1 --pretty=%s)"
  echo "  · sessão: $sid  (claude --resume $sid)"
  printf '%s  %s  %s  %s\n' "$stamp-iter$i" "$sid" "$commit" "$(git log -1 --pretty=%s)" >> "$sessions"
done

echo; echo "ralph: teto de $max iterações atingido."