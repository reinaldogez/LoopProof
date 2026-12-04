#!/usr/bin/env bash
# Laço de execução da fila. Uma tarefa por iteração, processo novo a cada volta.
#
# Uso: ralph.sh [--ate-tarefas N | --ate-fases N] [--iniciar-em HH:MM] [--espera-maxima 6h]
#               [--retomar] [iterações]
#
#   --ate-tarefas N        para depois de N tarefas commitadas nesta rodada.
#   --ate-fases N          para quando as N primeiras fases que ainda tinham tarefa do laço ao
#                          começar deixam de ter; tarefa manual e bloqueada não seguram a fase.
#                          Sem nenhuma das duas, o laço vai até a fila do laço acabar.
#   iterações              o teto de sessões, por baixo de tudo (padrão 8): uma reprovação gasta
#                          uma sessão sem concluir tarefa.
#
#   --iniciar-em HH:MM     espera no próprio processo até o horário local e então começa; as
#                          pré-condições rodam antes da espera, para a falha aparecer já.
#   --espera-maxima D      quanto o laço aceita esperar quando o limite de uso do plano estoura
#                          (6h, 90m, 1h30m; padrão 6h). Dentro dela, pausa até o limite reabrir e
#                          retoma a mesma sessão; além dela, ou com 0, encerra dizendo quando
#                          reabre.
#   --retomar              começa pela sessão que parou no limite de uso, com o trabalho dela na
#                          árvore, em vez de exigir árvore limpa.
#
# Dependências: `git`, `claude` e `uv`. O `uv` roda o leitor da fila do Spec Kit, o estado do
# laço, a tradução legível do fluxo de eventos e a classificação do fim da iteração; sem ele o
# laço não começa, porque não teria como escolher tarefa nem contar tentativa. As esperas são
# `sleep` do próprio processo, igual nos três sistemas: a máquina precisa ficar ligada e sem
# suspender até lá.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

max=8
iniciar_em=""
espera_maxima="6h"
retomar=0
ate_tarefas=""
ate_fases=""
while [ $# -gt 0 ]; do
  case "$1" in
    --iniciar-em) iniciar_em="${2:-}"; shift 2 || shift ;;
    --iniciar-em=*) iniciar_em="${1#*=}"; shift ;;
    --espera-maxima) espera_maxima="${2:-}"; shift 2 || shift ;;
    --espera-maxima=*) espera_maxima="${1#*=}"; shift ;;
    --retomar) retomar=1; shift ;;
    --ate-tarefas) ate_tarefas="${2:-}"; shift 2 || shift ;;
    --ate-tarefas=*) ate_tarefas="${1#*=}"; shift ;;
    --ate-fases) ate_fases="${2:-}"; shift 2 || shift ;;
    --ate-fases=*) ate_fases="${1#*=}"; shift ;;
    -h|--help) sed -n '2,27p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) echo "ralph: opção desconhecida: $1 (veja ralph.sh --help)" >&2; exit 1 ;;
    *) max="$1"; shift ;;
  esac
done
for pedido in "$ate_tarefas" "$ate_fases"; do
  case "$pedido" in
    ''|[1-9]|[1-9][0-9]|[1-9][0-9][0-9]) ;;
    *) echo "ralph: --ate-tarefas e --ate-fases pedem um número de 1 a 999, não '$pedido'." >&2; exit 1 ;;
  esac
done
if [ -n "$ate_tarefas" ] && [ -n "$ate_fases" ]; then
  echo "ralph: --ate-tarefas e --ate-fases não andam juntas: escolha uma." >&2
  exit 1
fi

# shellcheck source=hooks/lib-profile.sh
. "$here/hooks/lib-profile.sh"
perfil_exige "$here"
# shellcheck source=hooks/lib-tasks.sh
. "$here/hooks/lib-tasks.sh"

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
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
# Só o laço, sem o harness: o time pode abrir mão do portão por escolha explícita no perfil. A
# sessão perde os ganchos e mantém a recusa de `git commit`, para o commit seguir sendo um só
# por tarefa — agora do laço —, e o contrato ganha um aviso de que ninguém confere nada depois.
so_laco=0
[ "${PERFIL_SO_LACO:-0}" = "1" ] && so_laco=1
# No modo só o laço, o time que já usa o auto-commit da extensão git do Spec Kit pode deixá-la
# commitar. A sessão então pode rodar o script dela, e o laço só confere o que saiu.
pela_extensao=0
[ "$so_laco" -eq 1 ] && [ "${PERFIL_SO_LACO_COMMIT:-laco}" = "extensao-git" ] && pela_extensao=1
if [ "$so_laco" -eq 1 ]; then
  configuracao_da_sessao="$here/settings-so-laco.json"
fi
if [ "$pela_extensao" -eq 1 ]; then
  # As mesmas recusas do modo só o laço, menos as do script de auto-commit, nas três formas em
  # que a extensão o traz (bash, PowerShell e Python). As linhas que saem ficam no meio da
  # lista, e o arquivo continua sendo JSON válido sem elas.
  grep -v 'auto[-_]commit' "$here/settings-so-laco.json" > "$rascunho/settings.json"
  configuracao_da_sessao="$rascunho/settings.json"
fi
for necessario in "$configuracao_da_sessao" "$contrato_da_sessao"; do
  if [ ! -s "$necessario" ]; then
    echo "ralph: falta $necessario — a instalação do harness está incompleta; reinstale." >&2
    exit 1
  fi
done
if [ "$so_laco" -eq 1 ]; then
  {
    cat "$contrato_da_sessao"
    printf '\n## Nesta rodada o portão está desligado\n\n'
    printf 'O time escolheu rodar só o laço. Ninguém executa build, testes, estilo, revisão nem\n'
    printf 'varredura de segredo depois de você, e as regras do contrato que dependem do portão\n'
    printf 'não têm quem as cobre. Verifique você mesmo antes de marcar o `[X]`.\n'
    if [ "$pela_extensao" -eq 1 ]; then
      printf 'Quem commita é a extensão git do Spec Kit, pelo auto-commit do implement; o laço\n'
      printf 'só confere que a sessão deixou um commit, com o `[X]` da tarefa.\n'
    else
      printf 'Quando a linha da tarefa ganha o `[X]`, o laço commita a árvore como está.\n'
    fi
  } > "$rascunho/contrato.md"
  contrato_da_sessao="$rascunho/contrato.md"
fi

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

# limite <argumentos> — a leitura do limite de uso e as contas de espera, em `limite.py`.
limite() {
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$here/hooks/limite.py" "$@"
}
if ! espera_maxima_s="$(limite duracao "$espera_maxima" 2>"$rascunho/limite.err")"; then
  echo "ralph: --espera-maxima — $(cat "$rascunho/limite.err")" >&2
  exit 1
fi
if [ -n "$iniciar_em" ] && ! limite ate "$iniciar_em" >/dev/null 2>"$rascunho/limite.err"; then
  echo "ralph: --iniciar-em — $(cat "$rascunho/limite.err")" >&2
  exit 1
fi
# integridade foto|confere <raiz> <foto> — a instalação do harness antes e depois da sessão.
integridade() {
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$here/hooks/integridade.py" "$@"
}
# O portão grava aqui o evento de limite quando um revisor não pôde rodar por ele: o commit
# espera a reabertura como esperaria uma sessão cortada.
limite_do_portao="$here/hooks/.limite-de-uso"

# A sessão a retomar, quando pedida: a tarefa em andamento cuja última sessão parou no limite.
retomada=""
if [ "$retomar" -eq 1 ]; then
  if ! retomada="$(fila_retomavel 2>"$rascunho/fila.err")"; then
    echo "ralph: --retomar — $(cat "$rascunho/fila.err")." >&2
    exit 1
  fi
fi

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
#
# Quando o time escolheu que a extensão commite no modo só o laço, a pergunta se inverte: sem
# auto-commit ligado, nenhuma sessão deixaria commit e toda tarefa contaria tentativa.
if por_fora="$(fila_commit_por_fora 2>"$rascunho/fila.err")"; then
  if [ "$pela_extensao" -eq 1 ]; then
    echo "ralph: aviso — o perfil pede que a extensão git commite, mas o auto-commit dela não está ligado em nenhum evento do implement; cada sessão contará tentativa." >&2
  fi
elif [ -z "$por_fora" ]; then
  echo "ralph: $(cat "$rascunho/fila.err")" >&2
  exit 1
elif [ "$pela_extensao" -eq 0 ]; then
  echo "ralph: a rodada não começa — a extensão git do Spec Kit commitaria durante o implement, por fora do portão:" >&2
  printf '%s\n' "$por_fora" | sed 's/^/  /' >&2
  echo "ralph: ponha 'enabled: false' nesses eventos; quem commita a tarefa no laço é o portão." >&2
  exit 1
fi

# Pré-condição de rodada: o commit que vai sair assinado assina sem pedir senha. O portão
# commita de dentro de um gancho, sem terminal, e ficaria parado esperando até o teto de tempo.
if ! fila_confere_assinatura 2>"$rascunho/fila.err"; then
  echo "ralph: a rodada não começa — $(cat "$rascunho/fila.err")." >&2
  echo "ralph: deixe a assinatura funcionando sem pergunta (agente de chaves com a senha em cache)," >&2
  echo "ralph: ou declare PERFIL_COMMIT_ASSINATURA=nunca no perfil." >&2
  exit 1
fi

# Pré-condição de rodada: o gancho commit-msg do time aceita a mensagem no formato do perfil.
# O portão nunca pula os ganchos do time; uma mensagem fora do formato faria todo commit de
# tarefa ser recusado, e a tarefa bloquearia em três tentativas sem defeito no código.
if ! fila_confere_mensagem 2>"$rascunho/fila.err"; then
  echo "ralph: a rodada não começa — $(cat "$rascunho/fila.err")." >&2
  echo "ralph: escolha no perfil o formato que o gancho aceita (PERFIL_COMMIT_FORMATO e vizinhas)." >&2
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
#
# A retomada é a exceção: o que está na árvore é o trabalho da sessão que parou no limite.
confere_arvore_limpa() {
  [ -n "${RALPH_PERMITIR_SUJO:-}" ] && return 0
  [ -n "$retomada" ] && return 0
  if ! sujo="$(fila_arvore_suja 2>"$rascunho/fila.err")" && [ -z "$sujo" ]; then
    echo "ralph: não consegui ler a árvore de trabalho — $(cat "$rascunho/fila.err")" >&2
    exit 1
  fi
  if [ -n "$sujo" ]; then
    echo "ralph: árvore de trabalho suja — a rodada não começa." >&2
    printf '%s\n' "$sujo" >&2
    echo "ralph: commite, guarde ou descarte o que está acima. Para ignorar, RALPH_PERMITIR_SUJO=1." >&2
    exit 1
  fi
}
confere_arvore_limpa

# Pré-condição de rodada: a branch. O modo do perfil pode levar a rodada para uma branch do
# laço, e branch protegida no perfil não recebe commit de tarefa nenhuma.
if ! ramo="$(fila_branch "$stamp" 2>"$rascunho/fila.err")"; then
  echo "ralph: a rodada não começa — $(cat "$rascunho/fila.err")." >&2
  exit 1
fi
echo "ralph: commits na branch $ramo"

# O push, quando o perfil o pede, acontece ao fim da rodada, qualquer que seja o fim: o que foi
# commitado até a parada também é trabalho a enviar. Ele nunca muda a saída do laço.
empurra_ao_fim() {
  local enviado
  if enviado="$(fila_empurra 2>"$rascunho/push.err")"; then
    [ -n "$enviado" ] && echo "ralph: push — $enviado"
  else
    echo "ralph: push não feito — $(cat "$rascunho/push.err")" >&2
  fi
}
trap empurra_ao_fim EXIT

# O horário de início espera depois das pré-condições, para quem soltou a rodada ver a falha
# enquanto ainda está na frente da máquina, e confere a árvore de novo ao acordar: alguém pode
# ter mexido nela durante a espera.
if [ -n "$iniciar_em" ]; then
  inicio="$(limite ate "$iniciar_em")"
  echo "ralph: a rodada começa às $(printf '%s\n' "$inicio" | sed -n '2p') — aguardando; a máquina precisa ficar ligada e sem suspender até lá."
  sleep "$(printf '%s\n' "$inicio" | sed -n '1p')"
  echo "ralph: horário de início atingido."
  confere_arvore_limpa
fi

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

# Traduz o fluxo de eventos para texto legível, ao vivo. A tradução está em `fluxo.py`, a mesma
# que a tela de quem opera usa para mostrar o log de uma sessão.
render() {
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$here/hooks/fluxo.py"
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
  # A sessão que rodou sem portão diz isso no próprio registro, para quem lê o estado depois.
  [ "$so_laco" -eq 1 ] && set -- "$@" "portao=desligado"
  fila_fecha "$queue" "$tarefa" "$sid" "$desfecho" "$@" 2>/dev/null || true
}

bloqueou_na_anterior=0

echo "ralph: perfil ${PERFIL_NOME:-<sem nome>} · logs por tarefa em .claude/harness/logs/"
if [ "$so_laco" -eq 1 ]; then
  echo "ralph: portão DESLIGADO (PERFIL_SO_LACO=1) — nenhum build, teste, estilo, revisão,"
  echo "ralph: segredo nem conferência do [X] roda; o laço commita a tarefa que ganhar o [X]."
fi
if [ "${PERFIL_AUDITORIA:-sob-demanda}" != "sob-demanda" ]; then
  echo "ralph: auditoria de segurança: ${PERFIL_AUDITORIA} · escopo ${PERFIL_AUDITORIA_ESCOPO:-acumulado} · achado ${PERFIL_AUDITORIA_ACHADO:-para}"
fi

# A auditoria de segurança no ponto que o perfil declara. Quem decide se é hora, roda e grava é
# `auditoria.py`; aqui só se trata o que ela devolve. Sem veredito a rodada para, porque seguir
# seria contar como lido o que ninguém leu, e a próxima rodada começa por ela. O limite de uso
# espera a reabertura como a sessão da tarefa espera.
#
# audita_no_laco inicio|commit|fim-da-fila [tarefa] — sob demanda, o laço nem pergunta.
limite_da_auditoria="$repo_root/.claude/harness/auditoria/.limite-de-uso"
audita_no_laco() {
  local st espera decisao segundos quando janela retomadas=0
  [ "${PERFIL_AUDITORIA:-sob-demanda}" = "sob-demanda" ] && return 0
  while :; do
    PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$here/hooks/auditoria.py" laco \
      --raiz "$repo_root" --momento "$1" ${2:+--tarefa "$2"}
    st=$?
    case "$st" in
      0) return 0 ;;
      1)
        echo "ralph: a auditoria de segurança achou o que está no relatório acima — a rodada para (PERFIL_AUDITORIA_ACHADO=para)."
        echo "ralph: corrija pelo fluxo do time ou registre a exceção no arquivo de precedentes, e rode de novo."
        exit 1
        ;;
      4)
        espera="$(limite decide "$espera_maxima" "$limite_da_auditoria" 2>/dev/null)"
        decisao="$(printf '%s\n' "$espera" | sed -n '1p')"
        segundos="$(printf '%s\n' "$espera" | sed -n '2p')"
        quando="$(printf '%s\n' "$espera" | sed -n '3p')"
        janela="$(printf '%s\n' "$espera" | sed -n '4p')"
        if [ "$decisao" = "pausa" ] && [ "$retomadas" -lt 2 ]; then
          retomadas=$((retomadas + 1))
          echo "ralph: limite de uso ($janela) na auditoria — pausado até $quando; ela roda de novo depois."
          sleep "$segundos"
          continue
        fi
        echo "ralph: limite de uso na auditoria de segurança — a rodada para, e a próxima começa por ela."
        [ "$decisao" = "alem" ] && echo "  · o limite reabre às $quando, além da espera máxima ($espera_maxima)."
        exit 2
        ;;
      *)
        echo "ralph: a auditoria de segurança ficou sem veredito — a rodada para, e a próxima começa por ela."
        exit 2
        ;;
    esac
  done
}

# A auditoria que uma rodada anterior ficou devendo vem antes da primeira tarefa. A retomada é a
# exceção: a árvore tem o trabalho da sessão que parou, e a auditoria lê o que está commitado;
# ela fica para o primeiro commit.
[ -z "$retomada" ] && audita_no_laco inicio

# O que a rodada pediu, além do teto. As fases são fixadas aqui, pelo cabeçalho: contar "fases
# fechadas" a cada volta pararia cedo demais quando uma tarefa bloqueada fecha uma fase que não
# era a pedida, e nunca se a fila mudar de forma no meio.
concluidas_na_rodada=0
fases_pedidas=""
if [ -n "$ate_fases" ]; then
  if ! fases_pedidas="$(fila_fases_abertas 2>"$rascunho/fases.err" | head -n "$ate_fases")"; then
    echo "ralph: não consegui ler as fases da fila — $(cat "$rascunho/fases.err")" >&2
    exit 1
  fi
  if [ -n "$fases_pedidas" ]; then
    echo "ralph: a rodada vai até o fim de:"
    printf '%s\n' "$fases_pedidas" | sed 's/^## /  /'
  fi
elif [ -n "$ate_tarefas" ]; then
  echo "ralph: a rodada vai até $ate_tarefas tarefa(s) commitada(s)."
fi

# pedido_atingido — 0, dizendo por quê, quando a rodada chegou ao que pediu.
pedido_atingido() {
  local abertas
  if [ -n "$ate_tarefas" ] && [ "$concluidas_na_rodada" -ge "$ate_tarefas" ]; then
    echo; echo "ralph: $concluidas_na_rodada tarefa(s) commitada(s), como pedido — a rodada para."
    return 0
  fi
  if [ -n "$fases_pedidas" ]; then
    abertas="$(fila_fases_abertas 2>/dev/null)" || return 1
    if ! printf '%s\n' "$fases_pedidas" | grep -qxF -f - <(printf '%s\n' "$abertas"); then
      echo; echo "ralph: as fases pedidas não têm mais tarefa do laço — a rodada para."
      return 0
    fi
  fi
  return 1
}

# roda_sessao nova|retomada — abre a sessão da iteração, ou retoma a mesma pelo id, com a mesma
# configuração e o mesmo contrato. Cada parte vai também para um arquivo próprio: o fim e o
# limite de uso se leem da parte que acabou de rodar, e o log da sessão acumula todas.
roda_sessao() {
  local -a abertura
  local pedido
  partes=$((partes + 1))
  parte="$rascunho/iter-$i-parte-$partes.jsonl"
  if [ "$1" = "nova" ]; then
    abertura=(--session-id "$sid")
    # O implement do Spec Kit faria a fila inteira numa sessão; o pedido o restringe à tarefa
    # que o laço escolheu, e o portão recusa o turno se ele marcar outra.
    pedido="$implement Execute somente a tarefa $tarefa. Não execute nenhuma outra tarefa. (ralph $stamp · iteração $i)"
  else
    abertura=(--resume "$sid")
    pedido="O limite de uso reabriu. Continue a tarefa $tarefa de onde parou e encerre quando ela estiver feita. Não execute nenhuma outra tarefa. (ralph $stamp · iteração $i · retomada)"
  fi
  # O pedido vai pelo argumento. Quem abre o laço por um processo com a entrada num cano aberto,
  # como a janela, faria o `claude -p` esperar três segundos por ela e avisar no relato.
  claude -p "$pedido" \
      "${abertura[@]}" \
      --settings "$configuracao_da_sessao" \
      --append-system-prompt-file "$contrato_da_sessao" \
      --permission-mode bypassPermissions \
      --model "$PERFIL_MODELO_LACO" \
      --output-format stream-json --verbose --include-partial-messages \
      --debug-file "$log.log" \
      </dev/null \
    | tee -a "$log.jsonl" "$parte" \
    | render
  st="${PIPESTATUS[0]}"
}

for i in $(seq 1 "$max"); do
  pedido_atingido && exit 0
  if [ "$i" -eq 1 ] && [ -n "$retomada" ]; then
    # A retomada pedida: a tarefa, a sessão e os logs são os da sessão que parou no limite.
    tarefa="$(printf '%s\n' "$retomada" | sed -n '1p')"
    sid="$(printf '%s\n' "$retomada" | sed -n '2p')"
    log="$(printf '%s\n' "$retomada" | sed -n '3p')"
    echo "ralph: retomando $tarefa pela sessão $sid, que parou no limite de uso."
    modo_da_sessao="retomada"
  else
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
        audita_no_laco fim-da-fila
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

    # A tarefa é do laço desde antes de a sessão abrir: em andamento no estado, e o marcador de
    # turno gravado com o id da sessão que o laço gera e passa ao agente. O portão só reconhece
    # o turno da sessão que o marcador nomeia, então o vínculo nasce aqui, e não da primeira
    # edição.
    #
    # O mesmo registro devolve onde ficam os logs da sessão: por feature e por tarefa, dentro do
    # diretório do harness, onde nem o sistema nem o laço os apagam.
    aberta="$(fila_abre "$queue" "$tarefa" "$stamp" 2>"$rascunho/fila.err")"
    sid="$(printf '%s\n' "$aberta" | sed -n '1p')"
    log="$(printf '%s\n' "$aberta" | sed -n '2p')"
    modo_da_sessao="nova"
  fi
  if [ -z "$sid" ] || [ -z "$log" ]; then
    echo "ralph: não consegui gravar $tarefa em andamento no estado do laço — $(cat "$rascunho/fila.err")" >&2
    exit 1
  fi
  bloqueadas_antes="$(blocked_tasks "$queue" 2>/dev/null || true)"
  mkdir -p "$(dirname "$log")"
  # Sem portão não há quem leia o marcador de turno, e ele ficaria para a próxima rodada.
  [ "$so_laco" -eq 1 ] || turno_grava "$here/hooks/.turn-task" "$tarefa" "$sid"
  rm -f "$commit_do_portao" "$limite_do_portao"

  head_before="$(git -C "$repo_root" rev-parse HEAD)"
  echo; echo "═══ iteração $i · $tarefa ═══"

  # A instalação do harness, fotografada antes de a sessão abrir; a conferência vem depois de
  # todas as partes dela, inclusive as retomadas.
  foto_da_instalacao="$rascunho/instalacao-$i.json"
  if ! integridade foto "$repo_root" "$foto_da_instalacao" 2>"$rascunho/integridade.err"; then
    echo "ralph: não consegui fotografar a instalação do harness — $(cat "$rascunho/integridade.err")" >&2
    exit 1
  fi

  partes=0
  roda_sessao "$modo_da_sessao"

  # Limite de uso do plano: da própria sessão, ou de um revisor que o portão não pôde rodar. A
  # sessão parada no limite não é a tarefa falhando — o trabalho está na árvore e a tarefa
  # continua em andamento —, então não conta tentativa: o laço espera a reabertura e retoma a
  # mesma sessão. Com o commit feito, o limite que veio depois já não importa.
  #
  # Retomar mais de uma vez na mesma iteração é sinal de que a reabertura declarada não
  # aconteceu; seguir só gastaria esperas.
  retomadas=0
  while [ "$(git -C "$repo_root" rev-parse HEAD)" = "$head_before" ]; do
    espera="$(limite decide "$espera_maxima" "$parte" "$limite_do_portao" 2>/dev/null)" || break
    decisao="$(printf '%s\n' "$espera" | sed -n '1p')"
    segundos="$(printf '%s\n' "$espera" | sed -n '2p')"
    quando="$(printf '%s\n' "$espera" | sed -n '3p')"
    janela="$(printf '%s\n' "$espera" | sed -n '4p')"
    case "$decisao" in
      pausa)
        if [ "$retomadas" -ge 2 ]; then
          echo "ralph: o limite de uso estourou de novo depois de $retomadas retomadas — a rodada para."
          echo "ralph: retome mais tarde com: ralph.sh --retomar"
          encerra_sessao limite-de-uso "reabre $quando ($janela)"
          exit 2
        fi
        retomadas=$((retomadas + 1))
        echo "ralph: limite de uso ($janela) — pausado até $quando; a sessão de $tarefa é retomada depois, sem contar tentativa."
        sleep "$segundos"
        echo "ralph: retomando a sessão $sid."
        rm -f "$limite_do_portao"
        roda_sessao retomada
        ;;
      alem)
        echo "ralph: limite de uso ($janela) — reabre às $quando, além da espera máxima ($espera_maxima)."
        echo "  · o trabalho de $tarefa está na árvore, e a tarefa segue em andamento, sem tentativa contada."
        echo "  · depois da reabertura, retome a mesma sessão com: ralph.sh --retomar"
        encerra_sessao limite-de-uso "reabre $quando ($janela)"
        exit 2
        ;;
      sem-reabertura)
        echo "ralph: limite de uso estourado, e o evento não diz quando reabre — o laço não adivinha."
        echo "  · o trabalho de $tarefa está na árvore, e a tarefa segue em andamento, sem tentativa contada."
        echo "  · quando o limite reabrir, retome a mesma sessão com: ralph.sh --retomar"
        encerra_sessao limite-de-uso "reabertura desconhecida"
        exit 2
        ;;
      *) break ;;
    esac
  done

  # A sessão não altera a instalação do harness: perfil, código do portão, revisores, contrato,
  # configurações e ganchos do git. A configuração da sessão recusa os caminhos, e a conferência
  # pega o que escapou da recusa. Alterada, nada do que a sessão fez vale — o portão que a
  # verificou pode ter sido o que ela mesma trocou: o trabalho e os commits dela são guardados
  # com o nome da tarefa, a branch volta para onde estava e a rodada para. A instalação
  # alterada fica como está, para quem for olhar; reinstalar a restaura.
  if ! alterados="$(integridade confere "$repo_root" "$foto_da_instalacao" 2>&1)"; then
    echo "ralph: a sessão de $tarefa alterou a instalação do harness — a rodada para:" >&2
    printf '%s\n' "$alterados" | sed 's/^/  /' >&2
    ref="refs/harness/instalacao-alterada/$(basename "$(dirname "$queue")")/$tarefa/$sid"
    if fila_guarda "$ref" "trabalho de $tarefa, sessao $sid que alterou a instalacao do harness" \
        "$head_before" >/dev/null 2>"$rascunho/guarda.err"; then
      echo "ralph: o trabalho e os commits da sessão ficaram em $ref, e a branch voltou para $(git -C "$repo_root" rev-parse --short HEAD)." >&2
      encerra_sessao instalacao-alterada "-" "trabalho_guardado=$ref"
    else
      echo "ralph: não consegui guardar o trabalho — a árvore ficou como a sessão deixou." >&2
      cat "$rascunho/guarda.err" >&2
      encerra_sessao instalacao-alterada "-"
    fi
    echo "ralph: veja o log da sessão em ${log#"$repo_root"/}.log e reinstale o harness antes de rodar de novo." >&2
    exit 1
  fi

  if [ "$so_laco" -eq 1 ]; then
    echo; echo "  ── portão desligado ──"
  else
    echo; echo "  ── gate ──"
    grep -h 'build-gate:\|^leak:\|^pre-commit:\|^review:' "$log.log" 2>/dev/null | tail -12 || true
  fi

  # O commit da tarefa é um só, e é o do portão. Qualquer outro que tenha aparecido na sessão —
  # um script que commita por dentro, um gancho do repositório, o agente por um caminho que a
  # recusa não pegou — não passou pela verificação e não pode contar como a tarefa feita. Ele é
  # guardado com o nome da tarefa, a branch volta para onde estava, e a rodada para: é defeito
  # de configuração, não da tarefa, e repetir só produziria outro igual.
  #
  # Quando a extensão git commita por escolha do perfil, o commit dela é o esperado; só mais de
  # um por tarefa vira commit por fora.
  por_fora=""
  if [ "$pela_extensao" -eq 1 ]; then
    fecho="$(fila_fecha_pela_extensao "$tarefa" "$head_before" 2>"$rascunho/fecho.err")"
    fecho_st=$?
    if [ "$fecho_st" -eq 4 ]; then
      por_fora="$(git -C "$repo_root" log --oneline "$head_before..HEAD")"
    fi
  else
    por_fora="$(fila_commits_por_fora "$head_before" "$commit_do_portao")" || true
  fi
  if [ -n "$por_fora" ]; then
    echo "ralph: a sessão de $tarefa produziu commit que não passou pelo portão — a rodada para:" >&2
    printf '%s\n' "$por_fora" | sed 's/^/  /' >&2
    ref="refs/harness/fora-do-portao/$(basename "$(dirname "$queue")")/$tarefa/$sid"
    if ! fila_guarda "$ref" "commits de $tarefa por fora do portao, sessao $sid" "$head_before" \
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

  # Sem portão, quem fecha a tarefa é o laço: commit quando a linha ganhou o `[X]`; sem ele,
  # uma tentativa, e a próxima iteração retoma a tarefa com o que ficou na árvore. A terceira
  # tentativa bloqueia, e o bloqueio segue o caminho de sempre, logo abaixo.
  if [ "$so_laco" -eq 1 ]; then
    if [ "$pela_extensao" -eq 0 ]; then
      fecho="$(fila_fecha_sem_portao "$tarefa" "$sid" 2>"$rascunho/fecho.err")"
      fecho_st=$?
    fi
    case $fecho_st in
      0) ;;
      3)
        echo "ralph: $(cat "$rascunho/fecho.err")"
        echo "ralph: a próxima iteração retoma $tarefa com o que ficou na árvore."
        encerra_sessao sem-x "-"
        bloqueou_na_anterior=0
        continue
        ;;
      10) echo "ralph: $(cat "$rascunho/fecho.err")" ;;
      *)
        echo "ralph: não consegui fechar $tarefa sem o portão — $(cat "$rascunho/fecho.err")" >&2
        encerra_sessao erro-do-laco "-"
        exit 1
        ;;
    esac
    if [ -n "$fecho" ]; then
      if [ "$pela_extensao" -eq 1 ]; then
        echo "  · commit da extensão git, sem portão: $fecho"
      else
        echo "  · commit do laço, sem portão: $fecho"
      fi
    fi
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
    if ! guardado="$(fila_guarda "$ref" "trabalho de $tarefa, bloqueada na sessao $sid" 2>"$rascunho/guarda.err")"; then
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
    # O fim que conta é o da última parte: a retomada que terminou bem não foi cortada só porque
    # a parte anterior parou no limite.
    fim="$(classifica_fim "$parte" 2>/dev/null)"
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
  concluidas_na_rodada=$((concluidas_na_rodada + 1))
  audita_no_laco commit "$tarefa"
done

pedido_atingido && exit 0
echo; echo "ralph: teto de $max iterações atingido."
