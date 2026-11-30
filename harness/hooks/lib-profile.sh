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
#
# O Python le o perfil por este mesmo arquivo: `perfil.py` carrega este lib e o perfil pelo
# `bash` e recebe cada variavel de volta. Os padroes daqui valem para os dois lados; o que so o
# portao consulta — as etapas e os revisores sem declaracao — tem o padrao em `perfil.py`.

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
# Modelo de cada ferramenta: o agente que executa a tarefa e os dois revisores que o harness
# traz. O laco e os revisores os recebem na linha de comando de cada sessao, entao editar aqui
# vale a partir da proxima iteracao, sem reinstalar. O revisor de seguranca fica no modelo mais
# forte por omissao: o que ele deixa passar nao volta a ser olhado antes do commit.
PERFIL_MODELO_LACO="${PERFIL_MODELO_LACO:-claude-opus-5-5}"
PERFIL_MODELO_REVISOR_SEGURANCA="${PERFIL_MODELO_REVISOR_SEGURANCA:-claude-opus-5-5}"
PERFIL_MODELO_REVISOR_TAREFA="${PERFIL_MODELO_REVISOR_TAREFA:-claude-sonnet-5-5}"
# Modelo dos agentes da auditoria de seguranca: os tres eixos e o consolidador. No modelo mais
# forte por omissao, pela mesma razao do revisor de seguranca, e porque a auditoria e a unica
# leitura do efeito somado de varias tarefas.
PERFIL_MODELO_AUDITORIA="${PERFIL_MODELO_AUDITORIA:-claude-opus-5-5}"
# Quando o laco roda a auditoria de seguranca. O revisor do portao le o diff de uma tarefa; so a
# auditoria le o que varias tarefas compuseram, e ela custa tres sessoes do modelo forte.
#   sob-demanda ..... so pelo botao da janela; custo zero no laco (o padrao)
#   checkpoint ...... ao fim de cada fase que o Spec Kit fecha com **Checkpoint**:, uma por
#                     user story
#   fim-da-feature .. quando a fila da feature acaba
#   a-cada .......... a cada PERFIL_AUDITORIA_A_CADA tarefas commitadas
PERFIL_AUDITORIA="${PERFIL_AUDITORIA:-sob-demanda}"
PERFIL_AUDITORIA_A_CADA="${PERFIL_AUDITORIA_A_CADA:-0}"
# O que ela le: "acumulado" (o padrao: o que mudou desde a ultima auditoria limpa e o codigo que
# isso alcanca) ou "repositorio" (tudo, a cada vez, e mais caro).
PERFIL_AUDITORIA_ESCOPO="${PERFIL_AUDITORIA_ESCOPO:-acumulado}"
# O que o laco faz com um achado: "para" (o padrao: a rodada para com o relatorio) ou "segue" (o
# relatorio fica em .claude/harness/auditoria/ para o time levar ao /speckit.tasks; o laco nao
# escreve tarefa na fila).
PERFIL_AUDITORIA_ACHADO="${PERFIL_AUDITORIA_ACHADO:-para}"
# So o laco, sem o harness: 1 tira o portao inteiro — build, estilo, teste, vermelho esperado,
# procedencia, segredo, revisores e a conferencia do `[X]` — e o laco passa a commitar sozinho a
# tarefa que ganhou o `[X]`, com um rodape que diz que ela nao passou pelo portao. Desligado por
# omissao: e escolha explicita do time, anunciada a cada rodada e gravada em cada sessao.
PERFIL_SO_LACO="${PERFIL_SO_LACO:-0}"
# Quem commita no modo so o laco: "laco" (o padrao) ou "extensao-git", para o time que ja usa o
# auto-commit da extensao git do Spec Kit. No segundo, o laco deixa de exigir o auto-commit
# desligado e confere que a sessao deixou um commit so, com o [X] da tarefa.
PERFIL_SO_LACO_COMMIT="${PERFIL_SO_LACO_COMMIT:-laco}"
# A mensagem do commit da tarefa: "titulo" (a descricao da tarefa), "conventional" (tipo pela
# tabela PERFIL_COMMIT_TIPOS) ou "modelo" (PERFIL_COMMIT_MODELO, com {id}, {titulo}, {feature},
# {historia} e {fase}). PERFIL_COMMIT_ID=1 poe o id da tarefa no titulo. O padrao e o de sempre:
# a descricao, sem id e sem rodape.
PERFIL_COMMIT_FORMATO="${PERFIL_COMMIT_FORMATO:-titulo}"
PERFIL_COMMIT_MODELO="${PERFIL_COMMIT_MODELO:-{titulo\}}"
PERFIL_COMMIT_ID="${PERFIL_COMMIT_ID:-0}"
# Quem assina o commit da tarefa: vazio herda o git config de quem roda; declarado, os dois
# juntos, separa no historico o que o laco commitou. E a assinatura criptografica: "herda" (o
# git config decide), "nunca" ou "exigir". O laco confere antes da rodada que a assinatura,
# quando houver, funciona sem pedir senha.
PERFIL_COMMIT_AUTOR_NOME="${PERFIL_COMMIT_AUTOR_NOME:-}"
PERFIL_COMMIT_AUTOR_EMAIL="${PERFIL_COMMIT_AUTOR_EMAIL:-}"
PERFIL_COMMIT_ASSINATURA="${PERFIL_COMMIT_ASSINATURA:-herda}"
# Em que branch o laco commita: "atual" (a da rodada), "feature" (laco/<feature>) ou "rodada"
# (laco/<feature>/<carimbo>). E o push: "nunca" (o padrao, e o unico ate o time escolher) ou
# "fim-da-rodada", para PERFIL_PUSH_REMOTO. Push e sair da maquina; nunca vai para branch
# protegida.
PERFIL_COMMIT_BRANCH="${PERFIL_COMMIT_BRANCH:-atual}"
PERFIL_PUSH="${PERFIL_PUSH:-nunca}"
PERFIL_PUSH_REMOTO="${PERFIL_PUSH_REMOTO:-origin}"
# Tamanho maximo do commit de uma tarefa, em arquivos e em linhas acrescentadas mais removidas.
# Acima disso o portao retem e conta tentativa. Zero e sem teto, o padrao.
PERFIL_COMMIT_MAX_ARQUIVOS="${PERFIL_COMMIT_MAX_ARQUIVOS:-0}"
PERFIL_COMMIT_MAX_LINHAS="${PERFIL_COMMIT_MAX_LINHAS:-0}"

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
# O tipo do Conventional Commits por secao ou fase da tarefa, em "chave=tipo", na ordem; vazio
# usa a tabela padrao (Tests=test, Setup=chore, *=feat). E os rodapes do commit: "tarefa"
# (Tarefa: T002) e "sessao" (Sessao: <id>). Com o portao desligado, "Portao: desligado" entra
# sempre, declarado ou nao.
[ -n "${PERFIL_COMMIT_TIPOS+x}" ]   || declare -a PERFIL_COMMIT_TIPOS=()
[ -n "${PERFIL_COMMIT_RODAPES+x}" ] || declare -a PERFIL_COMMIT_RODAPES=()
# Branches em que o laco nao comeca a rodada, em padrao de nome (`main`, `release/*`). Vazio por
# omissao: protecao que o time nao declarou nao e adivinhada.
[ -n "${PERFIL_BRANCHES_PROTEGIDAS+x}" ] || declare -a PERFIL_BRANCHES_PROTEGIDAS=()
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
