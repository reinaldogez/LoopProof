#!/usr/bin/env bash
# Biblioteca da fila de trabalho, para ser carregada com source pelo portao e pelo laco.
#
# Nada aqui roda ao ser carregado: sao apenas definicoes de funcao.
#
# A fila e o `tasks.md` do Spec Kit, na feature que o proprio Spec Kit aponta. Ler a fila,
# guardar o estado do laco e decidir qual tarefa anda sao trabalho de dado estruturado, e por
# isso vivem em Python, em `fila.py`, ao lado deste arquivo; as funcoes abaixo sao a casca que
# os ganchos e o laco chamam. O estado do laco — em andamento, tentativas, bloqueio — fica fora
# da fila, num JSON por feature: a fila so ganha o `[X]` que o implement do Spec Kit escreve.
#
# O primeiro argumento das funcoes que recebem `<arquivo>` e o caminho que `tasks_file`
# devolveu. Ele continua na assinatura para que quem chama mude so onde o comportamento muda;
# a feature e resolvida de novo a cada chamada, pela mesma regra.
#
# Dependencia: `uv`, que resolve o interpretador. Sem ele nenhuma funcao responde, e quem
# chama decide a degradacao — o portao retem, porque o que segue e um laco que commita
# sozinho.

_lib_tasks_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# fila_disponivel — 0 quando o `uv` esta no caminho de busca.
fila_disponivel() { command -v uv >/dev/null 2>&1; }

# _fila <comando> [argumentos] — chama `fila.py` com a raiz do repositorio, as tarefas manuais
# e o teto de tentativas do perfil.
_fila() {
  local raiz m extras=()
  if ! fila_disponivel; then
    echo "lib-tasks: uv nao esta no caminho de busca — a fila do Spec Kit nao pode ser lida." >&2
    return 127
  fi
  raiz="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  for m in "${PERFIL_MANUAL[@]:-}"; do
    [ -n "$m" ] && extras+=(--manual "$m")
  done
  # Sem bytecode gravado: ao lado dos ganchos ele seria arquivo novo na instalacao, que a
  # conferencia de integridade acusaria a cada rodada.
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$_lib_tasks_dir/fila.py" --raiz "$raiz" \
    ${extras[@]+"${extras[@]}"} --teto "${PERFIL_TENTATIVAS_TETO:-3}" "$@"
}

# tasks_file — imprime o caminho do tasks.md da feature apontada; nao-zero se nenhuma estiver
# apontada ou se ela nao tiver tasks.md.
tasks_file() { _fila caminho; }

# tasks_valida — 0 quando o tasks.md segue o template do Spec Kit; senao diz por que, no
# fluxo de erro.
tasks_valida() { _fila valida; }

# fila_aviso_de_versao — imprime o aviso quando a versao do Spec Kit do repositorio nao e uma
# das testadas; nada quando e.
fila_aviso_de_versao() { _fila versao; }

# task_field <arquivo> <id> <campo> — Estado, Tentativas, Bloqueio, Fila ou Titulo. O Estado
# e `concluída` quando a linha tem `[X]`, e senao o que o laco guardou, ou `pendente`.
task_field() { _fila campo "$2" "$3"; }

# task_title <arquivo> <id> — a descricao da tarefa, sem id nem marcadores.
task_title() { _fila campo "$2" Titulo; }

# task_queue <arquivo> <id> — `loop` ou `manual`, pela lista manual do perfil.
task_queue() { _fila campo "$2" Fila; }

# task_block <arquivo> <id> — a tarefa no contexto da fase, com o escopo que ela declara.
task_block() { _fila bloco "$2"; }

# set_field <arquivo> <id> <campo> <valor> — grava no estado do laco, nunca na fila. Campos:
# Estado e Tentativas.
set_field() {
  local campo
  case "$3" in
    Estado) campo=estado ;;
    Tentativas) campo=tentativas ;;
    *) echo "lib-tasks: campo que o laco nao guarda: $3" >&2; return 1 ;;
  esac
  _fila grava "$2" "$campo=$4"
}

# blocked_tasks <arquivo> — um id por linha, de cada tarefa aberta bloqueada.
blocked_tasks() { _fila bloqueadas; }

# fila_seleciona — o que o laco faz agora. Primeira linha: `executar <id>`, `concluida` ou
# `parada`; as seguintes explicam.
fila_seleciona() { _fila seleciona; }

# fila_pendencias — o que faria o implement do Spec Kit parar para perguntar, uma pendencia por
# linha; nao-zero quando houver alguma. Numa rodada sem humano, qualquer uma impede o comeco.
fila_pendencias() { _fila pendencias; }

# fila_implement — o comando que chama o implement do Spec Kit na forma que o repositorio
# instalou; nao-zero, dizendo o que falta, quando nenhuma das formas esta instalada.
fila_implement() { _fila implement; }

# fila_commit_por_fora — os eventos do implement em que a extensao git do Spec Kit commitaria
# sozinha, um por linha; nao-zero quando houver algum.
fila_commit_por_fora() { _fila commit-por-fora; }

# fila_abre <arquivo> <id> <carimbo> — grava a tarefa como em andamento no estado do laco,
# registra a sessao que vai executa-la e imprime duas linhas: o id da sessao e o caminho dos
# logs dela, sem extensao.
fila_abre() { _fila abre "$2" "$3"; }

# fila_fecha <arquivo> <id> <sessao> <desfecho> [campo=valor ...] — completa o registro da sessao
# no estado do laco com o fim, o desfecho e os campos dados: `commit=<hash>` quando houve
# commit, `trabalho_guardado=<ref>` quando o laco guardou o trabalho de uma tarefa bloqueada.
fila_fecha() { shift; _fila fecha "$@"; }

# confere_marcas <arquivo> <id> — o que o turno mudou no tasks.md fora do `[X]` e das notas da
# propria tarefa, comparado ao HEAD, uma mudanca por linha. Retorna 0 sem mudanca alheia, 1 com
# alguma, e 2 quando o tasks.md nao esta no HEAD e nao ha com que comparar.
confere_marcas() { _fila confere-marcas "$2"; }

# devolve_tarefa <arquivo> <id> — a linha da tarefa volta para `[ ]` e ela fica em andamento no
# estado do laco. E o que o portao faz quando recusa o commit: o `[X]` so vale junto do commit.
devolve_tarefa() { _fila devolve "$2"; }

# registrar_tentativa <arquivo> <id> <resumo> — conta uma tentativa e decide se a tarefa
# ainda tem folga ou se bateu o teto.
#
# Este e o unico lugar que sabe o que a enesima falha significa. Build, estilo, teste,
# vazamento, segredo e revisao passam todos por aqui.
#
# Retorna:
#   0  — contou a tentativa, ainda ha folga (o chamador retem o turno)
#   10 — atingiu o teto; a tarefa foi marcada bloqueada, com o resumo como motivo
registrar_tentativa() { _fila tentativa "$2" "${3:-}"; }

# vermelho_esperado <id> <arquivo-com-a-saida-do-teste> — 0 quando a tarefa e de teste e todo
# teste que falhou foi acrescentado pelo turno. Imprime os testes que falharam.
vermelho_esperado() { _fila vermelho-esperado "$1" "$2"; }

# caminho_ignoravel <caminho> — 0 quando o caminho e artefato que o harness nunca prepara
# para commit. Definido num lugar so porque duas decisoes dependem dele e precisam
# concordar: o que o portao recusa preparar, e o que a pre-condicao de arvore limpa aceita
# encontrar. Se elas discordarem, saida de compilacao no diretorio de trabalho impede toda
# rodada de comecar, mesmo sem poder entrar em commit nenhum.
#
# Fixo aqui fica so o que e local por natureza em todo consumidor: o diretorio do harness, a
# configuracao local do agente e o estado local do Spec Kit, que o proprio `.specify/.gitignore`
# ja exclui. O resto de `.specify/` e `specs/` e planejamento versionado e nunca e ignoravel:
# uma edicao pendente ali entraria no commit da tarefa tanto quanto uma de codigo. A saida de
# compilacao vem do perfil, porque muda de pilha para pilha.
caminho_ignoravel() {
  case "$1" in
    .claude/harness|.claude/harness/*|.claude/settings.local.json) return 0 ;;
    .specify/feature.json|.specify/extensions/*/local-config.yml) return 0 ;;
    .specify/integrations/packages|.specify/integrations/packages/*) return 0 ;;
  esac
  local padrao
  for padrao in "${PERFIL_IGNORAVEL[@]:-}"; do
    [ -n "$padrao" ] || continue
    # shellcheck disable=SC2254 # o padrao do perfil e glob de proposito
    case "$1" in $padrao) return 0 ;; esac
  done
  return 1
}

# procedencia_no_indice — 0 quando nenhum comentario acrescentado no indice cita procedencia
# de planejamento; 1 quando cita, com um achado por linha na saida. Outro codigo e falha de
# leitura, e quem chama retem sem culpar a tarefa.
#
# Vale com o planejamento versionado ou nao: e o invariante de comentario, e nao a regra de
# nao-vazamento. Roda no portao, e nao no pre-commit, porque o pre-commit fica no diretorio de
# ganchos do git e recusaria tambem o commit que uma pessoa faz a mao naquele clone — o time
# passaria a esbarrar num laco que nao precisa conhecer.
procedencia_no_indice() {
  local raiz
  if ! fila_disponivel; then
    echo "lib-tasks: uv nao esta no caminho de busca — a procedencia nao pode ser conferida." >&2
    return 127
  fi
  raiz="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$_lib_tasks_dir/procedencia.py" \
    --raiz "$raiz" indice
}

# revisao_do_indice <repo_root> <dir_dos_ganchos> — a segunda passada de revisao sobre o
# indice, com os revisores e os precedentes do perfil. Retorna 0 quando o turno segue (revisao
# limpa ou revisor indisponivel), 1 com finding, registrado em `.review-pending`, e outro codigo
# quando a revisao nem chegou a rodar.
#
# Os precedentes sao relativos ao diretorio do harness instalado, irmao dos ganchos.
revisao_do_indice() {
  local raiz="$1" ganchos="$2" revisor argumentos=()
  if ! fila_disponivel; then
    echo "lib-tasks: uv nao esta no caminho de busca — a revisao nao pode rodar." >&2
    return 127
  fi
  while IFS= read -r revisor; do
    [ -n "$revisor" ] && argumentos+=(--revisor "$revisor")
  done < <(perfil_revisores_ou_padrao)
  if [ -n "${PERFIL_PRECEDENTES:-}" ] && [ -f "$ganchos/../${PERFIL_PRECEDENTES}" ]; then
    argumentos+=(--precedentes "$ganchos/../${PERFIL_PRECEDENTES}")
  elif [ -n "${PERFIL_PRECEDENTES:-}" ] && [ -f "$ganchos/${PERFIL_PRECEDENTES}" ]; then
    argumentos+=(--precedentes "$ganchos/${PERFIL_PRECEDENTES}")
  fi
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$_lib_tasks_dir/revisao.py" portao \
    --raiz "$raiz" --ganchos "$ganchos" "${argumentos[@]}"
}

# _padrao_de_nomes — os nomes de PERFIL_NOMES_PLANEJAMENTO como uma alternativa de regex
# estendida, com o ponto escapado.
_padrao_de_nomes() {
  local nome padrao=""
  for nome in "${PERFIL_NOMES_PLANEJAMENTO[@]:-}"; do
    [ -n "$nome" ] || continue
    nome="${nome//./\.}"
    padrao="${padrao:+$padrao|}$nome"
  done
  printf '%s' "$padrao"
}

# leak_scan_staged — a regra de nao-vazamento: nenhum arquivo rastreado tem nome ou conteudo
# que cite os caminhos de planejamento do perfil. Imprime o que achou no stderr e retorna
# nao-zero se houver vazamento.
#
# A regra e variavel de perfil, nao invariante de metodo: ela existe onde os artefatos de
# planejamento sao excluidos do controle de versao, e nao existe onde eles sao versionados —
# todo consumidor Spec Kit. Perfil com a regra desligada devolve limpo sem varrer nada.
#
# As duas varreduras cobrem o repositorio inteiro, nao o diff preparado, entao uma violacao
# pre-existente reprova todo commit ate ser saneada. Isso e deliberado — mas significa que
# instalar o harness num repositorio com historico exige varrer o HEAD antes da primeira
# rodada, e sanear em tarefa propria se acusar.
leak_scan_staged() {
  [ "${PERFIL_NAO_VAZAMENTO:-0}" = "1" ] || return 0
  local leak=0 padrao hits1 hits2
  padrao="$(_padrao_de_nomes)"
  if [ -z "$padrao" ]; then
    echo "leak: PERFIL_NAO_VAZAMENTO=1 sem nenhum nome em PERFIL_NOMES_PLANEJAMENTO." >&2
    return 1
  fi
  hits1="$(git ls-files | grep -E "$padrao" || true)"
  if [ -n "$hits1" ]; then
    echo "leak: nomes rastreados citam caminhos de planejamento:" >&2
    printf '%s\n' "$hits1" >&2
    leak=1
  fi
  hits2="$(git ls-files -z | xargs -r -0 grep -lE "$padrao" 2>/dev/null || true)"
  if [ -n "$hits2" ]; then
    echo "leak: conteudo rastreado cita caminhos de planejamento:" >&2
    printf '%s\n' "$hits2" >&2
    leak=1
  fi
  return "$leak"
}
