#!/usr/bin/env bash
# Dublê do binário de varredura de segredo, instalado pela travessia como `gitleaks`.
#
# Por que existe. A varredura é dependência de AMBIENTE: o harness não a empacota, e por isso
# ela pode simplesmente não estar na máquina onde a travessia roda. Depender do binário real
# faria a prova mudar de resultado conforme a máquina — verde onde alguém instalou, vermelha
# onde ninguém instalou — e uma prova que responde à máquina em vez de responder ao código não
# prova nada. Pior: o ramo mais importante (o fail-closed da ausência) só apareceria justamente
# onde o binário faltasse, que é onde ninguém está olhando.
#
# O dublê fixa os três desfechos que a varredura de segredo do portão distingue, sem depender de instalação:
#   limpo   — status 0, índice sem segredo.
#   achou   — status 1, com o relatório no formato que a ferramenta emite.
#   quebrou — status 2, a ferramenta falhando sem emitir veredito (config inválida, repo
#             ilegível). O gate trata isso como retenção também, mas por outro motivo, e a
#             distinção entre "achou" e "não consegui decidir" é o que se quer verificar.
#
# O que ele NÃO devolve: a detecção de verdade. Se regex e entropia acertam a chave literal é
# pergunta para a ferramenta, não para o harness — o que se prova aqui é o que o PORTÃO faz com
# cada resposta dela. A ausência do binário não precisa de dublê: prova-se tirando-o do caminho
# de busca, que é o estado natural da máquina sem instalação.
#
# Seleção explícita, nunca por acidente: sem `PROVA_GITLEAKS_MODO` declarada ele recusa
# responder, com um status que não colide com nenhum dos três desfechos acima. Uma invocação
# por descuido falha alto em vez de virar veredito silencioso.
set -uo pipefail

modo="${PROVA_GITLEAKS_MODO:-}"

if [ -z "$modo" ]; then
  echo "duble-gitleaks: PROVA_GITLEAKS_MODO nao declarada — recusando responder." >&2
  echo "duble-gitleaks: a selecao do duble e explicita; invocacao por acidente nao vira veredito." >&2
  exit 64
fi

case "$modo" in
  limpo)
    # Silêncio e status zero: é assim que a ferramenta reporta índice limpo.
    exit 0
    ;;

  achou)
    # Status 1 é o que a ferramenta devolve quando encontra. O corpo imita o relatório real
    # o suficiente para a travessia verificar que o gate o preserva inteiro no marcador —
    # arquivo, linha e regra são o que o próximo turno precisa para corrigir a linha certa.
    cat <<'EOF'
Finding:     AKIA****************
Secret:      AKIA****************
RuleID:      aws-access-token
Entropy:     3.521568
File:        src/Prova.Api/appsettings.json
Line:        12
Commit:      0000000000000000000000000000000000000000
Fingerprint: src/Prova.Api/appsettings.json:aws-access-token:12
EOF
    echo "duble-gitleaks: 1 leak encontrado (enlatado)." >&2
    exit 1
    ;;

  quebrou)
    # Nem 0 nem 1: a ferramenta não chegou a decidir. O gate não pode ler isto como limpo.
    echo "duble-gitleaks: falha simulada de configuracao — sem veredito sobre o indice." >&2
    exit 2
    ;;

  *)
    echo "duble-gitleaks: modo desconhecido: $modo" >&2
    exit 64
    ;;
esac
