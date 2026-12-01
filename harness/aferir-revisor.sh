#!/usr/bin/env bash
# Entrega a afericao do revisor ao Python, pelo `uv`.
#
# Uso: harness/aferir-revisor.sh [as mesmas opcoes de aferir-revisor.py]
#
# O interpretador vem do `uv`, e nao de um nome de comando: `python`, `python3` e `py` mudam
# de plataforma para plataforma, e no Windows um deles e o atalho da loja da Microsoft, que
# responde a busca e falha ao ser executado.
#
# Degradacao, quando falta o `uv`: este script diz o que falta e sai 3, o mesmo codigo que a
# biblioteca de revisao usa para indisponibilidade. Nada e medido e nada e afirmado — ausencia
# de medida nunca vira aprovacao.
#
# O instalador nao copia este par de arquivos: eles aferem as definicoes de agente, que sao
# metodo, e nao rodam dentro de repositorio consumidor nenhum.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
alvo="$here/aferir-revisor.py"

if [ ! -f "$alvo" ]; then
  echo "aferir: falta $alvo" >&2
  exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "aferir: falta o uv, que resolve o interpretador Python." >&2
  echo "aferir: nada foi aferido — ausencia de interpretador nao e aprovacao." >&2
  exit 3
fi

# A afericao volta a chamar bash para invocar o revisor, porque o prompt e montado pela
# biblioteca do portao. No Windows ha mais de um executavel chamado `bash` no caminho de busca,
# e a busca de subprocesso costuma achar primeiro o do WSL, que nao roda com diretorio de
# trabalho do sistema hospedeiro. Este script ja roda no bash certo — o que o harness usa —,
# entao ele passa o proprio caminho adiante em vez de deixar a escolha para a heuristica.
export AFERIR_BASH="${AFERIR_BASH:-${BASH:-$(command -v bash)}}"

exec uv run --no-project --quiet "$alvo" "$@"
