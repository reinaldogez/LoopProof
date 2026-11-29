#!/usr/bin/env bash
# Gancho nativo de pre-commit — guarda de nao-vazamento.
#
# Instalado como `.git/hooks/pre-commit` pelo instalador, e portanto NAO rastreado: o
# proprio arquivo nao pode aparecer no repositorio sem violar a regra que ele defende.
#
# Esta e a camada UNICA de nao-vazamento. Antes havia tres: uma guarda de ferramenta que
# inspecionava o comando antes de rodar, uma varredura embutida no portao de fim de turno,
# e esta. Tres implementacoes da mesma regra, com tres formatos de falha diferentes, e duas
# delas incapazes de cobrir um commit feito a mao ou um repositorio sem o harness instalado.
# Esta cobre os tres casos — commit do agente, commit do portao e commit humano — porque
# quem a dispara e o proprio controle de versao. A implementacao dos padroes continua uma
# so, em `leak_scan_staged`, e este arquivo apenas a invoca.
#
# So a regra de arquivo de planejamento mora aqui, e ela e do perfil: com
# `PERFIL_NAO_VAZAMENTO=0`, o caso de todo consumidor Spec Kit, o gancho passa direto. O
# comentario que cita procedencia e conferido no portao, e nao aqui, porque este gancho vale
# tambem para o commit que uma pessoa faz a mao no mesmo clone.
#
# Falhar aqui recusa o commit. Quando quem commitava era o portao, o caminho de commit
# recusado devolve a tarefa para em-andamento, conta a tentativa e imprime esta saida.
set -uo pipefail

root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
hooks="$root/.claude/harness/hooks"

if [ ! -f "$hooks/lib-tasks.sh" ]; then
  echo "pre-commit: harness ausente em .claude/harness/hooks — nada a verificar." >&2
  exit 0
fi

# shellcheck source=lib-profile.sh
. "$hooks/lib-profile.sh"
carrega_perfil "$hooks" || true
# shellcheck source=lib-tasks.sh
. "$hooks/lib-tasks.sh"

if ! leak_scan_staged; then
  echo "pre-commit: commit recusado — remova as referencias acusadas e tente de novo." >&2
  exit 1
fi

exit 0
