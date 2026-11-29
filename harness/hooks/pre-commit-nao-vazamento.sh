#!/usr/bin/env bash
# Gancho nativo de pre-commit — guarda de nao-vazamento.
#
# Instalado como `.git/hooks/pre-commit` pelo instalador, e portanto NAO rastreado: o
# proprio arquivo nao pode aparecer no repositorio sem violar a regra que ele defende.
#
# Esta e a camada UNICA de nao-vazamento. Ela cobre o commit do agente, o do portao e o humano,
# porque quem a dispara e o proprio controle de versao. A regra mora em `nao_vazamento.py`, e
# este arquivo apenas a invoca.
#
# So o perfil que liga a regra instala este gancho; todo consumidor Spec Kit a deixa desligada,
# porque versiona o planejamento. O comentario que cita procedencia e conferido no portao, e nao
# aqui, porque este gancho vale tambem para o commit que uma pessoa faz a mao no mesmo clone.
#
# Falhar aqui recusa o commit. Quando quem commitava era o portao, o caminho de commit
# recusado devolve a tarefa para `[ ]`, conta a tentativa e imprime esta saida. Sem o `uv` a
# regra nao pode ser conferida, e o commit e recusado dizendo isso: quem ligou a regra quer que
# nenhum commit passe sem ela.
set -uo pipefail

root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
harness="$root/.claude/harness"

if [ ! -f "$harness/hooks/nao_vazamento.py" ]; then
  echo "pre-commit: harness ausente em .claude/harness/hooks — nada a verificar." >&2
  exit 0
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "pre-commit: uv nao esta no caminho de busca — a regra de nao-vazamento nao pode ser" >&2
  echo "pre-commit: conferida, e o commit fica recusado. Instale com 'winget install astral-sh.uv'," >&2
  echo "pre-commit: 'brew install uv' ou o instalador de https://docs.astral.sh/uv/." >&2
  exit 1
fi

if ! PYTHONDONTWRITEBYTECODE=1 uv run --no-project --quiet "$harness/hooks/nao_vazamento.py" \
  --raiz "$root" --perfil "$harness/perfil.sh"; then
  echo "pre-commit: commit recusado — remova as referencias acusadas e tente de novo." >&2
  exit 1
fi

exit 0
