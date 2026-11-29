#!/usr/bin/env bash
# Biblioteca da fila de trabalho, para ser carregada com source pelo laco.
#
# Nada aqui roda ao ser carregado: sao apenas definicoes de funcao.
#
# A fila e o `tasks.md` do Spec Kit, na feature que o proprio Spec Kit aponta. Ler a fila,
# guardar o estado do laco, decidir qual tarefa anda e olhar a arvore de trabalho sao trabalho
# de dado estruturado, e por isso vivem em Python, em `fila.py` e nos vizinhos dele; as funcoes
# abaixo sao a casca que o laco chama. O estado do laco — em andamento, tentativas, bloqueio —
# fica fora da fila, num JSON por feature: a fila so ganha o `[X]` que o implement do Spec Kit
# escreve. O portao de fim de turno nao passa por aqui: ele inteiro e `portao.py`.
#
# O primeiro argumento das funcoes que recebem `<arquivo>` e o caminho que `tasks_file`
# devolveu. Ele continua na assinatura para que quem chama mude so onde o comportamento muda;
# a feature e resolvida de novo a cada chamada, pela mesma regra.
#
# Dependencia: `uv`, que resolve o interpretador. Sem ele nenhuma funcao responde, e o laco nao
# comeca.

_lib_tasks_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# fila_disponivel — 0 quando o `uv` esta no caminho de busca.
fila_disponivel() { command -v uv >/dev/null 2>&1; }

# _fila <comando> [argumentos] — chama `fila.py` com a raiz do repositorio, as tarefas manuais,
# o teto de tentativas e os caminhos ignoraveis do perfil.
_fila() {
  local raiz m p extras=()
  if ! fila_disponivel; then
    echo "lib-tasks: uv nao esta no caminho de busca — a fila do Spec Kit nao pode ser lida." >&2
    return 127
  fi
  raiz="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  for m in "${PERFIL_MANUAL[@]:-}"; do
    [ -n "$m" ] && extras+=(--manual "$m")
  done
  for p in "${PERFIL_IGNORAVEL[@]:-}"; do
    [ -n "$p" ] && extras+=(--ignoravel "$p")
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

# fila_arvore_suja — o que a arvore de trabalho tem fora do que nunca entra num commit de
# tarefa, em `git status --porcelain`; nao-zero quando houver algo. O criterio e o mesmo que o
# portao usa para decidir o que preparar.
fila_arvore_suja() { _fila arvore-suja; }

# fila_commits_por_fora <base> <marcador-do-portao> — os commits desde <base> que nao sao o que o
# portao gravou no marcador, em `git log --oneline`; nao-zero quando houver algum.
fila_commits_por_fora() { _fila commits-por-fora "$1" "$2"; }

# fila_guarda <ref> <mensagem> [base] — guarda o trabalho da arvore num commit fora da branch,
# apontado por <ref>, e volta a arvore a <base>. Imprime o commit guardado, ou nada quando nao
# havia o que guardar; falhando antes de guardar, sai com nao-zero sem mexer na arvore.
fila_guarda() { _fila guarda "$@"; }

# turno_grava <arquivo> <tarefa> <sessao> — escreve o marcador de turno; o formato e o de
# `turno.py`, que e quem o le.
turno_grava() {
  PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$_lib_tasks_dir/turno.py" grava "$@"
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
