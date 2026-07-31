#!/usr/bin/env bash
# Acha um interpretador python utilizavel e entrega a afericao para ele.
#
# Uso: harness/aferir-revisor.sh [as mesmas opcoes de aferir-revisor.py]
#
# Por que existe um lancador em bash para um script em python.
#
# Nao ha nome de comando que sirva nas tres plataformas. Em Linux e macOS recentes so existe
# `python3`; muitas distribuicoes nao instalam mais `python` nenhum. No Windows, o instalador
# oficial e o gerenciador de pacotes registram `python`, e `python3` costuma ser o atalho de
# execucao que a loja da Microsoft planta no caminho de busca.
#
# Esse atalho e o motivo de a verificacao aqui EXECUTAR o interpretador em vez de so procurar
# o arquivo. Ele existe como executavel — `command -v python3` responde com sucesso — mas ao
# ser chamado imprime um convite para instalar da loja e sai diferente de zero. Uma verificacao
# por presenca aprovaria esse atalho, e a afericao morreria com uma mensagem de propaganda no
# lugar de um relatorio.
#
# Degradacao, quando nao ha interpretador: este script diz o que falta e sai 3, o mesmo codigo
# que a biblioteca de revisao usa para indisponibilidade. Nada e medido e nada e afirmado —
# ausencia de medida nunca vira aprovacao.
#
# O python nao entra no harness instalado. O instalador nao copia este par de arquivos: eles
# aferem as definicoes de agente, que sao metodo, e nao rodam dentro de repositorio consumidor
# nenhum. Os ganchos continuam sendo bash puro.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
alvo="$here/aferir-revisor.py"

if [ ! -f "$alvo" ]; then
  echo "aferir: falta $alvo" >&2
  exit 1
fi

# Versao minima 3.8: o script usa f-string com `=` e anotacoes que abaixo disso nao compilam,
# e um interpretador velho falharia com erro de sintaxe, que e ilegivel para quem so queria
# rodar a afericao.
util() {
  "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1
}

py=""
for candidato in "${AFERIR_PYTHON:-}" python3 python py; do
  [ -n "$candidato" ] || continue
  command -v "$candidato" >/dev/null 2>&1 || continue
  if util "$candidato"; then py="$candidato"; break; fi
done

if [ -z "$py" ]; then
  echo "aferir: nenhum interpretador python 3.8+ utilizavel no caminho de busca." >&2
  echo "aferir: tentei python3, python e py. Aponte um com AFERIR_PYTHON=<comando>." >&2
  echo "aferir: nada foi aferido — ausencia de interpretador nao e aprovacao." >&2
  exit 3
fi

# A afericao volta a chamar bash para invocar o revisor, porque o prompt e montado pela
# biblioteca do portao. No Windows ha mais de um executavel chamado `bash` no caminho de busca,
# e a busca de subprocesso costuma achar primeiro o do WSL, que nao roda com diretorio de
# trabalho do sistema hospedeiro. Este script JA e o bash certo — o que o harness usa —, entao
# ele passa o proprio caminho adiante em vez de deixar a escolha para a heuristica de busca.
export AFERIR_BASH="${AFERIR_BASH:-${BASH:-$(command -v bash)}}"

exec "$py" "$alvo" "$@"
