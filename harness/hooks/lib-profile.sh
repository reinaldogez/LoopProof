#!/usr/bin/env bash
# Perfil do repositorio, carregado com source pelos pontos de entrada do harness.
#
# Nada aqui roda ao ser carregado alem da propria leitura do perfil: o resto sao definicoes
# de funcao e valores padrao.
#
# A razao de existir: o harness carregava o perfil do repositorio-piloto dentro do que
# deveria ser metodo — caminho da fila, convencao de suite de teste, comandos do portao,
# precedentes do revisor e a regra de nao-vazamento estavam embutidos no fonte. Cada um
# desses e variavel por repositorio, e instalar num repositorio novo exigia editar `.sh`.
# Agora eles sao declarados num unico arquivo, e nenhum `.sh` cita nome de repositorio.
#
# O arquivo instalado e `<repo>/.claude/harness/perfil.sh`. Este lib e carregado tanto de
# `.claude/harness/` (o laco) quanto de `.claude/harness/hooks/` (os ganchos), entao a busca
# sobe um nivel quando preciso.

# ---- Valores padrao -------------------------------------------------------------------
# Todo padrao aqui e conservador: o que nao for declarado ou nao tem efeito, ou falha alto.
# Nenhum padrao faz o gate passar por omissao.

PERFIL_NOME="${PERFIL_NOME:-}"
# Arquivo de fatos verificados, so para mensagem ao agente.
PERFIL_FATOS="${PERFIL_FATOS:-}"
# Alvo de build explicito (solution ou projeto), relativo a raiz. Vazio = descoberta.
PERFIL_ALVO="${PERFIL_ALVO:-}"
# Modo de selecao de suite: "todas" | "referencia".
PERFIL_SUITES_MODO="${PERFIL_SUITES_MODO:-todas}"
# Regra de nao-vazamento: arquivo de planejamento no commit. 1 liga, 0 desliga. Repositorio
# que versiona o planejamento — todo consumidor Spec Kit — declara 0. A regra do comentario
# que cita procedencia e outra, e nao depende desta: ela vale sempre, no portao.
PERFIL_NAO_VAZAMENTO="${PERFIL_NAO_VAZAMENTO:-0}"
# Varredura deterministica de segredo no indice: 1 exige, 0 dispensa.
#
# Ligado por omissao, ao contrario da regra de nao-vazamento acima. As duas tem padroes
# opostos de proposito: nao-vazamento e regra de alguns repositorios, e ligar por omissao
# reprovaria todo commit do repositorio que versiona o proprio metodo. Segredo no indice
# e dano em qualquer repositorio, e um perfil que omite a linha quer o check — quem nao
# quer declara 0, e a decisao fica escrita onde se le.
PERFIL_GITLEAKS="${PERFIL_GITLEAKS:-1}"
# Arquivo de precedentes do revisor, relativo a `.claude/harness/`. Vazio = revisor sem
# precedentes.
PERFIL_PRECEDENTES="${PERFIL_PRECEDENTES:-}"
# Teto de tentativas antes de bloquear a tarefa, e teto de reverificacao dentro do turno.
PERFIL_TENTATIVAS_TETO="${PERFIL_TENTATIVAS_TETO:-3}"
PERFIL_REENTRADA_TETO="${PERFIL_REENTRADA_TETO:-6}"

# Arrays so ganham valor padrao se o perfil nao os declarar; escrever conteudo aqui apagaria o
# que o perfil declarou quando este lib for carregado duas vezes.
#
# O array vazio precisa existir de fato, e nao so ter o atributo: `declare -a` sozinho deixa a
# variavel sem elemento nenhum, e ai `${#array[@]}` aborta o gancho sob `set -u` em vez de cair
# no valor padrao — o perfil que omite a declaracao derruba o portao no lugar de usar o padrao
# que o omitir deveria escolher. A guarda `+x` enxerga o primeiro elemento, entao so escreve
# onde o perfil nao escreveu nada.
[ -n "${PERFIL_PORTAO+x}" ]    || declare -a PERFIL_PORTAO=()
[ -n "${PERFIL_SUITES+x}" ]    || declare -a PERFIL_SUITES=()
[ -n "${PERFIL_ENV+x}" ]       || declare -a PERFIL_ENV=()
[ -n "${PERFIL_REVISORES+x}" ] || declare -a PERFIL_REVISORES=()
# Tarefas que o laco nunca executa, qualificadas pela feature (`001-x/T007`): os ids do Spec
# Kit recomecam em T001 a cada tasks.md, entao um id sozinho seria ambiguo.
[ -n "${PERFIL_MANUAL+x}" ]    || declare -a PERFIL_MANUAL=()
# Saida de compilacao que nunca entra num commit de tarefa nem suja a arvore para o laco, em
# padrao de `case` contra o caminho relativo a raiz. O padrao e o do .NET, a unica pilha que o
# portao conhece hoje; o estado local do Spec Kit e do harness nao entra aqui, porque nao
# varia de repositorio para repositorio.
[ -n "${PERFIL_IGNORAVEL+x}" ] || declare -a PERFIL_IGNORAVEL=(
  'bin' 'bin/*' '*/bin' '*/bin/*' 'obj' 'obj/*' '*/obj' '*/obj/*'
  'publish/*' '*/publish/*' '*.zip'
)
# Linhas a mais na exclusao local do repositorio, alem dos arquivos que o proprio instalador
# grava. Vazio por omissao: a exclusao local esconde do git, e esconder o que o time versiona
# e o erro que ela nao pode cometer.
[ -n "${PERFIL_EXCLUIR+x}" ]   || declare -a PERFIL_EXCLUIR=()
# O que a regra de nao-vazamento procura, por nome e por conteudo, nos arquivos rastreados.
# So tem efeito com PERFIL_NAO_VAZAMENTO=1.
[ -n "${PERFIL_NOMES_PLANEJAMENTO+x}" ] || declare -a PERFIL_NOMES_PLANEJAMENTO=(
  'CLAUDE.md' '.specify' '.claude'
)

# ---- Carga ----------------------------------------------------------------------------

# perfil_arquivo <dir_do_chamador> — imprime o caminho do perfil, se existir.
perfil_arquivo() {
  local d="$1"
  if [ -f "$d/perfil.sh" ]; then printf '%s\n' "$d/perfil.sh"; return 0; fi
  if [ -f "$d/../perfil.sh" ]; then printf '%s\n' "$d/../perfil.sh"; return 0; fi
  return 1
}

# carrega_perfil <dir_do_chamador> — le o perfil. Retorna 1 se nao houver arquivo.
carrega_perfil() {
  local f
  f="$(perfil_arquivo "$1")" || return 1
  # shellcheck disable=SC1090
  . "$f"
  PERFIL_ARQUIVO="$f"
  return 0
}

# perfil_exige <dir_do_chamador> — carrega e aborta com mensagem se faltar.
# Sai com 1 (e nao 2) de proposito: repositorio sem perfil e erro de instalacao, nao de
# codigo do agente. Prender o turno nao ajuda, porque o agente nao instala o proprio harness.
perfil_exige() {
  if ! carrega_perfil "$1"; then
    echo "perfil: nenhum perfil.sh instalado ao lado dos ganchos." >&2
    echo "perfil: o harness nao roda sem perfil — instale um antes de soltar o laco." >&2
    exit 1
  fi
}

# ---- Consultas derivadas ---------------------------------------------------------------

# perfil_exporta_env — exporta as variaveis declaradas em PERFIL_ENV para os comandos do
# portao. Serve, por exemplo, para desligar um gancho de pre-commit do repositorio enquanto
# o laco roda, evitando que a mesma verificacao pague duas vezes por tarefa.
perfil_exporta_env() {
  local kv
  for kv in "${PERFIL_ENV[@]:-}"; do
    [ -n "$kv" ] || continue
    export "${kv?}"
  done
}

# perfil_portao_ou_padrao — imprime, uma por linha, as etapas do portao. Sem declaracao no
# perfil, cai nas tres etapas classicas, que valem para qualquer repositorio .NET.
perfil_portao_ou_padrao() {
  if [ "${#PERFIL_PORTAO[@]}" -gt 0 ]; then
    printf '%s\n' "${PERFIL_PORTAO[@]}"
  else
    printf '%s\n' 'dotnet build {alvo}' 'dotnet format style {alvo} --verify-no-changes'
  fi
}

# perfil_revisores_ou_padrao — imprime, um por linha, os revisores da segunda passada.
#
# E variavel de perfil porque cada nome na lista e uma chamada de modelo por turno: o
# repositorio decide o que paga. O padrao roda todos os revisores que o harness traz, porque
# revisar de menos por omissao e a direcao errada de errar — quem quiser menos declara menos,
# e a decisao fica escrita.
#
# Nome que nao corresponde a uma definicao instalada nao reprova nada: a invocacao falha e cai
# no ramo de indisponibilidade, que libera o turno. Errar o nome aqui compra silencio, nao
# bloqueio.
perfil_revisores_ou_padrao() {
  if [ "${#PERFIL_REVISORES[@]}" -gt 0 ]; then
    printf '%s\n' "${PERFIL_REVISORES[@]}"
  else
    printf '%s\n' 'task-reviewer' 'security-reviewer'
  fi
}
