#!/usr/bin/env bash
# Dublê do binário do agente, instalado pela travessia como um executável chamado `claude`.
#
# Por que existe. A travessia dirige o portão com o binário do agente FORA do caminho de
# busca, de propósito: a segunda passada de revisão chama um modelo, e um script que
# atravessa ramos de decisão não pode custar dinheiro nem devolver veredito que varia entre
# rodadas. O preço dessa decisão foi cobertura: `lib-review.sh` passou a ficar permanentemente
# de fora das asserções, e regressão ali deixou de ser detectável de graça. Este dublê devolve
# os três desfechos de `review_gate` — finding, limpo, indisponível — de forma determinística
# e sem chamar modelo nenhum.
#
# O que ele NÃO devolve: o julgamento do modelo. Se a revisão de verdade reprova o diff certo
# e absolve o diff honesto é outra pergunta, e ela tem prova própria em `provar-revisor.sh`,
# que exige o binário de verdade e recusa passar em silêncio sem ele.
#
# Seleção explícita, nunca por acidente: sem `PROVA_DUBLE_MODO` declarada ele recusa
# responder. Uma invocação por descuido cai no ramo de indisponibilidade do `review_gate` e a
# asserção que esperava veredito falha alto, em vez de passar com uma degradação silenciosa.
set -uo pipefail

# O invocador entrega o prompt pela entrada padrão. Consumir é obrigatório: sem isso quem
# escreve morre de cano quebrado antes de terminar, e a falha aparece como indisponibilidade.
cat > /dev/null

modo="${PROVA_DUBLE_MODO:-}"

if [ -z "$modo" ]; then
  echo "duble-agente: PROVA_DUBLE_MODO nao declarada — recusando responder." >&2
  echo "duble-agente: a selecao do duble e explicita; invocacao por acidente nao vira veredito." >&2
  exit 64
fi

case "$modo" in
  finding)
    # O veredito do gate é textual e ancorado em `^# Finding <n>:` — é esse contrato que o
    # relatório abaixo honra, e é ele que a travessia verifica. O corpo segue o formato que o
    # revisor emite em modo auto: sem a linha de supressão, que só existe no modo manual.
    cat <<'EOF'
Revisão de F01 (1 finding(s) ≥0.8)

# Finding 1: ESCOPO: `src/Prova.Nucleo/Calculadora.cs:1`
* Confiança: 0.95
* Descrição: relatório enlatado do dublê, para exercitar o caminho de reprovação da revisão.
* Cenário: o gate escreve .review-pending, devolve a tarefa para em-andamento e conta tentativa.
* Correção: nenhuma — este finding não descreve o código, descreve o desfecho sob teste.
EOF
    exit 0
    ;;

  limpo)
    echo "Revisão de F01 — nada a sinalizar"
    exit 0
    ;;

  infra)
    # Rede, limite de taxa, tempo estourado ou binário ausente: o processo falha e o gate
    # trata isso como indisponibilidade, não como veredito. Sair diferente de zero é a única
    # coisa que importa aqui; o texto vai para o fluxo de erro, que o invocador descarta.
    echo "duble-agente: indisponivel por infraestrutura simulada." >&2
    exit 1
    ;;

  *)
    echo "duble-agente: modo desconhecido: $modo" >&2
    exit 64
    ;;
esac
