#!/usr/bin/env bash
# Varredura de nao-vazamento contra o HEAD de um repositorio, antes da primeira rodada.
#
# Uso: harness/verificar-nao-vazamento.sh <caminho-do-repositorio>
#
# Por que rodar isto ANTES de instalar e soltar o laco. Os dois primeiros checks varrem o
# repositorio inteiro, nao o diff preparado. Numa base greenfield isso nao tem custo, porque
# nao ha passado. Num repositorio com historico, qualquer violacao pre-existente reprova
# TODO commit, para sempre, contando uma tentativa a cada volta — tres voltas bloqueiam uma
# tarefa correta, e a causa nao esta no diff dela.
#
# Se algum check acusar, o saneamento e tarefa propria, anterior a fila, com sessao propria.
# Nunca de brinde dentro de outra tarefa: saneamento herdado no commit de outra tarefa e
# exatamente o que o eixo de escopo do revisor reprova.
#
# O terceiro check aqui e mais amplo que o do gancho de pre-commit de proposito: aquele olha
# so o diff preparado, e o que interessa neste momento e saber se o HISTORICO ja carrega
# marcador de processo. O padrao de identificador curto de tarefa tem superficie de falso
# positivo maior num repositorio com codigo real — se acusar, leia antes de sanear.
set -uo pipefail

destino="${1:-.}"
if [ ! -d "$destino/.git" ]; then
  echo "verificar: $destino nao e a raiz de um repositorio git." >&2
  exit 1
fi
cd "$destino" || exit 1

falhou=0

echo "== check 1 — nomes rastreados citam caminhos de planejamento =="
h1="$(git ls-files | grep -E 'CLAUDE\.md|\.specify|\.claude' || true)"
if [ -n "$h1" ]; then printf '%s\n' "$h1"; falhou=1; else echo "  (vazio)"; fi

echo "== check 2 — conteudo rastreado cita caminhos de planejamento =="
h2="$(git ls-files -z | xargs -r -0 grep -lE '\.claude|\.specify|CLAUDE\.md' 2>/dev/null || true)"
if [ -n "$h2" ]; then printf '%s\n' "$h2"; falhou=1; else echo "  (vazio)"; fi

echo "== check 3 — historico carrega marcador de processo =="
h3="$(git ls-files -z | xargs -r -0 grep -nE 'plan §|service-spec §|naming §|spec §|research §|\(D[0-9]\)|\bT[0-9]{2}\b' 2>/dev/null || true)"
if [ -n "$h3" ]; then printf '%s\n' "$h3"; falhou=1; else echo "  (vazio)"; fi

echo
if [ "$falhou" -ne 0 ]; then
  echo "verificar: ha vazamento pre-existente. Saneie em tarefa propria ANTES da primeira rodada."
  exit 1
fi
echo "verificar: HEAD limpo nos tres checks."
exit 0
