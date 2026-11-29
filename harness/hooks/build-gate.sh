#!/usr/bin/env bash
# Stop — portao de fim de turno: build, estilo, teste, revisao e commit por tarefa.
#
# Ao fim do turno do agente, nesta ordem:
#   * reentrancia da revisao          → libera sem reexecutar (a chamada aninhada nao e um turno).
#   * nenhum marcador                 → sai em silencio (o turno nao tocou codigo nem fila).
#   * marcador sem solution no repo   → remove marcadores e sai (o harness precede o scaffold).
#   * turno sem nada a preparar       → conta tentativa sem executar etapa nenhuma.
#   * marcador + solution presente    → resolve projetos afetados e roda:
#       1. as etapas do portao declaradas no perfil, na ordem, parando na primeira vermelha;
#       2. as suites de teste selecionadas pelo perfil;
#       3. fechamento da tarefa, varredura de vazamento, revisao e commit.
#
# Dois marcadores distintos governam o turno. `.build-pending` lista os caminhos de codigo
# editados e dirige a selecao de teste. `.turn-task` guarda o id da tarefa em andamento e
# dirige o fechamento e o commit. Um turno pode ter um sem o outro: tarefa que so produz
# infraestrutura declarada nao deixa caminho de codigo, mas ainda precisa fechar e commitar.
#
# Os marcadores sao arquivos do repositorio, e o turno e de uma sessao. `.turn-task` registra
# de qual sessao ele veio, e este portao so exerce autoridade sobre o turno que a sessao
# corrente reivindica. Diante de marcador alheio ele LIBERA e avisa — nunca prende, e nunca
# apaga o que nao e seu. As duas metades sao a mesma regra: prender uma conversa que nao
# pediu nada e pior que soltar um turno sem commit, porque o turno sem commit deixa o
# trabalho integro na arvore e diz por que; e a limpeza de um marcador alheio destroi o turno
# vivo de quem esta trabalhando.
#
# Classificacao de falha (vale para toda etapa): falha de infraestrutura — restore, DNS,
# daemon de contentor, timeout — NAO e culpa do agente: sai com 1, com mensagem clara, e
# larga o marcador. Falha de compilacao ou de assercao sai com 2 e mantem o marcador, para
# o agente corrigir e o proximo Stop reverificar. Erro real de codigo nunca e mascarado
# como infra: marcador de compilador e de framework de teste forcam o veredito "codigo".
#
# Semantica resultante: estados intermediarios quebrados durante o turno sao permitidos; o
# agente so nao pode encerrar um turno que tocou codigo com o portao vermelho.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
flag="$here/.build-pending"
turn_task_file="$here/.turn-task"
reentry_file="$here/.stop-reentradas"

# shellcheck source=lib-json.sh
. "$here/lib-json.sh"
# shellcheck source=lib-profile.sh
. "$here/lib-profile.sh"
perfil_exige "$here"
# shellcheck source=lib-tasks.sh
. "$here/lib-tasks.sh"
# shellcheck source=lib-gitleaks.sh
. "$here/lib-gitleaks.sh"
# shellcheck source=lib-turno.sh
. "$here/lib-turno.sh"

input="$(cat)"
stop_hook_active="$(json_bool "$input" '.stop_hook_active' stop_hook_active)"
# Ancorado no topo: `session_id` e campo da carga, e um homonimo aninhado nao serve.
session_id="$(json_string "$input" '.session_id' session_id . 2>/dev/null || true)"

# De quem e o marcador que esta no disco. Respondido uma vez, antes de qualquer decisao, para
# que toda saida abaixo — inclusive as que limpam — parta da mesma resposta.
turno_proprio=1
turno_e_meu "$turn_task_file" "$session_id" || turno_proprio=0

# limpa_marcadores — apaga o que pertence a este turno, e so isso.
#
# `.build-pending` e `.turn-task` sao do turno registrado; `.stop-reentradas` e o orcamento de
# reverificacao deste processo, e some sempre. Antes esta limpeza era um `rm -f` dos tres em
# quatro pontos diferentes, sem perguntar de quem eram: a sessao que estourava o proprio teto
# de reentradas se libertava destruindo o marcador de outra, e com ele a selecao de escopo e a
# contagem de tentativas da tarefa que aquela outra estava executando.
limpa_marcadores() {
  rm -f "$reentry_file"
  [ "$turno_proprio" -eq 1 ] || return 0
  rm -f "$flag" "$turn_task_file"
}

# limpa_codigo — apaga so o marcador de codigo, e so se for deste turno. Serve as saidas que
# largam `.turn-task` de proposito, para o proximo Stop reencontrar a tarefa a fechar.
limpa_codigo() {
  rm -f "$reentry_file"
  [ "$turno_proprio" -eq 1 ] || return 0
  rm -f "$flag"
}

# Se o harness matar este processo no meio (por exemplo o teto de tempo do gancho de Stop
# estourando durante build, teste ou revisao), os marcadores ficariam presos indicando um
# turno que nunca terminou de verdade. Um exit normal do script preserva os marcadores de
# proposito quando ha trabalho pendente a retomar; so a morte por sinal externo justifica
# apaga-los — e mesmo ai, so os do proprio turno.
trap 'limpa_marcadores' TERM INT HUP

# ---- Guardas (a ordem importa), antes de qualquer resolucao ----------------------------

# Reentrancia entre processos. A etapa de revisao invoca outro agente no mesmo diretorio de
# projeto, que carrega este mesmo gancho de Stop e reentraria aqui ao terminar: cada nivel
# refaria portao e revisao, sem fundo. O sinalizador de sessao vale false na invocacao
# aninhada, entao nao serve de guarda — a marca vem por ambiente. Sai sem tocar nos
# marcadores: quem os consome e o gate de fora, ainda em execucao.
if [ "${RALPH_IN_REVIEW:-}" = "1" ]; then
  echo "build-gate: invocacao aninhada pela revisao — liberando sem reexecutar o portao." >&2
  exit 0
fi

# Valvula de escape declarada, para a sessao reconhecidamente conversacional. Quem abre uma
# conversa num repositorio instalado para perguntar, ler ou revisar nao esta cumprindo tarefa
# de fila, e nao ha turno para o portao verificar. O vinculo por sessao ja cobre o caso comum
# sozinho; esta variavel cobre o que ele nao alcanca — a sessao que de fato editou codigo e
# ainda assim nao quer o portao, que sem ela precisaria apagar marcador a mao.
#
# Sai sem tocar nos marcadores, pela mesma razao da guarda acima: o turno de quem os gravou
# pode continuar vivo, e liberar-se nao autoriza destruir o estado alheio.
if [ -n "${RALPH_SEM_PORTAO:-}" ]; then
  echo "build-gate: RALPH_SEM_PORTAO declarado — sessao conversacional, liberando sem portao." >&2
  exit 0
fi

# Marcador de outra sessao. O turno corrente nao o gravou, entao a tarefa que ele nomeia nao e
# deste turno: verificar o fechamento dela aqui cobraria desta conversa o trabalho de outra, e
# o gancho passaria a instruir o agente contra a instrucao explicita de quem esta na conversa.
#
# LIBERA e avisa, e o aviso diz de onde o marcador veio e como adotar o turno, porque o caso
# legitimo existe — a sessao que retoma um trabalho interrompido. Reivindicar e ato humano de
# uma linha, e nao acontece por acidente.
if [ "$turno_proprio" -eq 0 ]; then
  echo "build-gate: o marcador de turno e da sessao $(turno_sessao "$turn_task_file")," >&2
  echo "build-gate: e esta e a sessao ${session_id:-<sem id>} — liberando sem rodar o portao." >&2
  echo "build-gate: nada foi apagado; o turno da outra sessao continua intacto." >&2
  echo "build-gate: para adotar o turno, regrave o marcador com o id desta sessao em" >&2
  echo "build-gate: $turn_task_file (tarefa na primeira linha, sessao na segunda)." >&2
  rm -f "$reentry_file"
  exit 0
fi

# Segunda parada do mesmo turno. Antes, esta guarda liberava o turno sem build, sem estilo,
# sem teste, sem revisao e sem commit, apagando os dois marcadores. O efeito era que a
# primeira reprovacao encerrava a rodada: a correcao do agente nunca era verificada, a
# contagem de tentativas nunca passava de um, o teto de bloqueio ficava inalcancavel, e o
# laco parava logo depois por falta de commit.
#
# Agora a segunda parada REVERIFICA. O que impede o laco dentro do turno e um teto proprio
# de reentradas, alem do teto de tentativas que ja bloqueia a tarefa. Ao estourar, o turno e
# liberado alto, sem commit — que e o pior caso antigo, agora como excecao e nao como regra.
#
# A reverificacao declara o estado dos dois marcadores. Se um deles nao sobreviver ate aqui, a
# reverificacao roda cega: sem `.build-pending` o escopo afetado fica desconhecido e a selecao
# de suite deixa de valer, e sem `.turn-task` o fechamento e o commit por tarefa sao pulados
# por inteiro. Os dois casos terminam em turno liberado sem commit, e nada mais no fluxo diz
# qual dos dois aconteceu.
marcador_estado() { [ -f "$1" ] && printf 'presente' || printf 'ausente'; }

if [ "$stop_hook_active" = "true" ]; then
  reentradas=0
  [ -f "$reentry_file" ] && reentradas="$(cat "$reentry_file" 2>/dev/null || echo 0)"
  reentradas=$((reentradas + 1))
  printf '%s' "$reentradas" > "$reentry_file"
  if [ "$reentradas" -gt "${PERFIL_REENTRADA_TETO:-6}" ]; then
    echo "build-gate: ${reentradas} reverificacoes no mesmo turno — teto atingido, liberando." >&2
    echo "build-gate: nada foi commitado; a tarefa continua como esta na fila." >&2
    limpa_marcadores
    exit 0
  fi
  echo "build-gate: segunda parada do turno — reverificando o portao (${reentradas})." >&2
  echo "build-gate: marcadores na reverificacao — .build-pending: $(marcador_estado "$flag"), .turn-task: $(marcador_estado "$turn_task_file")." >&2
else
  # Primeira parada do turno: o orcamento de reverificacao comeca do zero.
  #
  # O contador so era removido em algumas saidas, e nenhuma delas era o inicio de um turno.
  # Fora dessas, ele sobrevivia ao turno que o gastou e ao processo que o escreveu: o turno
  # seguinte — e a sessao seguinte — herdava a conta pela metade e era liberado cedo, com o
  # mesmo sintoma se comportando diferente em cada conversa. O contador e do turno, e o unico
  # lugar que sabe que um turno comecou e este.
  rm -f "$reentry_file"
fi

# Nenhum dos dois marcadores → o turno nao tocou codigo nem fila. Custo zero. O registro da
# tarefa sozinho ja basta para seguir: um turno que so escreveu infraestrutura declarada
# ainda tem tarefa a fechar e commitar.
if [ ! -f "$flag" ] && [ ! -f "$turn_task_file" ]; then
  rm -f "$reentry_file"
  exit 0
fi

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || printf '%s' "$here")"

# ---- Alvo de build ---------------------------------------------------------------------
# O perfil pode declarar o alvo. Sem declaracao, descobre: primeiro os arquivos rastreados,
# depois uma varredura do sistema de arquivos, caso o scaffold ainda nao esteja commitado.
# As duas passagens procuram uma solution antes de qualquer projeto isolado, porque a busca
# devolve um .csproj de subpasta antes da solution da raiz, e construir esse projeto sozinho
# deixaria o resto sem verificacao.
find_target() {
  local pattern="$1"
  git -C "$repo_root" ls-files 2>/dev/null | grep -E "$pattern" | head -n1
}
solution=""
if [ -n "${PERFIL_ALVO:-}" ] && [ -e "$repo_root/$PERFIL_ALVO" ]; then
  solution="$repo_root/$PERFIL_ALVO"
else
  solution="$(find_target '\.(slnx|sln)$' || true)"
  [ -n "$solution" ] || solution="$(find_target '\.csproj$' || true)"
  [ -n "$solution" ] && solution="$repo_root/$solution"
  if [ -z "$solution" ]; then
    solution="$(find "$repo_root" -type f \( -name '*.slnx' -o -name '*.sln' \) \
      -not -path '*/.claude/*' 2>/dev/null | head -n1 || true)"
  fi
  if [ -z "$solution" ]; then
    solution="$(find "$repo_root" -type f -name '*.csproj' \
      -not -path '*/.claude/*' 2>/dev/null | head -n1 || true)"
  fi
fi
# Marcador presente mas nenhuma solution ainda → o harness vive antes do scaffold.
if [ -z "$solution" ]; then
  limpa_codigo
  exit 0
fi

# ---- Camada de fila (degrada com graca quando a fila nao existe) ------------------------
# Com a fila presente, o gate conta tentativas, exige fechamento de tarefa e commita por
# tarefa. Sem fila, tudo abaixo fica inerte e o gate age so como portao.
#
# A fila e o tasks.md da feature que o Spec Kit aponta, lido pelo `fila.py` atraves do `uv`.
# Sem o `uv` com um turno de tarefa registrado, o portao retem em vez de cair para portao
# simples: seguir sem a camada de fila e fechar o turno sem contar tentativa nem conferir a
# tarefa, e o que segue e um laco que commita sozinho.
if [ -f "$turn_task_file" ] && ! fila_disponivel; then
  echo "build-gate: uv nao esta no caminho de busca — a fila do Spec Kit nao pode ser lida." >&2
  echo "build-gate: turno retido; isto e dependencia de ambiente, nao correcao de codigo." >&2
  echo "build-gate: instale com 'winget install astral-sh.uv', 'brew install uv' ou o" >&2
  echo "build-gate: instalador de https://docs.astral.sh/uv/." >&2
  exit 2
fi

queue=""
queue="$(tasks_file 2>/dev/null || true)"

# Fila fora do template com turno de tarefa registrado: o portao nao adivinha qual linha e a
# tarefa do turno. Fechar ou commitar a partir de uma leitura chutada e pior que parar.
if [ -n "$queue" ] && [ -f "$turn_task_file" ] && ! fila_erro="$(tasks_valida 2>&1)"; then
  echo "build-gate: o tasks.md da feature nao pode ser lido — $fila_erro" >&2
  echo "build-gate: turno retido; corrija o tasks.md para o formato do Spec Kit." >&2
  exit 2
fi

# A tarefa do turno e a que o laco escolheu e gravou em .turn-task antes de abrir a sessao. Ela
# e o alvo da contagem de tentativas, do fechamento e do commit. O gate so le esse registro;
# quem grava e o laco. Sem registro, o turno nao e de tarefa — uma conversa aberta no
# repositorio, por exemplo — e o gate age so como portao, mesmo que o estado do laco tenha uma
# tarefa em andamento de uma rodada anterior: essa tarefa nao e desta sessao.
turn_task=""
if [ -n "$queue" ]; then
  turn_task="$(turno_tarefa "$turn_task_file")"
fi

# A camada de fila so age sobre tarefa de laco. Tarefa manual ou ausencia de tarefa deixam
# o gate inerte: sem tentativa, sem fechamento, sem commit — como se nao houvesse fila.
turn_loop=0
[ -n "$turn_task" ] && [ "$(task_queue "$queue" "$turn_task")" = "loop" ] && turn_loop=1

# ---- Helpers ---------------------------------------------------------------------------

# classify_failure <saida> → imprime "infra" ou "code".
# Erro real de codigo — compilacao ou assercao — sempre vence, entao um solucos de rede
# impresso ao lado de um erro de compilacao genuino ainda e tratado como codigo.
# Precedencia: os banners que qualquer teste vermelho imprime ficam DE FORA do teste de
# codigo de proposito. Inclui-los tornava o ramo de infra inalcancavel para falha de teste
# e classificava banco local ausente como culpa do agente. O que distingue assercao real e
# o marcador do framework, nao o banner.
classify_failure() {
  local out="$1"
  if printf '%s' "$out" | grep -qE 'error CS[0-9]'; then echo code; return; fi
  if printf '%s' "$out" | grep -qE 'Assert\.|Xunit\.Sdk'; then echo code; return; fi
  # Os padroes de contentor cobrem as duas frases: a do cliente de linha de comando em
  # sistema Unix e a da biblioteca de contentores sobre canal nomeado no Windows.
  if printf '%s' "$out" | grep -qiE \
      'NU1301|NU1101|No such host is known|Temporary failure in name resolution|Name or service not known|Cannot connect to the Docker daemon|Is the docker daemon running|error during connect|Timed out waiting for container|container .* (timed out|timeout)|DockerUnavailableException|Docker is either not running|Failed to connect to Docker endpoint|docker_engine'; then
    echo infra; return
  fi
  echo code
}

# reter_ou_bloquear <resumo> — caminho unico de reprovacao com veredito de codigo.
# Conta a tentativa quando ha tarefa de laco em andamento e decide entre reter o turno e
# bloquear a tarefa. Build, estilo, teste, vazamento e revisao passam todos por aqui: um so
# lugar sabe o que a enesima falha significa.
reter_ou_bloquear() {
  local resumo="$1" alvo="" rc
  [ "$turn_loop" -eq 1 ] && alvo="$turn_task"
  if [ -z "$alvo" ]; then
    exit 2
  fi
  registrar_tentativa "$queue" "$alvo" "$resumo"; rc=$?
  if [ "$rc" -eq 10 ]; then
    echo "build-gate: ${alvo} atingiu ${PERFIL_TENTATIVAS_TETO:-3} tentativas — marcada como bloqueada; liberando o turno." >&2
    limpa_marcadores
    exit 0
  fi
  echo "build-gate: ${alvo} tentativa $(task_field "$queue" "$alvo" Tentativas)/${PERFIL_TENTATIVAS_TETO:-3}." >&2
  exit 2
}

# report_failure <etapa> <saida> — emite no stderr e sai com 1 (infra) ou 2 (codigo).
report_failure() {
  local stage="$1" out="$2" verdict resumo
  verdict="$(classify_failure "$out")"
  if [ "$verdict" = "infra" ]; then
    echo "build-gate: ${stage} FALHOU — INFRAESTRUTURA (não é código): restore/DNS/Docker/timeout." >&2
    echo "build-gate: liberando o turno (exit 1) e largando o marcador; não é culpa do agente." >&2
    printf '%s\n' "$out" >&2
    limpa_codigo
    exit 1
  fi
  echo "build-gate: ${stage} FALHOU — turno retido até ficar verde." >&2
  printf '%s\n' "$out" >&2
  resumo="$(printf '%s' "$out" | grep -E 'error CS[0-9]|Assert\.|Failed!  -|\[FAIL\]' | head -n1)"
  [ -n "$resumo" ] || resumo="$stage falhou repetidamente"
  reter_ou_bloquear "$resumo"
}

# _canon <caminho> — normaliza separador e resolve "." e ".." sem tocar no disco.
# Serve para comparar caminho vindo da busca com caminho vindo de referencia de projeto,
# que chega com separador invertido e relativo ao diretorio do projeto que referencia.
_canon() {
  printf '%s' "$1" | tr '\\' '/' | awk '
    {
      n = split($0, p, "/")
      c = 0
      for (i = 1; i <= n; i++) {
        if (p[i] == "" && i > 1) continue
        if (p[i] == ".") continue
        if (p[i] == "..") { if (c > 0) c--; continue }
        out[++c] = p[i]
      }
      s = out[1]
      for (i = 2; i <= c; i++) s = s "/" out[i]
      print s
    }'
}

# _refs_diretas <csproj> — imprime os caminhos absolutos referenciados pelo projeto.
_refs_diretas() {
  local proj="$1" dir inc
  dir="$(dirname "$proj")"
  grep -oE '<ProjectReference[^>]*Include="[^"]+"' "$proj" 2>/dev/null \
    | sed -E 's/.*Include="([^"]+)".*/\1/' \
    | while IFS= read -r inc; do
        [ -n "$inc" ] || continue
        _canon "$dir/$(printf '%s' "$inc" | tr '\\' '/')"
        printf '\n'
      done
}

# _fecho_referencias <csproj> — imprime o fecho transitivo de referencias do projeto,
# inclusive ele proprio. Uma suite de integracao costuma referenciar so o projeto de
# entrada; sem o fecho, editar o dominio nao selecionaria essa suite.
_fecho_referencias() {
  local raiz="$1" fila=() vistos=() atual r ja
  fila+=("$(_canon "$raiz")")
  while [ "${#fila[@]}" -gt 0 ]; do
    atual="${fila[0]}"; fila=("${fila[@]:1}")
    ja=""
    for r in "${vistos[@]:-}"; do [ "$r" = "$atual" ] && ja=1 && break; done
    [ -n "$ja" ] && continue
    vistos+=("$atual")
    [ -f "$atual" ] || continue
    while IFS= read -r r; do
      [ -n "$r" ] && fila+=("$r")
    done < <(_refs_diretas "$atual")
  done
  printf '%s\n' "${vistos[@]:-}"
}

# ---- Ha o que verificar? ---------------------------------------------------------------
# Esta pergunta vinha DEPOIS de rodar tudo: o "nada preparado para commit" mora la embaixo,
# dentro do ramo da tarefa concluida. Um turno que nao editou arquivo nenhum tambem nao deixa
# marcador de codigo, entao o escopo afetado fica desconhecido e a selecao de suite degrada
# para o conjunto inteiro — o portao paga a solution completa e todas as suites declaradas
# para decidir sobre um diff vazio. O pior caso de custo deixa de ser a tarefa maior e passa
# a ser o turno que nao produziu nada.
#
# O filtro e `caminho_ignoravel`, o mesmo que decide o que o portao prepara para commit e o
# que a pre-condicao de arvore limpa aceita encontrar: saida de compilacao e os diretorios do
# harness nunca virariam commit, entao encontra-los nao e ter o que commitar.
nada_a_preparar() {
  local linha caminho
  while IFS= read -r linha; do
    [ -n "$linha" ] || continue
    caminho="${linha:3}"
    caminho="${caminho%/}"
    caminho_ignoravel "$caminho" && continue
    return 1
  done < <(git -C "$repo_root" status --porcelain 2>/dev/null)
  return 0
}

if [ ! -f "$flag" ] && nada_a_preparar; then
  echo "build-gate: sem marcador de codigo, sem alteracao preparavel — nada a verificar nem a commitar." >&2
  echo "build-gate: nenhuma etapa do portao foi executada." >&2
  # Conta tentativa em vez de liberar. Turno vazio e turno que falhou, e liberar aqui deixaria
  # o teto de tentativas inalcancavel justamente para a tarefa que o agente nao consegue
  # cumprir — que e a que precisa bloquear. O resumo diz que o portao nao chegou a rodar, para
  # que a linha de Bloqueio distinga este motivo de uma reprovacao de build, estilo ou teste.
  #
  # Ponto cego assumido: decidindo antes de qualquer comando, este caminho nunca observa a
  # assinatura de falha de ambiente, entao nunca classifica o turno como infraestrutura. Turno
  # que nao produziu nada porque o ambiente estava quebrado conta tentativa como se fosse do
  # agente.
  reter_ou_bloquear "turno encerrado sem alteracao preparavel; o portao nao chegou a rodar"
fi

# ---- Projetos afetados (so para selecao de teste) --------------------------------------
# Para cada caminho registrado, sobe ate a raiz do repositorio e toma o nivel de diretorio
# mais proximo que tenha algum .csproj. Caminho que nao resolve marca o escopo como
# desconhecido, e escopo desconhecido roda todas as suites declaradas.

affected=()
scope_unknown=0

add_unique() {
  local item="$1" e
  for e in "${affected[@]:-}"; do [ "$e" = "$item" ] && return; done
  affected+=("$item")
}

if [ ! -f "$flag" ]; then
  scope_unknown=1
fi

while IFS= read -r raw; do
  [ -n "$raw" ] || continue
  # Normaliza separador vindo do caminho registrado pelo marcador, e ancora na raiz do
  # repositorio quando o caminho registrado e relativo. Sem a ancoragem, o caminho afetado
  # e o caminho da suite ficam em sistemas de coordenadas diferentes e a comparacao do modo
  # por referencia nunca casa — verde com a suite certa nunca selecionada.
  p="${raw//\\//}"
  case "$p" in
    /*|?:/*) ;;
    *) p="$repo_root/$p" ;;
  esac
  dir="$(dirname "$p")"
  found=""
  while :; do
    for cs in "$dir"/*.csproj; do
      [ -e "$cs" ] || continue
      found=1
      add_unique "$(_canon "$cs")"
    done
    [ -n "$found" ] && break
    case "$dir" in
      "$repo_root"|"/"|".") break ;;
    esac
    parent="$(dirname "$dir")"
    [ "$parent" = "$dir" ] && break
    dir="$parent"
  done
  [ -z "$found" ] && scope_unknown=1
done < <(cat "$flag" 2>/dev/null || true)

if [ "$scope_unknown" -eq 1 ] || [ "${#affected[@]}" -eq 0 ]; then
  echo "build-gate: escopo afetado DESCONHECIDO — as suites declaradas rodam todas." >&2
else
  echo "build-gate: projetos afetados:" >&2
  printf '  %s\n' "${affected[@]}" >&2
fi

# ---- Etapas do portao ------------------------------------------------------------------
# As etapas vem declaradas no perfil, na ordem, e param na primeira vermelha. Elas sao
# variavel de repositorio, nao do metodo: um repositorio que usa um formatador de terceiros
# no gancho de pre-commit precisa dele aqui tambem, senao o gate fecha verde e o commit
# falha depois, com uma causa que o gate nao anunciou.
perfil_exporta_env

while IFS= read -r etapa; do
  [ -n "$etapa" ] || continue
  cmd="${etapa//\{alvo\}/\"$solution\"}"
  echo "build-gate: portao — $cmd" >&2
  etapa_out="$(eval "$cmd" 2>&1)"
  etapa_st=$?
  if [ "$etapa_st" -ne 0 ]; then
    report_failure "$etapa" "$etapa_out"
  fi
done < <(perfil_portao_ou_padrao)

# ---- Teste (so alcancado com o portao verde) -------------------------------------------
# A selecao de suite vem do perfil. A convencao antiga era buscar, para cada projeto
# afetado, um irmao com sufixo de teste no nome; ela casava por coincidencia de nomenclatura
# num repositorio e em nenhum outro, e quando nao casava o gate SEGUIA em vez de falhar —
# verde com zero teste executado. Agora as suites sao declaradas, e perfil sem declaracao
# nem opt-out explicito e erro de instalacao, nao um caminho silencioso.
run_tests() {
  local modo="${PERFIL_SUITES_MODO:-todas}"
  if [ "$modo" = "nenhuma" ]; then
    echo "build-gate: perfil declara ausencia de suite de teste; nada a rodar." >&2
    return 0
  fi
  if [ "${#PERFIL_SUITES[@]}" -eq 0 ]; then
    echo "build-gate: o perfil nao declara nenhuma suite de teste." >&2
    echo "build-gate: declare PERFIL_SUITES, ou PERFIL_SUITES_MODO=nenhuma se o repositorio" >&2
    echo "build-gate: realmente ainda nao tem suite. Seguir sem teste nao e uma opcao." >&2
    rm -f "$reentry_file"
    exit 1
  fi

  local declaradas=() s abs
  for s in "${PERFIL_SUITES[@]}"; do
    abs="$repo_root/$s"
    if [ ! -f "$abs" ]; then
      echo "build-gate: suite declarada no perfil nao existe no disco: $s" >&2
      rm -f "$reentry_file"
      exit 1
    fi
    declaradas+=("$(_canon "$abs")")
  done

  local targets=()
  if [ "$scope_unknown" -eq 1 ] || [ "${#affected[@]}" -eq 0 ] || [ "$modo" = "todas" ]; then
    targets=("${declaradas[@]}")
  else
    # Modo referencia: roda a suite cujo fecho de referencias alcanca algum projeto afetado.
    local suite fecho a f
    for suite in "${declaradas[@]}"; do
      fecho="$(_fecho_referencias "$suite")"
      for a in "${affected[@]}"; do
        while IFS= read -r f; do
          [ "$f" = "$a" ] && targets+=("$suite") && break
        done <<< "$fecho"
        # ja incluida, nao precisa testar os demais afetados
        case " ${targets[*]:-} " in *" $suite "*) break ;; esac
      done
    done
    if [ "${#targets[@]}" -eq 0 ]; then
      # Escopo conhecido e nenhuma suite alcanca o afetado. Nao ficar em silencio: o caso
      # legitimo (projeto realmente sem cobertura) e indistinguivel de erro de declaracao,
      # e o desfecho seguro entre os dois e rodar tudo.
      echo "build-gate: nenhuma suite declarada alcanca os projetos afetados; rodando todas." >&2
      targets=("${declaradas[@]}")
    fi
  fi

  echo "build-gate: rodando testes em:" >&2
  printf '  %s\n' "${targets[@]}" >&2

  local t out st
  for t in "${targets[@]}"; do
    out="$(dotnet test "$t" 2>&1)"
    st=$?
    if [ "$st" -ne 0 ]; then
      vermelho_da_tarefa_de_teste "$t" "$out" && continue
      report_failure "dotnet test ($t)" "$out"
    fi
  done
  return 0
}

# vermelho_da_tarefa_de_teste <suite> <saida> — 0 quando o vermelho e o que a tarefa de teste
# do Spec Kit deve deixar: a tarefa do turno fica sob `### Tests for User Story N` e todo teste
# que falhou foi acrescentado por este turno. O Spec Kit manda escrever esses testes primeiro e
# ve-los falhar; reprova-los bloquearia a tarefa de teste em tres voltas.
#
# Qualquer outro vermelho segue o caminho normal: teste que ja existia, teste que nao compila,
# e o mesmo teste na tarefa de implementacao, onde ele tem de passar.
vermelho_da_tarefa_de_teste() {
  local suite="$1" saida="$2" arquivo falhos
  [ "$turn_loop" -eq 1 ] && [ -n "$turn_task" ] || return 1
  arquivo="$(mktemp)"
  printf '%s' "$saida" > "$arquivo"
  if falhos="$(vermelho_esperado "$turn_task" "$arquivo" 2>/dev/null)"; then
    rm -f "$arquivo"
    echo "build-gate: vermelho esperado em $suite — ${turn_task} e tarefa de teste, e so" >&2
    echo "build-gate: falharam testes que este turno acrescentou: ${falhos}." >&2
    return 0
  fi
  rm -f "$arquivo"
  return 1
}

run_tests

# ---- Fila: fechamento e commit por tarefa ----------------------------------------------
# So entra aqui com tarefa de laco registrada no inicio do turno. Sem fila, ou tarefa
# manual, o gate cai direto no encerramento verde abaixo.
if [ "$turn_loop" -eq 1 ]; then
  # O implement foi restrito a tarefa do turno. Mudanca na fila fora dela — o checkbox de
  # outra tarefa, uma linha reescrita — nao e o turno que o laco pediu, e entraria no commit
  # sem ninguem conferir. Conta tentativa como qualquer reprovacao: o agente fez algo que nao
  # devia, e o mesmo teto decide quando parar de insistir.
  alheias="$(confere_marcas "$queue" "$turn_task" 2>&1)"
  case $? in
    0) ;;
    1)
      echo "build-gate: o tasks.md mudou fora da tarefa ${turn_task}:" >&2
      printf '%s\n' "$alheias" | sed 's/^/  /' >&2
      echo "build-gate: o turno so pode marcar o [X] de ${turn_task} e escrever notas sob ela;" >&2
      echo "build-gate: desfaca o resto da mudanca no tasks.md antes de encerrar." >&2
      reter_ou_bloquear "o turno mudou o tasks.md fora de ${turn_task}: $(printf '%s' "$alheias" | head -n1)"
      ;;
    *)
      echo "build-gate: nao consegui conferir o tasks.md contra o ultimo commit — $alheias" >&2
      echo "build-gate: turno retido; commite o planejamento da feature antes da rodada." >&2
      exit 2
      ;;
  esac

  # Verificacao de fechamento: portao verde mas a linha da tarefa do turno continua sem o
  # `[X]` que o implement do Spec Kit escreve ao concluir. Nao conta tentativa: nao houve
  # reprovacao, houve trabalho por fechar.
  turn_state="$(task_field "$queue" "$turn_task" Estado)"
  if [ "$turn_state" != "concluída" ]; then
    echo "build-gate: ${turn_task} continua sem o [X] no tasks.md com o portao verde." >&2
    echo "build-gate: marque a linha da tarefa com [X] antes de encerrar o turno." >&2
    exit 2
  fi

  # Commit por tarefa: a linha da tarefa do turno ganhou o `[X]`.
  if [ "$turn_state" = "concluída" ]; then
    # Staging explicito: rastreados modificados ou removidos, mais nao-rastreados que o
    # controle de versao nao ignora. Nunca o atalho que prepara tudo indiscriminadamente.
    # Filtro extra contra artefatos de build e contra os proprios diretorios do harness.
    git -C "$repo_root" add -u 2>/dev/null || true
    while IFS= read -r u; do
      [ -n "$u" ] || continue
      caminho_ignoravel "$u" && continue
      git -C "$repo_root" add -- "$u" 2>/dev/null || true
    done < <(git -C "$repo_root" ls-files --others --exclude-standard)

    staged="$(git -C "$repo_root" diff --cached --name-only)"
    if [ -z "$staged" ]; then
      echo "build-gate: ${turn_task} concluída mas nada preparado para commit." >&2
      set_field "$queue" "$turn_task" Estado "em-andamento"
      exit 2
    fi
    echo "build-gate: preparado para commit de ${turn_task}:" >&2
    printf '  %s\n' $staged >&2

    # A regra de nao-vazamento — arquivo de planejamento no commit — NAO roda aqui. Ela e o
    # gancho nativo de pre-commit, que dispara tambem para o commit emitido logo abaixo; o
    # caminho de commit recusado ja devolve a linha da tarefa para `[ ]` e conta a tentativa.
    #
    # O comentario que cita procedencia roda aqui, e so aqui: e regra do codigo que o laco
    # escreve, e no pre-commit ela recusaria tambem o commit que uma pessoa do time faz a mao.
    # Vem antes do segredo por custo — le so as linhas acrescentadas — e porque o que ela acusa
    # o agente corrige sozinho.
    procedencia="$(procedencia_no_indice)"
    case $? in
      0) ;;
      1)
        echo "build-gate: comentario cita procedencia de planejamento — commit abortado, a linha de ${turn_task} volta para [ ]." >&2
        printf '%s\n' "$procedencia" | sed 's/^/  /' >&2
        echo "build-gate: o comentario explica a razao tecnica; de onde a decisao veio fica no planejamento." >&2
        rm -f "$here/.review-pending"
        devolve_tarefa "$queue" "$turn_task"
        reter_ou_bloquear "comentario cita procedencia: $(printf '%s' "$procedencia" | head -n1)"
        ;;
      *)
        echo "build-gate: nao foi possivel conferir a procedencia dos comentarios — turno retido." >&2
        exit 2
        ;;
    esac

    # Varredura deterministica de segredo, antes da revisao por modelo. A ordem e por custo
    # e por confiabilidade: regex e entropia decidem em milissegundos e nao erram a chave
    # literal, que e justamente o ponto cego do modelo. Segredo achado retem o turno aqui,
    # sem gastar a chamada de revisao — e sem mandar o indice com a credencial para outro
    # processo. Ausencia do binario tambem retem: a politica desta camada e fail-closed,
    # porque quem segue e um laco que commita sozinho.
    if ! gitleaks_gate "$repo_root" "$here"; then
      echo "build-gate: gitleaks reprovou — commit abortado, a linha de ${turn_task} volta para [ ]." >&2
      echo "build-gate: veja .gitleaks-pending para os achados." >&2
      # Reter aqui pula a revisao, e com ela o `rm -f` que a revisao faz do proprio marcador
      # ao comecar. Um finding de um turno anterior sobreviveria a este, e o contrato manda o
      # agente corrigir o que estiver em .review-pending: ele gastaria o turno atras de um
      # finding que talvez ja nao exista, enquanto o segredo continua no indice. O marcador so
      # vale para o indice que o produziu, e este indice mudou.
      rm -f "$here/.review-pending"
      devolve_tarefa "$queue" "$turn_task"
      reter_ou_bloquear "segredo no indice preparado (gitleaks)"
    fi

    # Segunda passada de revisao sobre o mesmo indice. Reprovacao segue a mesma mecanica:
    # a linha da tarefa volta para `[ ]` e conta tentativa. Indisponibilidade de infra do
    # revisor nao reprova (a revisao segue nesse caso).
    revisao_do_indice "$repo_root" "$here"
    case $? in
      0) ;;
      1)
        echo "build-gate: revisao reprovou — commit abortado, a linha de ${turn_task} volta para [ ]." >&2
        echo "build-gate: veja .review-pending para os findings." >&2
        devolve_tarefa "$queue" "$turn_task"
        reter_ou_bloquear "finding de revisao nao resolvido"
        ;;
      *)
        echo "build-gate: nao foi possivel rodar a revisao — turno retido." >&2
        exit 2
        ;;
    esac

    msg="$(task_title "$queue" "$turn_task")"
    if ! commit_err="$(git -C "$repo_root" commit -m "$msg" 2>&1)"; then
      echo "build-gate: commit de ${turn_task} falhou — a linha da tarefa volta para [ ]." >&2
      printf '%s\n' "$commit_err" >&2
      devolve_tarefa "$queue" "$turn_task"
      reter_ou_bloquear "commit recusado: $(printf '%s' "$commit_err" | head -n1)"
    fi
    echo "build-gate: commit de ${turn_task} — \"$msg\"." >&2
    # O laco confere, ao fim da sessao, que o commit novo e este. Commit que aparecer por outro
    # caminho nao passou por nada do que esta acima.
    git -C "$repo_root" rev-parse HEAD > "$here/.commit-do-portao"
    # A tarefa sai de em andamento no estado do laco. A conclusao em si e o `[X]` que acabou
    # de entrar no commit; o estado so deixa de apontar a tarefa como a da vez.
    set_field "$queue" "$turn_task" Estado "concluída"
  fi
fi

# ---- Portao verde → encerra o turno ----------------------------------------------------
limpa_marcadores
exit 0
