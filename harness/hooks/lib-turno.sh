#!/usr/bin/env bash
# Formato do marcador de turno, carregado com source por quem o escreve e por quem o le.
#
# Nada aqui roda ao ser carregado: sao apenas definicoes de funcao.
#
# Por que existe. `.turn-task` guardava so o id da tarefa, e era lido cru — `cat` do arquivo
# valia como id em tres pontos diferentes. Enquanto o conteudo foi um campo so isso nao
# custava nada; passando a guardar tambem de qual sessao o marcador veio, cada leitor cru
# viraria um lugar a mais que precisa saber do formato, e um deles a esquecer. Aqui o formato
# e conhecido num lugar so.
#
# O formato e de uma linha por campo, na ordem:
#   1. id da tarefa
#   2. id da sessao que gravou o marcador (pode faltar)
#
# A primeira linha continua sendo exatamente o que o arquivo inteiro era antes, e por isso um
# marcador escrito pelo formato antigo continua legivel: ele le como tarefa sem sessao. Isso
# importa porque o marcador sobrevive entre versoes do harness — ele e estado de tempo de
# execucao, nao artefato instalado, e uma instalacao nova pode encontrar um marcador que a
# anterior deixou no meio de um turno.
#
# Marcador sem sessao registrada nao pertence a ninguem, entao ninguem o reivindica e ninguem
# o apaga. O veredito de quem nao e dono esta em quem chama, nao aqui: esta biblioteca so
# responde de quem o marcador e.

# turno_grava <arquivo> <tarefa> <sessao> — escreve o marcador com os dois campos.
# A sessao pode vir vazia; nesse caso o marcador nasce sem dono, que e o mesmo estado de um
# marcador escrito pela versao anterior do harness.
turno_grava() {
  local arquivo="$1" tarefa="$2" sessao="${3:-}"
  printf '%s\n%s\n' "$tarefa" "$sessao" > "$arquivo"
}

# turno_tarefa <arquivo> — imprime o id da tarefa registrada, ou nada se o arquivo faltar.
turno_tarefa() {
  [ -f "$1" ] || return 0
  sed -n '1p' "$1" 2>/dev/null | tr -d '\r'
}

# turno_sessao <arquivo> — imprime o id da sessao que gravou o marcador. Imprime vazio para o
# marcador sem dono, tanto o do formato antigo quanto o gravado sem sessao a registrar.
turno_sessao() {
  [ -f "$1" ] || return 0
  sed -n '2p' "$1" 2>/dev/null | tr -d '\r'
}

# turno_e_meu <arquivo> <sessao_atual> — 0 quando o turno corrente pode reivindicar o
# marcador, 1 quando o marcador e de outra sessao.
#
# Os dois casos de id ausente respondem 0, e por razoes distintas que dao no mesmo lugar.
# Marcador sem dono nao tem de quem ser reivindicado, e recusa-lo deixaria o marcador do
# formato antigo orfao para sempre. Sessao corrente desconhecida acontece onde o gancho e
# dirigido sem carga de entrada — a prova do fixture, uma chamada a mao — e ali tratar tudo
# como alheio faria o portao deixar de exercer a autoridade que ele legitimamente tem.
#
# As duas frouxidoes erram para o mesmo lado: reivindicar demais, nunca prender de menos. O
# custo de reivindicar um marcador que nao era seu e um turno a mais de portao; o de recusar
# um que era e uma tarefa que nunca fecha.
turno_e_meu() {
  local arquivo="$1" atual="${2:-}" dono
  [ -f "$arquivo" ] || return 0
  dono="$(turno_sessao "$arquivo")"
  [ -n "$dono" ] || return 0
  [ -n "$atual" ] || return 0
  [ "$dono" = "$atual" ]
}
