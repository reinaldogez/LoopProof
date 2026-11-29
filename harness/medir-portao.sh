#!/usr/bin/env bash
# Mede o tempo de parede do portao completo num repositorio, para saber se o teto de tempo
# do gancho de Stop cobre a pior combinacao com folga.
#
# Uso: harness/medir-portao.sh <caminho-do-repositorio>
#
# Por que isto importa. O gancho de Stop tem teto de tempo, e quando ele estoura o processo
# morre por sinal: o trap apaga os dois marcadores e a tarefa fica orfa — nem commitada, nem
# com tentativa contada, nem retomavel pelo registro do turno. Descobrir isso durante uma
# rodada custa a rodada; descobrir aqui custa uma medicao.
#
# O que a medicao NAO cobre: a invocacao da revisao, que tem teto proprio, e o tempo de
# baixar imagens de contentor pela primeira vez. Deixe as imagens ja baixadas antes de
# soltar a primeira rodada — baixar dentro do turno consome o teto do portao.
set -uo pipefail

destino="${1:-.}"
if [ ! -d "$destino/.git" ]; then
  echo "medir: $destino nao e a raiz de um repositorio git." >&2
  exit 1
fi
cd "$destino" || exit 1

if [ ! -f ".claude/harness/perfil.sh" ]; then
  echo "medir: nenhum perfil instalado em .claude/harness/perfil.sh." >&2
  exit 1
fi
# shellcheck source=/dev/null
. ".claude/harness/hooks/lib-profile.sh"
# shellcheck source=/dev/null
. ".claude/harness/perfil.sh"

alvo="${PERFIL_ALVO:-}"
if [ -z "$alvo" ]; then
  alvo="$(git ls-files | grep -E '\.(slnx|sln)$' | head -n1)"
fi
[ -n "$alvo" ] || { echo "medir: nenhum alvo de build encontrado." >&2; exit 1; }

teto="${TETO_STOP:-1800}"
total=0

cronometrar() {
  local rotulo="$1"; shift
  local ini fim dur
  ini="$(date +%s)"
  "$@" >/dev/null 2>&1
  local st=$?
  fim="$(date +%s)"
  dur=$((fim - ini))
  total=$((total + dur))
  printf '%-58s %5ss  %s\n' "$rotulo" "$dur" "$([ $st -eq 0 ] && echo verde || echo VERMELHO)"
}

echo "medir: perfil ${PERFIL_NOME:-<sem nome>} · alvo $alvo · teto do Stop ${teto}s"
echo

for etapa in "${PERFIL_PORTAO[@]:-}"; do
  [ -n "$etapa" ] || continue
  cmd="${etapa//\{alvo\}/\"$alvo\"}"
  cronometrar "$etapa" bash -c "$cmd"
done

for s in "${PERFIL_SUITES[@]:-}"; do
  [ -n "$s" ] || continue
  cronometrar "dotnet test $(basename "$s" .csproj)" dotnet test "$s"
done

echo
printf 'total do portao completo: %ss (teto %ss)\n' "$total" "$teto"
if [ "$total" -gt "$((teto * 70 / 100))" ]; then
  echo "medir: o portao completo passa de 70% do teto — decida qual suite roda por turno e"
  echo "medir: qual roda por fase, com este numero na mao."
  exit 1
fi
echo "medir: o teto cobre a pior combinacao com folga."
exit 0
