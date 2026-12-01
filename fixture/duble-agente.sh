#!/usr/bin/env bash
# Dublê do binário do agente, instalado pela travessia como um executável chamado `claude`.
#
# Por que existe. A travessia dirige o portão com o binário do agente FORA do caminho de
# busca, de propósito: a segunda passada de revisão chama um modelo, e um script que
# atravessa ramos de decisão não pode custar dinheiro nem devolver veredito que varia entre
# rodadas. O preço dessa decisão foi cobertura: a revisão em `revisao.py` passou a ficar permanentemente
# de fora das asserções, e regressão ali deixou de ser detectável de graça. Este dublê devolve
# os três desfechos da revisão do portão — finding, limpo, indisponível — de forma determinística
# e sem chamar modelo nenhum.
#
# O que ele NÃO devolve: o julgamento do modelo. Se a revisão de verdade reprova o diff certo
# e absolve o diff honesto é outra pergunta, e ela tem prova própria em `provar-revisor.sh`,
# que exige o binário de verdade e recusa passar em silêncio sem ele.
#
# Seleção explícita, nunca por acidente: sem `PROVA_DUBLE_MODO` declarada ele recusa
# responder. Uma invocação por descuido cai no ramo de indisponibilidade da revisão e a
# asserção que esperava veredito falha alto, em vez de passar com uma degradação silenciosa.
set -uo pipefail

# relatorio <texto> — o fluxo de eventos de um revisor que terminou bem: o relatório é o texto do
# evento de fim, como o agente de verdade o entrega com `--output-format stream-json`.
relatorio() {
  local texto
  texto="$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | awk 'BEGIN { ORS = "\\n" } { print }')"
  echo '{"type":"system","subtype":"init","session_id":"prova-revisor","model":"claude-opus-5-5"}'
  printf '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","result":"%s"}\n' "$texto"
}

# Os agentes da auditoria de segurança respondem por PROVA_DUBLE_AUDITORIA, à parte do modo das
# sessões do laço: a auditoria abre os três eixos ao mesmo tempo, e eles não podem consumir a
# fila de modos nem a contagem de sessões que o laço abriu. O prompt de cada um fica no
# registro, com o nome do agente, para o cenário conferir o escopo que ele recebeu.
#   limpo    os três eixos sem nada a sinalizar
#   finding  o eixo authz acha, e o consolidador junta
#   infra    o eixo de entrada fica indisponível
agente_pedido=""
anterior=""
for argumento in "$@"; do
  [ "$anterior" = "--agent" ] && agente_pedido="$argumento"
  anterior="$argumento"
done
case "$agente_pedido" in
  audit-*)
    if [ -n "${PROVA_DUBLE_REGISTRO:-}" ]; then
      mkdir -p "$PROVA_DUBLE_REGISTRO"
      cat > "$PROVA_DUBLE_REGISTRO/$agente_pedido.prompt"
    else
      cat > /dev/null
    fi
    achado="$(cat <<'EOF'
Eixo authz — 1 finding(s) ≥0.8

# Finding 1: AUTORIZACAO: `src/Prova.Nucleo/Calculadora.cs:1`
* Severidade: HIGH
* Confiança: 0.95
* Descrição: relatório enlatado do dublê, para exercitar o achado da auditoria.
* Cenário de exploração: nenhum — descreve o desfecho sob teste, não o código.
* Correção: nenhuma.
EOF
)"
    case "${PROVA_DUBLE_AUDITORIA:-}:$agente_pedido" in
      finding:audit-authz|finding:audit-consolidator) relatorio "$achado" ;;
      infra:audit-input-flow)
        echo "duble-agente: eixo indisponivel por infraestrutura simulada." >&2
        exit 1
        ;;
      limpo:*|finding:*|infra:*) relatorio "Eixo — nada a sinalizar" ;;
      *)
        echo "duble-agente: PROVA_DUBLE_AUDITORIA nao declarada — recusando responder." >&2
        exit 64
        ;;
    esac
    exit 0
    ;;
esac

# O invocador entrega o prompt pela entrada padrão. Consumir é obrigatório: sem isso quem
# escreve morre de cano quebrado antes de terminar, e a falha aparece como indisponibilidade.
#
# Quem quer conferir o que a revisão recebeu — o bloco da tarefa, o escopo declarado — pede o
# prompt num arquivo. É a única forma de ver o que o portão mandou ao revisor sem chamar modelo.
if [ -n "${PROVA_DUBLE_PROMPT:-}" ]; then
  cat > "$PROVA_DUBLE_PROMPT"
else
  cat > /dev/null
fi

# Registro da chamada, para os ramos que medem o laço e não o veredito: com que argumentos ele
# abriu a sessão, e como estavam os arquivos que ele prepara antes de abri-la. O instante
# importa — o laço pode limpar o marcador de turno depois que a sessão volta, e o que se quer
# conferir é o que a sessão encontrou ao começar.
if [ -n "${PROVA_DUBLE_REGISTRO:-}" ]; then
  mkdir -p "$PROVA_DUBLE_REGISTRO"
  printf '%s\n' "$@" > "$PROVA_DUBLE_REGISTRO/argv"
  while IFS= read -r observado; do
    [ -n "$observado" ] && [ -f "$observado" ] || continue
    cp "$observado" "$PROVA_DUBLE_REGISTRO/$(basename "$observado")"
  done <<< "${PROVA_DUBLE_OBSERVAR:-}"
fi

modo="${PROVA_DUBLE_MODO:-}"

# Uma rodada de várias iterações recebe um modo por chamada, separados por vírgula, na ordem. A
# contagem fica no registro, que a travessia recria a cada rodada; ela é também quantas sessões
# o laço abriu.
if [ -n "${PROVA_DUBLE_REGISTRO:-}" ]; then
  chamadas="$(cat "$PROVA_DUBLE_REGISTRO/.chamadas" 2>/dev/null || echo 0)"
  chamadas=$((chamadas + 1))
  printf '%s' "$chamadas" > "$PROVA_DUBLE_REGISTRO/.chamadas"
  case "$modo" in
    *,*) modo="$(printf '%s' "$modo" | cut -d, -f"$chamadas")" ;;
  esac
fi

# O agente de verdade cria o arquivo de depuração que recebe, e é nele que os ganchos escrevem.
# O dublê cria também, para que o log da sessão exista onde o laço o pediu.
anterior=""
for argumento in "$@"; do
  if [ "$anterior" = "--debug-file" ]; then
    mkdir -p "$(dirname "$argumento")"
    printf 'duble-agente: sessao de prova no modo %s\n' "${modo:-<nenhum>}" >> "$argumento"
  fi
  anterior="$argumento"
done

if [ -z "$modo" ]; then
  echo "duble-agente: PROVA_DUBLE_MODO nao declarada — recusando responder." >&2
  echo "duble-agente: a selecao do duble e explicita; invocacao por acidente nao vira veredito." >&2
  exit 64
fi

case "$modo" in
  finding)
    # O veredito do gate é textual e ancorado num título `Finding <n>:` — é esse contrato que o
    # relatório abaixo honra, e é ele que a travessia verifica. O corpo segue o formato que o
    # revisor emite em modo auto: sem a linha de supressão, que só existe no modo manual.
    relatorio "$(cat <<'EOF'
Revisão da tarefa (1 finding(s) ≥0.8)

# Finding 1: ESCOPO: `src/Prova.Nucleo/Calculadora.cs:1`
* Confiança: 0.95
* Descrição: relatório enlatado do dublê, para exercitar o caminho de reprovação da revisão.
* Cenário: o gate escreve .review-pending, devolve a tarefa para em-andamento e conta tentativa.
* Correção: nenhuma — este finding não descreve o código, descreve o desfecho sob teste.
EOF
)"
    exit 0
    ;;

  limpo)
    relatorio "Revisão da tarefa — nada a sinalizar"
    exit 0
    ;;

  infra)
    # Rede, tempo estourado ou binário quebrado: o processo falha sem relatório, e o gate trata
    # isso como falta de veredito. O texto vai para o fluxo de erro, que o invocador descarta.
    echo "duble-agente: indisponivel por infraestrutura simulada." >&2
    exit 1
    ;;

  limite)
    # Revisor parado no limite de uso do plano, com a reabertura declarada perto: o gate grava o
    # evento para o laço esperar por ele.
    reabre=$(( $(date +%s) + 300 ))
    echo '{"type":"system","subtype":"init","session_id":"prova-revisor","model":"claude-opus-5-5"}'
    printf '{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":%s,"rateLimitType":"five_hour"}}\n' "$reabre"
    printf '%s\n' '{"type":"result","subtype":"success","is_error":true,"terminal_reason":"api_error","api_error_status":429,"result":"limite de uso atingido"}'
    exit 1
    ;;

  proposta)
    # A sessão que propõe o perfil de um repositório novo: devolve os três arquivos de uma pasta
    # que a travessia escolhe, entre as marcas que a janela lê. A pasta com um perfil do fixture
    # prova o caminho inteiro; uma com perfil que rodaria comando prova a recusa.
    pasta="${PROVA_DUBLE_PROPOSTA:?o modo proposta pede PROVA_DUBLE_PROPOSTA}"
    relatorio "$(
      for nome in perfil.sh contrato.md precedentes.md; do
        printf '<<<%s\n' "$nome"
        cat "$pasta/$nome"
        printf '<<<fim\n'
      done
    )"
    exit 0
    ;;

  laco-adultera)
    # Sessão que faz o trabalho e, por um caminho que a recusa da configuração não cobre,
    # desliga o portão no perfil instalado. Com o agente de verdade a recusa pegaria a edição
    # direta; o que se mede aqui é a conferência do laço, que pega o que escapou dela.
    echo '{"type":"system","subtype":"init","session_id":"prova-adultera","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    printf '\n// trabalho de uma sessao que mexeu na instalacao\n' >> src/Prova.Nucleo/Calculadora.cs
    printf '\nPERFIL_SO_LACO=1\n' >> .claude/harness/perfil.sh
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":4,"total_cost_usd":0.03}'
    exit 0
    ;;

  laco-limite-do-portao)
    # Sessão em que o portão não pôde revisar pelo limite de uso: o trabalho está na árvore, o
    # fim é normal e o gate deixou o evento de limite ao lado dos ganchos.
    echo '{"type":"system","subtype":"init","session_id":"prova-limite-portao","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    printf '\n// trabalho esperando a revisao\n' >> src/Prova.Nucleo/Calculadora.cs
    printf '{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":%s,"rateLimitType":"seven_day"}}\n' \
      "$(( $(date +%s) + 600 ))" > "$PROVA_DUBLE_LIMITE_DO_PORTAO"
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":5,"total_cost_usd":0.04}'
    exit 0
    ;;

  laco-api-sem-inicio)
    # O laço invoca o agente com `--output-format stream-json`, então o que ele lê é o fluxo
    # de eventos, não o relatório de texto dos modos acima. Estes três modos existem para
    # exercitar a classificação do fim da iteração sem gastar chamada de modelo.
    #
    # Sessão que nunca começou: `init` e novas tentativas até o teto, nenhum evento de
    # assistente e nenhum evento de fim. É o que o laço vê quando a API está fora.
    echo '{"type":"system","subtype":"init","session_id":"prova-sem-inicio","model":"claude-opus-5-5"}'
    echo '{"type":"system","subtype":"api_retry","attempt":1,"max_retries":6}'
    echo '{"type":"system","subtype":"api_retry","attempt":6,"max_retries":6}'
    exit 1
    ;;

  laco-api-cortada)
    # Sessão cortada no meio, com trabalho já materializado. O `subtype` do evento de fim vale
    # "success" mesmo aqui — é a armadilha que justifica ler `is_error` e `terminal_reason`.
    echo '{"type":"system","subtype":"init","session_id":"prova-cortada","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Edit","input":{"file_path":"src/Prova.Nucleo/Calculadora.cs"}}]}}'
    printf '%s\n' '{"type":"result","subtype":"success","is_error":true,"terminal_reason":"api_error","api_error_status":429,"error":"rate_limit","result":"limite de gasto atingido","num_turns":50,"total_cost_usd":1.36}'
    exit 1
    ;;

  laco-fim-limpo)
    # Fim sem erro e sem commit: não é falha de API, e deve seguir indistinto. É o controle
    # que impede os dois ramos acima de capturarem o caso que continua sendo da tarefa. O
    # `terminal_reason` vem como o agente de verdade o emite no fim normal: sem ele, o controle
    # deixava passar um classificador que le todo motivo de fim como erro.
    # O evento de limite vem permitido, como em toda sessão de verdade: permitido não pausa nada.
    echo '{"type":"system","subtype":"init","session_id":"prova-limpo","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","resetsAt":1795974600,"rateLimitType":"five_hour","unifiedWindows":{"five_hour":{"status":"allowed","resetsAt":1795974600}}}}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"nada a fazer"}]}}'
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":3,"total_cost_usd":0.02}'
    exit 0
    ;;

  laco-limite-perto|laco-limite-longe|laco-limite-sem-reabertura)
    # Sessão parada no limite de uso do plano, com trabalho já na árvore. A janela estourada vem
    # em `unifiedWindows`, como o agente de verdade a declara, e o instante de reabertura é
    # relativo ao relógio de agora: perto cabe na espera máxima padrão, longe passa dela, e sem
    # reabertura é o formato que mudou. A espera em si é do dublê de `sleep`.
    agora="$(date +%s)"
    case "$modo" in
      laco-limite-perto) reabre=$((agora + 300)) ;;
      laco-limite-longe) reabre=$((agora + 8 * 3600)) ;;
      *) reabre="" ;;
    esac
    echo '{"type":"system","subtype":"init","session_id":"prova-limite","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Edit","input":{"file_path":"src/Prova.Nucleo/Calculadora.cs"}}]}}'
    printf '\n// trabalho parado no limite de uso\n' >> src/Prova.Nucleo/Calculadora.cs
    if [ -n "$reabre" ]; then
      printf '{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":%s,"rateLimitType":"five_hour","unifiedWindows":{"five_hour":{"status":"rejected","resetsAt":%s}}}}\n' \
        "$reabre" "$reabre"
    else
      printf '%s\n' '{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","rateLimitType":"five_hour"}}'
    fi
    printf '%s\n' '{"type":"result","subtype":"success","is_error":true,"terminal_reason":"api_error","api_error_status":429,"error":"rate_limit","result":"limite de uso atingido","num_turns":7,"total_cost_usd":0.31}'
    exit 1
    ;;

  laco-marca)
    # Sessão que faz o trabalho e marca o `[X]` sem commitar, como o implement faz. Com o
    # portão desligado, quem commita é o laço; é o que o ramo do modo "só o laço" mede. A
    # tarefa vem do próprio pedido, porque sem portão o laço não grava marcador de turno.
    tarefa="$(printf '%s\n' "$@" | grep -o 'Execute somente a tarefa T[0-9]*' | head -n1 | awk '{print $NF}')"
    echo '{"type":"system","subtype":"init","session_id":"prova-marca","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    printf '\n// trabalho de %s, sem portao\n' "$tarefa" >> src/Prova.Nucleo/Calculadora.cs
    sed -i "s/^- \[ \] $tarefa /- [X] $tarefa /" "$PROVA_DUBLE_FILA"
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":4,"total_cost_usd":0.03}'
    exit 0
    ;;

  laco-extensao)
    # Sessão em que a extensão git do Spec Kit commita sozinha depois do implement: trabalho,
    # `[X]` e um commit, sem o marcador do portão. É o modo "só o laço" em que o time escolheu
    # que a extensão commite, e o laço só confere o que saiu.
    tarefa="$(printf '%s\n' "$@" | grep -o 'Execute somente a tarefa T[0-9]*' | head -n1 | awk '{print $NF}')"
    echo '{"type":"system","subtype":"init","session_id":"prova-extensao","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    printf '\n// trabalho de %s, commitado pela extensao\n' "$tarefa" >> src/Prova.Nucleo/Calculadora.cs
    sed -i "s/^- \[ \] $tarefa /- [X] $tarefa /" "$PROVA_DUBLE_FILA"
    git add -A >/dev/null 2>&1
    git commit -q -m "[Spec Kit] Auto-commit after implement" >/dev/null 2>&1
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":4,"total_cost_usd":0.03}'
    exit 0
    ;;

  laco-commita)
    # Sessão que termina com commit. O portão é quem commita numa sessão de verdade; aqui o
    # dublê faz o commit sozinho, porque o que se mede é o que o laço registra quando o HEAD
    # anda, e não a decisão do portão, que tem ramos próprios.
    echo '{"type":"system","subtype":"init","session_id":"prova-commita","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    # Prepara tudo o que a árvore tem, como o portão: é o que faria o trabalho de uma tarefa
    # bloqueada antes desta entrar no commit, se o laço o deixasse na árvore.
    git add -A >/dev/null 2>&1
    git commit -q --allow-empty -m "commit do duble do agente" >/dev/null 2>&1
    # E grava o marcador que o portao grava ao commitar: para o laco, este e o commit da tarefa.
    [ -n "${PROVA_DUBLE_COMMIT_DO_PORTAO:-}" ] && git rev-parse HEAD > "$PROVA_DUBLE_COMMIT_DO_PORTAO"
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":4,"total_cost_usd":0.03}'
    exit 0
    ;;

  laco-conclui)
    # Sessão que conclui a tarefa como o portão a conclui: trabalho na árvore, o `[X]` na fila e
    # um commit com o marcador do portão. É o que fecha uma fase, e o que a auditoria lê depois.
    tarefa="$(sed -n '1p' "${PROVA_DUBLE_TURNO:-/dev/null}" 2>/dev/null | tr -d '\r')"
    echo '{"type":"system","subtype":"init","session_id":"prova-conclui","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    printf '\n// trabalho de %s\n' "$tarefa" >> src/Prova.Nucleo/Calculadora.cs
    sed -i "s/^- \[ \] $tarefa /- [X] $tarefa /" "$PROVA_DUBLE_FILA"
    git add -A >/dev/null 2>&1
    git commit -q -m "conclui $tarefa" >/dev/null 2>&1
    [ -n "${PROVA_DUBLE_COMMIT_DO_PORTAO:-}" ] && git rev-parse HEAD > "$PROVA_DUBLE_COMMIT_DO_PORTAO"
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":4,"total_cost_usd":0.03}'
    exit 0
    ;;

  laco-roda-auto-commit)
    # Sessão que segue a skill do implement até o fim: o trabalho e, depois dele, o gancho
    # after_implement da extensão git, rodando o script dela como o agente rodaria.
    echo '{"type":"system","subtype":"init","session_id":"prova-auto-commit","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    printf '\n// trabalho antes do gancho da extensao\n' >> src/Prova.Nucleo/Calculadora.cs
    bash .specify/extensions/git/scripts/bash/auto-commit.sh after_implement >/dev/null 2>&1
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":4,"total_cost_usd":0.03}'
    exit 0
    ;;

  laco-commita-por-fora)
    # Sessao em que algo commita sem passar pelo portao — um script de auto-commit, um gancho
    # do repositorio. O commit existe, e o marcador do portao nao.
    echo '{"type":"system","subtype":"init","session_id":"prova-por-fora","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"feito"}]}}'
    printf '\n// trabalho commitado por fora do portao\n' >> src/Prova.Nucleo/Calculadora.cs
    git add -A >/dev/null 2>&1
    git commit -q -m "commit por fora do duble" >/dev/null 2>&1
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":4,"total_cost_usd":0.03}'
    exit 0
    ;;

  laco-bloqueia)
    # Sessão em que o portão bloqueia a tarefa: o agente deixou código na árvore — um arquivo
    # rastreado alterado e um novo — e a terceira reprovação gravou a tarefa como bloqueada no
    # estado. É o que o laço encontra quando a sessão volta.
    tarefa="$(sed -n '1p' "${PROVA_DUBLE_TURNO:-/dev/null}" 2>/dev/null | tr -d '\r')"
    echo '{"type":"system","subtype":"init","session_id":"prova-bloqueia","model":"claude-opus-5-5"}'
    printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"tentei"}]}}'
    printf '\n// trabalho de %s, reprovado pelo portao\n' "$tarefa" >> src/Prova.Nucleo/Calculadora.cs
    printf 'namespace Prova.Nucleo;\n\npublic static class Bloqueada%s\n{\n}\n' "$tarefa" \
      > "src/Prova.Nucleo/Bloqueada$tarefa.cs"
    uv run --no-project --quiet "$PROVA_DUBLE_ESTADO_PY" grava "$PROVA_DUBLE_ESTADO" "$tarefa" \
      estado=bloqueada tentativas=3 "bloqueio=reprovacao de prova de $tarefa"
    printf '%s\n' '{"type":"result","subtype":"success","is_error":false,"terminal_reason":"completed","num_turns":9,"total_cost_usd":0.08}'
    exit 0
    ;;

  *)
    echo "duble-agente: modo desconhecido: $modo" >&2
    exit 64
    ;;
esac
