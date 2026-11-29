#!/usr/bin/env bash
# PostToolUse / matcher Edit|Write — marcador de codigo do turno.
#
# Se o arquivo tocado e codigo (.cs / .csproj), acrescenta o caminho a `.build-pending`, uma
# linha por edicao, para que o portao de Stop saiba quais projetos o turno tocou. Qualquer
# outro arquivo sai com 0. Este gancho NUNCA bloqueia e custa quase nada.
#
# `.build-pending` e um registro de caminhos, nao um sinalizador vazio: a PRESENCA dele
# continua significando "o turno tocou codigo", e o portao remove o arquivo inteiro ao ficar
# verde. Duplicatas nao importam — o portao deduplica ao resolver os projetos.
#
# A tarefa do turno nao e descoberta aqui. Quem a escolhe e o laco, e ele grava `.turn-task`
# com a tarefa e a sessao antes de abrir a sessao. Descobrir a tarefa pela edicao fazia
# qualquer conversa aberta no repositorio herdar a tarefa em andamento do laco, e com ela o
# fechamento, a contagem de tentativas e o commit.
#
# O caminho vem da carga, lida por `carga.py`. Sem o `uv` o marcador nao e gravado, e o portao
# — que tambem precisa dele — retem o turno por conta propria.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

command -v uv >/dev/null 2>&1 || exit 0
file_path="$(PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$here/carga.py" arquivo 2>/dev/null | tr -d '\r')"

case "$file_path" in
  *.cs|*.csproj) printf '%s\n' "$file_path" >> "$here/.build-pending" ;;
esac

exit 0
