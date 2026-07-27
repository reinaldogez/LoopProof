#!/usr/bin/env bash
# Stop — dirty-turn build + test gate.
#
# At the end of the agent's turn, in order:
#   * stop_hook_active (reentry)    → warn, remove markers, exit 0 (anti-loop).
#   * no marker at all              → exit 0 silently (turn touched neither code nor queue).
#   * marker but no solution in repo→ remove markers, exit 0 (harness precedes scaffold).
#   * marker + solution present     → resolve affected projects, then:
#       3a. dotnet build (whole solution) — unchanged.
#       3b. only if build is green: dotnet format style --verify-no-changes on the same
#           target, because a style deviation is as blocking as a compile error.
#       3c. only if style is green: dotnet test the *.Tests / *.UnitTests suites of
#           the affected projects (or the whole solution when scope is unknown).
#       3d. all green → drop markers, exit 0.
#
# Two distinct markers gate the turn. .build-pending lists the code paths edited during
# the turn and drives test selection. .turn-task holds the id of the task in progress and
# drives closure and commit. A turn can carry one without the other: a task producing only
# declared infrastructure leaves no code path but still has to be closed and committed.
#
# Failure classification (build, style AND test): an infrastructure failure (NuGet restore,
# DNS, Docker daemon, container timeout) is NOT the agent's fault — it exits 1 with a
# clear message and DROPS the flag. A compile or test-assertion failure exits 2 and
# KEEPS the flag (agent fixes, next Stop rebuilds). A real code error must never be
# masked as infra, so `error CS` / assertion markers force the "code" verdict.
#
# Resulting semantics: broken intermediate states during the turn are allowed; the
# agent just cannot end a turn that touched code with a red build or red tests. Turns
# that only touch docs/terraform/config pay nothing.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
flag="$here/.build-pending"
turn_task_file="$here/.turn-task"

# Se o harness matar este processo no meio (por exemplo o timeout do hook Stop
# estourando durante build, teste ou revisao), os dois marcadores ficariam presos
# indicando um turno que nunca terminou de verdade. Um exit normal do script (os
# varios `exit` explicitos abaixo) preserva os marcadores de proposito quando ha
# trabalho pendente a retomar; so a morte por sinal externo justifica apaga-los.
trap 'rm -f "$flag" "$turn_task_file"' TERM INT HUP

# shellcheck source=lib-tasks.sh
. "$here/lib-tasks.sh"
# shellcheck source=lib-review.sh
. "$here/lib-review.sh"

input="$(cat)"
stop_hook_active="$(printf '%s' "$input" | jq -r '.stop_hook_active // false')"

# ---- Guards (order matters), before any resolution -------------------------------

# Reentrancia entre processos. A etapa de revisao invoca outro `claude` no mesmo diretorio
# de projeto, que carrega este mesmo hook de Stop e reentraria aqui ao terminar: cada nivel
# refaz build+style+test e chama a revisao de novo, sem fundo. stop_hook_active e por sessao
# e vale false na invocacao aninhada, entao nao serve de guarda — a marca vem por ambiente.
# Sai sem tocar nos marcadores: quem os consome e o gate de fora, ainda em execucao.
if [ "${RALPH_IN_REVIEW:-}" = "1" ]; then
  echo "build-gate: invocacao aninhada pela revisao — liberando sem reexecutar o portao." >&2
  exit 0
fi

# Anti-loop: we already blocked this turn once. Do not block again.
if [ "$stop_hook_active" = "true" ]; then
  echo "build-gate: stop_hook_active — releasing without a second build to avoid a loop." >&2
  rm -f "$flag" "$turn_task_file"
  exit 0
fi

# Neither marker → this turn touched neither code nor the queue. Cost zero. The task
# record alone is enough to keep going: a turn that only wrote declared infrastructure
# still has a task to close and commit.
if [ ! -f "$flag" ] && [ ! -f "$turn_task_file" ]; then
  exit 0
fi

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || printf '%s' "$here")"

# Discover the solution/project to build. Tracked files first, then a filesystem scan
# in case the scaffold isn't committed yet. Both passes look for a solution before any
# single project: find returns a subfolder .csproj ahead of the root solution, and
# building that one project instead of the solution would leave the rest unverified.
find_target() {
  local pattern="$1"
  git -C "$repo_root" ls-files 2>/dev/null | grep -E "$pattern" | head -n1
}
solution="$(find_target '\.(slnx|sln)$' || true)"
[ -n "$solution" ] || solution="$(find_target '\.csproj$' || true)"
if [ -z "$solution" ]; then
  solution="$(find "$repo_root" -type f \( -name '*.slnx' -o -name '*.sln' \) \
    -not -path '*/.claude/*' 2>/dev/null | head -n1 || true)"
fi
if [ -z "$solution" ]; then
  solution="$(find "$repo_root" -type f -name '*.csproj' \
    -not -path '*/.claude/*' 2>/dev/null | head -n1 || true)"
fi
# Flag present but no solution yet → the harness lives before the scaffold.
if [ -z "$solution" ]; then
  rm -f "$flag"
  exit 0
fi

# ---- Camada de fila (degrada com graca quando a fila nao existe) ------------------
# Quando a fila esta presente, o gate passa a contar tentativas, exigir fechamento de
# tarefa e commitar por tarefa. Sem fila, tudo abaixo fica inerte e o gate age como antes.

queue=""
queue="$(tasks_file 2>/dev/null || true)"

# Dois papeis distintos:
#  active_task — em-andamento agora; alvo da contagem de tentativas quando build/test falham.
#  turn_task   — em-andamento durante o turno, gravado em .turn-task pelo marcador que roda
#                a cada edicao; alvo do fechamento e do commit, porque quando o agente
#                conclui a tarefa ela deixa de estar em-andamento e so o registro sabe
#                qual era. O gate apenas le esse registro; quem grava e o marcador.
active_task=""
turn_task=""
if [ -n "$queue" ]; then
  active_task="$(in_progress_task "$queue")" || {
    echo "build-gate: fila com mais de uma tarefa em-andamento — corrija antes de encerrar." >&2
    exit 2
  }
  [ -f "$turn_task_file" ] && turn_task="$(cat "$turn_task_file")"
fi

# A camada de fila so age sobre tarefa de laco. Tarefa manual ou ausencia de tarefa deixam
# o gate inerte: sem tentativa, sem fechamento, sem commit — como se nao houvesse fila.
# active_loop governa a contagem de tentativas; turn_loop governa fechamento e commit.
active_loop=0
[ -n "$active_task" ] && [ "$(task_queue "$queue" "$active_task")" = "loop" ] && active_loop=1
turn_loop=0
[ -n "$turn_task" ] && [ "$(task_queue "$queue" "$turn_task")" = "loop" ] && turn_loop=1

# ---- Helpers ---------------------------------------------------------------------

# classify_failure <output> → prints "infra" or "code".
# A real code error (compile CS#### or a test assertion) always wins, so a network
# hiccup printed alongside a genuine compile error is still treated as "code".
# Precedencia: erro de compilacao e assercao real vencem infra. `Failed!  -` e `[FAIL]`
# ficam DE FORA do teste de codigo de proposito — sao banners que qualquer teste vermelho
# imprime, qualquer que seja a causa, entao inclui-los tornava o ramo de infra inalcancavel
# para falha de teste e classificava banco local ausente como culpa do agente. O que
# distingue assercao real e o marcador do framework, nao o banner.
classify_failure() {
  local out="$1"
  if printf '%s' "$out" | grep -qE 'error CS[0-9]'; then echo code; return; fi
  if printf '%s' "$out" | grep -qE 'Assert\.|Xunit\.Sdk'; then echo code; return; fi
  # Os padroes de contentor cobrem as duas frases: a do cliente de linha de comando em
  # sistema Unix e a da biblioteca de contentores sobre canal nomeado no Windows.
  if printf '%s' "$out" | grep -qiE \
      'NU1301|NU1101|No such host is known|Temporary failure in name resolution|Name or service not known|Cannot connect to the Docker daemon|Is the docker daemon running|error during connect|Timed out waiting for container|container .* (timed out|timeout)|DockerUnavailableException|Docker is either not running|Failed to connect to Docker endpoint|docker_engine'; then
    echo infra; return
  fi
  echo code
}

# report_failure <stage> <output> — emit stderr, drop/keep flag, exit with 1 (infra)
# or 2 (code).
report_failure() {
  local stage="$1" out="$2" verdict
  verdict="$(classify_failure "$out")"
  if [ "$verdict" = "infra" ]; then
    echo "build-gate: ${stage} FAILED — INFRAESTRUTURA (não é código): restore/DNS/Docker/timeout." >&2
    echo "build-gate: releasing the turn (exit 1) and dropping the flag; not the agent's fault." >&2
    printf '%s\n' "$out" >&2
    rm -f "$flag"
    exit 1
  fi
  echo "build-gate: ${stage} FAILED — turn withheld until it is green." >&2
  printf '%s\n' "$out" >&2
  # Contagem de tentativas: so o veredito de codigo conta, e so quando ha tarefa de laco
  # em-andamento. Infra ja saiu acima sem contar. Ao atingir tres, bloqueia a tarefa e
  # libera o turno em vez de prender o agente.
  if [ "$active_loop" -eq 1 ]; then
    local attempts next
    attempts="$(task_field "$queue" "$active_task" Tentativas)"
    [ -n "$attempts" ] || attempts=0
    next=$((attempts + 1))
    if [ "$next" -ge 3 ]; then
      set_field "$queue" "$active_task" Estado "bloqueada"
      set_field "$queue" "$active_task" Tentativas "$next"
      local resumo
      resumo="$(printf '%s' "$out" | grep -E 'error CS[0-9]|Assert\.|Failed!  -|\[FAIL\]' | head -n1)"
      [ -n "$resumo" ] || resumo="$stage falhou repetidamente"
      append_line_to_block "$queue" "$active_task" "Bloqueio: $resumo"
      echo "build-gate: ${active_task} atingiu tres tentativas — marcada como bloqueada; liberando o turno." >&2
      rm -f "$flag" "$turn_task_file"
      exit 0
    fi
    set_field "$queue" "$active_task" Tentativas "$next"
    echo "build-gate: ${active_task} tentativa ${next}/3." >&2
  fi
  # Keep the flag so the next Stop retries after the agent's fix.
  exit 2
}

# ---- Resolve affected projects (for test selection only) -------------------------
# For each recorded path, walk up to the repo root and take the nearest directory
# level that holds any .csproj. A path that resolves to none marks the scope unknown,
# which makes the test step fall back to the whole solution. Scope comes from the
# recorded paths alone: with no path log at all the scope is simply unknown, and reading
# a file that does not exist is never attempted.

affected=()          # dedup list of affected .csproj (absolute paths)
scope_unknown=0

add_unique() {
  local item="$1" e
  for e in "${affected[@]:-}"; do [ "$e" = "$item" ] && return; done
  affected+=("$item")
}

if [ ! -f "$flag" ]; then
  scope_unknown=1
fi

while IFS= read -r raw; do
  [ -n "$raw" ] || continue
  # Normalise Windows-style separators coming from tool_input.file_path.
  p="${raw//\\//}"
  dir="$(dirname "$p")"
  found=""
  while :; do
    # Collect any .csproj at this directory level.
    for cs in "$dir"/*.csproj; do
      [ -e "$cs" ] || continue
      found=1
      add_unique "$cs"
    done
    [ -n "$found" ] && break
    # Stop once we've inspected the repo root.
    case "$dir" in
      "$repo_root"|"/"|".") break ;;
    esac
    parent="$(dirname "$dir")"
    [ "$parent" = "$dir" ] && break
    dir="$parent"
  done
  [ -z "$found" ] && scope_unknown=1
done < <(cat "$flag" 2>/dev/null || true)

if [ "$scope_unknown" -eq 1 ] || [ "${#affected[@]}" -eq 0 ]; then
  echo "build-gate: affected scope UNKNOWN — tests will target the whole solution." >&2
else
  echo "build-gate: affected projects:" >&2
  printf '  %s\n' "${affected[@]}" >&2
fi

# ---- 3a. Build (whole solution, unchanged) ---------------------------------------
# Build the discovered solution/project file explicitly: `dotnet build <dir>` fails
# (MSB1003) when the dir holds projects only in subfolders, so we target the file.
build_output="$(dotnet build "$solution" 2>&1)"
build_status=$?
if [ "$build_status" -ne 0 ]; then
  report_failure "dotnet build" "$build_output"
fi

# ---- 3b. Style (only reached when the build is green) ----------------------------
# Same target as the build. A style deviation withholds the turn exactly like a compile
# error: it goes through report_failure so the infra-versus-code verdict and the attempt
# count keep applying, and a restore failure here is still not the agent's fault.
style_output="$(dotnet format style "$solution" --verify-no-changes 2>&1)"
style_status=$?
if [ "$style_status" -ne 0 ]; then
  report_failure "dotnet format style --verify-no-changes" "$style_output"
fi

# ---- 3c. Test (only reached when build and style are green) ----------------------
run_tests() {
  # Determine the test targets.
  local targets=() proj base d hit
  if [ "$scope_unknown" -eq 1 ] || [ "${#affected[@]}" -eq 0 ]; then
    targets+=("$solution")
  else
    for proj in "${affected[@]}"; do
      d="$(dirname "$proj")"
      base="$(basename "$proj" .csproj)"
      # Suffix convention: X.csproj → X.Tests.csproj / X.UnitTests.csproj, anywhere.
      for suffix in Tests UnitTests; do
        while IFS= read -r hit; do
          [ -n "$hit" ] && targets+=("$hit")
        done < <(find "$repo_root" -type f -name "${base}.${suffix}.csproj" -not -path '*/.claude/*' 2>/dev/null)
      done
    done
    # Dedup targets.
    if [ "${#targets[@]}" -gt 0 ]; then
      local uniq=() t e seen
      for t in "${targets[@]}"; do
        seen=""
        for e in "${uniq[@]:-}"; do [ "$e" = "$t" ] && seen=1 && break; done
        [ -z "$seen" ] && uniq+=("$t")
      done
      targets=("${uniq[@]}")
    fi
    if [ "${#targets[@]}" -eq 0 ]; then
      # Known scope but no matching suite → do not block on a missing suite.
      echo "build-gate: nenhum projeto de teste (*.Tests/*.UnitTests) para os afetados; seguindo." >&2
      return 0
    fi
  fi

  echo "build-gate: running tests on:" >&2
  printf '  %s\n' "${targets[@]}" >&2

  local t out st
  for t in "${targets[@]}"; do
    out="$(dotnet test "$t" 2>&1)"
    st=$?
    if [ "$st" -ne 0 ]; then
      report_failure "dotnet test ($t)" "$out"
    fi
  done

  # --- Future iteration: Testcontainers / integration suites would chain here,
  # --- same Stop gate (their infra failures already fall under classify_failure).
  return 0
}

run_tests

# ---- Fila: fechamento e commit por tarefa ----------------------------------------
# So entra aqui com tarefa de laco registrada no inicio do turno. Sem fila, ou tarefa
# manual, o gate cai direto no encerramento verde abaixo.
if [ "$turn_loop" -eq 1 ]; then
  # Verificacao de fechamento: build+test verdes mas a tarefa do turno segue em-andamento.
  # Nao conta tentativa; apenas instrui o agente a atualizar a fila.
  turn_state="$(task_field "$queue" "$turn_task" Estado)"
  if [ "$turn_state" = "em-andamento" ]; then
    echo "build-gate: ${turn_task} continua em-andamento com build e testes verdes." >&2
    echo "build-gate: atualize a fila — mova a tarefa para concluída antes de encerrar o turno." >&2
    exit 2
  fi

  # Commit por tarefa: a tarefa do turno acabou de ir para concluída.
  if [ "$turn_state" = "concluída" ]; then
    # Staging explicito: rastreados modificados/removidos, mais nao-rastreados que o git
    # nao ignora. Nunca 'git add -A'. Filtro extra contra artefatos de build.
    git -C "$repo_root" add -u 2>/dev/null || true
    while IFS= read -r u; do
      [ -n "$u" ] || continue
      case "$u" in
        */bin/*|*/obj/*|bin/*|obj/*|*/publish/*|publish/*|*.zip) continue ;;
        .specify/*|*/.specify/*|.claude/*|*/.claude/*) continue ;;
      esac
      git -C "$repo_root" add -- "$u" 2>/dev/null || true
    done < <(git -C "$repo_root" ls-files --others --exclude-standard)

    staged="$(git -C "$repo_root" diff --cached --name-only)"
    if [ -z "$staged" ]; then
      echo "build-gate: ${turn_task} concluída mas nada preparado para commit." >&2
      set_field "$queue" "$turn_task" Estado "em-andamento"
      exit 2
    fi
    echo "build-gate: preparado para commit de ${turn_task}:" >&2
    printf '  %s\n' $staged >&2

    # A cadeia de pre-commit nao dispara para comando de dentro deste gancho, entao a
    # verificacao de nao-vazamento roda aqui, com os mesmos padroes do gancho.
    if ! leak_scan_staged; then
      echo "build-gate: vazamento no indice — commit abortado, tarefa volta para em-andamento." >&2
      set_field "$queue" "$turn_task" Estado "em-andamento"
      attempts="$(task_field "$queue" "$turn_task" Tentativas)"; [ -n "$attempts" ] || attempts=0
      set_field "$queue" "$turn_task" Tentativas "$((attempts + 1))"
      exit 2
    fi

    # Segunda passada de revisao sobre o mesmo indice. Reprovacao segue a mecanica do
    # leak-scan: tarefa volta para em-andamento, conta tentativa, exit 2. Indisponibilidade
    # de infra do reviewer nao reprova (a funcao devolve 0 nesse caso).
    if ! review_gate "$repo_root" "$here"; then
      echo "build-gate: revisao reprovou — commit abortado, tarefa volta para em-andamento." >&2
      echo "build-gate: veja .review-pending para os findings." >&2
      set_field "$queue" "$turn_task" Estado "em-andamento"
      attempts="$(task_field "$queue" "$turn_task" Tentativas)"; [ -n "$attempts" ] || attempts=0
      set_field "$queue" "$turn_task" Tentativas "$((attempts + 1))"
      exit 2
    fi

    msg="$(task_title "$queue" "$turn_task")"
    if ! commit_err="$(git -C "$repo_root" commit -m "$msg" 2>&1)"; then
      echo "build-gate: commit de ${turn_task} falhou — tarefa volta para em-andamento." >&2
      printf '%s\n' "$commit_err" >&2
      set_field "$queue" "$turn_task" Estado "em-andamento"
      attempts="$(task_field "$queue" "$turn_task" Tentativas)"; [ -n "$attempts" ] || attempts=0
      set_field "$queue" "$turn_task" Tentativas "$((attempts + 1))"
      exit 2
    fi
    echo "build-gate: commit de ${turn_task} — \"$msg\"." >&2
  fi
fi

# ---- 3d. Build + style + test green → end the turn -------------------------------
rm -f "$flag" "$turn_task_file"
exit 0