#!/usr/bin/env bash
# Atravessa cada ramo de decisao do harness no repositorio de prova, sob um perfil Spec Kit.
#
# Uso: fixture/verificar.sh [perfil] [destino]
#      sem perfil, roda os dois — speckit e speckit-sem-testes — ao mesmo tempo, cada um no
#      proprio diretorio, e junta a saida e os totais no fim. VERIFICAR_SEQUENCIAL=1 roda um
#      depois do outro, numa saida so, como quando se depura um ramo.
#      o destino precisa estar no formato do Git Bash (/c/...) quando a maquina e Windows.
#
# O que este script prova e o que ele NAO prova.
#
# Ele dirige o portao e o laco diretamente, alimentando a entrada que o harness alimentaria, e
# verifica o codigo de saida, a mensagem, o `tasks.md` e o estado do laco depois de cada ramo.
# Isso cobre a decisao do harness: qual tarefa o laco escolhe, quando ele se recusa a comecar,
# o que o portao roda, o que reprova, como classifica a falha, quando conta tentativa, quando
# bloqueia, quando aceita o checkbox marcado e quando recusa o commit.
#
# Ele NAO cobre a reacao do agente. O agente faz parte do cenario: a maquina so se move
# quando ele responde ao vermelho. O ciclo completo exige uma rodada de verdade com o laco.
#
# A fila e a do Spec Kit, versionada no repositorio. O estado do laco — em andamento,
# tentativas, bloqueio — vive fora dela, num JSON por feature dentro da instalacao do harness;
# a fila so ganha o `[X]` que o proprio Spec Kit escreve, e o portao confere esse `[X]`.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

perfis=("${1:-}")
[ -z "${perfis[0]}" ] && perfis=(speckit speckit-sem-testes)
destino_base="${2:-${TMPDIR:-/tmp}/prova-verificacao}"

passou=0
falhou=0

# O estado do laco e JSON, e a travessia o le e o semeia por um auxiliar em Python chamado
# pelo `uv`. Sem ele a travessia nao tem como afirmar nada sobre tentativa ou bloqueio, e
# seguir faria cada uma dessas assercoes falhar por um motivo que nao e do harness.
if ! command -v uv >/dev/null 2>&1; then
  echo "verificar: uv nao esta no caminho de busca — o estado do laco e lido por ele." >&2
  echo "verificar: instale com 'winget install astral-sh.uv', 'brew install uv' ou o" >&2
  echo "verificar: instalador de https://docs.astral.sh/uv/ e rode de novo." >&2
  exit 1
fi

# Os perfis sao independentes: cada um materializa a propria copia, com a propria instalacao,
# os proprios dubles e o proprio estado. Rodar um depois do outro so soma o tempo do .NET, que e
# quase todo o custo da travessia. Em paralelo, cada perfil vira uma travessia propria, com a
# saida num arquivo; a saida dos dois e mostrada em ordem no fim, e o total e a soma.
#
# A saida fica guardada, e nao intercalada no terminal: duas travessias escrevendo juntas
# misturariam as linhas, e o que se le de uma travessia e a sequencia dos ramos.
if [ "${#perfis[@]}" -gt 1 ] && [ -z "${VERIFICAR_SEQUENCIAL:-}" ]; then
  pids=()
  for perfil in "${perfis[@]}"; do
    bash "${BASH_SOURCE[0]}" "$perfil" "$destino_base" > "$destino_base-$perfil.log" 2>&1 &
    pids+=("$!")
  done
  for pid in "${pids[@]}"; do wait "$pid"; done
  total_ok=0
  total_falha=0
  for perfil in "${perfis[@]}"; do
    cat "$destino_base-$perfil.log"
    resumo="$(grep -E '^verificar: [0-9]+ ok, [0-9]+ falha' "$destino_base-$perfil.log" | tail -n1)"
    if [ -z "$resumo" ]; then
      echo "verificar: a travessia do perfil $perfil nao terminou — veja $destino_base-$perfil.log" >&2
      total_falha=$((total_falha + 1))
      continue
    fi
    n_ok="${resumo#verificar: }"; n_ok="${n_ok%% ok*}"
    n_falha="${resumo#*ok, }"; n_falha="${n_falha%% falha*}"
    total_ok=$((total_ok + n_ok))
    total_falha=$((total_falha + n_falha))
  done
  echo
  echo "══════════════════════════════"
  printf 'verificar: %s ok, %s falha(s) — %s perfis em paralelo\n' \
    "$total_ok" "$total_falha" "${#perfis[@]}"
  [ "$total_falha" -eq 0 ] || exit 1
  exit 0
fi

# Os diretorios auxiliares levam os perfis desta travessia no nome: duas travessias em paralelo
# sobre o mesmo destino base apagariam uma os dubles da outra no meio da rodada.
chave_auxiliar="$(IFS=-; printf '%s' "${perfis[*]}")"

# O portao e dirigido com o binario do agente FORA do caminho de busca, de proposito.
#
# A segunda passada de revisao chama um modelo: custa dinheiro, leva minutos e devolve
# veredito que varia entre rodadas. Um script que atravessa os ramos de decisao do portao nao
# pode depender disso — o veredito da revisao tem prova propria em provar-revisor.sh. O portao
# nao commita sem o veredito de todos os revisores, entao os turnos que devem commitar rodam
# com o duble do agente respondendo como revisor limpo.
#
# O filtro e por PRESENCA do executavel em cada entrada do caminho de busca, e nao pelo
# diretorio que `command -v` devolve: a mesma maquina pode ter mais de uma instalacao, e
# remover so a primeira deixa a segunda respondendo.
#
# O mesmo vale para a varredura de segredo: ela e dependencia de ambiente, entao pode estar
# instalada aqui e ausente ali, e a travessia mudaria de resultado conforme a maquina. Os dois
# saem, e os dois voltam dublados so onde a assercao os quer.
sem_binarios() {
  local p partes=() nome sufixo achou resultado=""
  IFS=':' read -r -a partes <<< "$PATH"
  for p in "${partes[@]}"; do
    [ -n "$p" ] || continue
    achou=""
    for nome in claude gitleaks; do
      for sufixo in "" .exe .cmd .bat; do
        [ -e "$p/$nome$sufixo" ] && achou=1 && break 2
      done
    done
    [ -n "$achou" ] && continue
    resultado="${resultado:+$resultado:}$p"
  done
  printf '%s' "$resultado"
}
# O caminho absoluto da instalacao real, resolvido ANTES de o filtro tirar o binario do
# caminho de busca. Um unico ramo o usa, para exercitar a ferramenta de verdade.
GITLEAKS_REAL="$(command -v gitleaks 2>/dev/null || true)"

# O `uv` tem de continuar alcancavel em todo caminho de busca, inclusive no que simula a maquina
# sem agente: o estado do laco depende dele, e a ausencia do agente nao e a ausencia do `uv`.
# O instalador de um e o do outro costumam usar o mesmo diretorio, e o filtro por presenca
# levaria os dois juntos. Um lancador proprio, num diretorio so dele, separa os dois.
uv_dir="${destino_base}-${chave_auxiliar}-uv"
rm -rf "$uv_dir"
mkdir -p "$uv_dir"
printf '#!/usr/bin/env bash\nexec "%s" "$@"\n' "$(command -v uv)" > "$uv_dir/uv"
chmod +x "$uv_dir/uv"

PATH_SEM_AGENTE="$(sem_binarios):$uv_dir"
if PATH="$PATH_SEM_AGENTE" command -v claude >/dev/null 2>&1; then
  echo "verificar: o binario do agente continua alcancavel — a travessia chamaria o modelo." >&2
  exit 1
fi
if PATH="$PATH_SEM_AGENTE" command -v gitleaks >/dev/null 2>&1; then
  echo "verificar: o binario de varredura continua alcancavel — a travessia varreria de verdade." >&2
  exit 1
fi

# Os dois dubles vivem em diretorios irmaos do repositorio materializado, nunca dentro da
# instalacao: ali eles virariam achado da conferencia de integridade.
duble_dir="${destino_base}-${chave_auxiliar}-duble"
rm -rf "$duble_dir"
mkdir -p "$duble_dir"
cp "$here/duble-agente.sh" "$duble_dir/claude"
cp "$here/duble-gitleaks.sh" "$duble_dir/gitleaks"
cp "$here/duble-sleep.sh" "$duble_dir/sleep"
chmod +x "$duble_dir/claude" "$duble_dir/gitleaks" "$duble_dir/sleep"

gitleaks_dir="${destino_base}-${chave_auxiliar}-duble-gitleaks"
rm -rf "$gitleaks_dir"
mkdir -p "$gitleaks_dir"
cp "$here/duble-gitleaks.sh" "$gitleaks_dir/gitleaks"
chmod +x "$gitleaks_dir/gitleaks"

# O agente dublado sozinho, para o ramo que usa a varredura de verdade e ainda precisa do
# veredito dos revisores para commitar.
agente_dir="${destino_base}-${chave_auxiliar}-duble-agente"
rm -rf "$agente_dir"
mkdir -p "$agente_dir"
cp "$here/duble-agente.sh" "$agente_dir/claude"
chmod +x "$agente_dir/claude"

# O `dotnet` dublado, num diretorio so dele, que `roda` poe na frente de qualquer caminho de
# busca quando o ramo pede. Os outros caminhos de busca continuam com o `dotnet` de verdade.
dotnet_dir="${destino_base}-${chave_auxiliar}-duble-dotnet"
rm -rf "$dotnet_dir"
mkdir -p "$dotnet_dir"
cp "$here/duble-dotnet.sh" "$dotnet_dir/dotnet"
chmod +x "$dotnet_dir/dotnet"

# Tres caminhos de busca, e a diferenca entre eles e o que cada assercao quer medir:
#   PATH_SEM_AGENTE  — nenhum dos dois. So quem mede a AUSENCIA passa este.
#   PATH_SO_GITLEAKS — a varredura dublada, o agente fora: revisao sem veredito.
#   PATH_COM_DUBLE   — os dois dublados. O padrao de `roda`, com o revisor limpo.
PATH_SO_GITLEAKS="$gitleaks_dir:$PATH_SEM_AGENTE"
PATH_COM_DUBLE="$duble_dir:$PATH_SEM_AGENTE"

export PROVA_GITLEAKS_MODO=limpo

ok()  { printf '  \033[32mok\033[0m    %s\n' "$1"; passou=$((passou + 1)); }
nok() { printf '  \033[31mFALHA\033[0m %s\n' "$1"; printf '        %s\n' "$2"; falhou=$((falhou + 1)); }

espera_saida() { # <esperado> <obtido> <rotulo>
  if [ "$1" = "$2" ]; then ok "$3 (saida $2)"; else nok "$3" "esperava saida $1, veio $2"; fi
}
espera_texto() { # <arquivo> <padrao> <rotulo>
  if grep -qE "$2" "$1" 2>/dev/null; then ok "$3"; else nok "$3" "nao achei /$2/ em $(basename "$1")"; fi
}
nega_texto() { # <arquivo> <padrao> <rotulo>
  if grep -qE "$2" "$1" 2>/dev/null; then nok "$3" "achei /$2/ e nao devia"; else ok "$3"; fi
}
espera_arquivo() { # <arquivo> <rotulo>
  if [ -f "$1" ]; then ok "$2"; else nok "$2" "ausente: $1"; fi
}
nega_arquivo() { # <arquivo> <rotulo>
  if [ -e "$1" ]; then nok "$2" "presente: $1"; else ok "$2"; fi
}

# ---- Estado do laco -------------------------------------------------------------------
# O arquivo de estado e um JSON por feature. O `\r` sai porque o interpretador do Windows
# escreve fim de linha do Windows, e o valor lido e comparado byte a byte.
estado_cmd() { uv run --no-project --quiet "$here/estado.py" "$@" | tr -d '\r'; }
estado_le() { estado_cmd le "${3:-$estado_arq}" "$1" "$2"; }       # <id> <campo> [arquivo]
estado_grava() { local id="$1"; shift; estado_cmd grava "$estado_arq" "$id" "$@"; }
estado_inicia() { estado_cmd inicia "$estado_arq" "$1"; }
espera_estado() { # <id> <campo> <valor> <rotulo>
  local v; v="$(estado_le "$1" "$2")"
  if [ "$v" = "$3" ]; then ok "$4"; else nok "$4" "$2 de $1 = '$v', esperava '$3'"; fi
}

# ---- Fila do Spec Kit -----------------------------------------------------------------
marca() { # <id> — o [X] que o implement do Spec Kit escreve
  sed -i "s/^- \[ \] $1 /- [X] $1 /" "$fila"
}
espera_aberta() { # <id> <rotulo>
  if grep -qE "^- \[ \] $1 " "$fila"; then ok "$2"; else nok "$2" "a linha de $1 nao esta como '- [ ]'"; fi
}
fila_commita() { # <mensagem> — estado da fila que o ramo quer, como historico do time
  git -C "$destino" add -A
  git -C "$destino" commit -q -m "$1"
}
head_igual() { # <antes> <rotulo>
  if [ "$(git -C "$destino" rev-parse HEAD)" = "$1" ]; then ok "$2"; else nok "$2" "HEAD andou"; fi
}
head_andou() { # <antes> <rotulo>
  if [ "$(git -C "$destino" rev-parse HEAD)" != "$1" ]; then ok "$2"; else nok "$2" "HEAD nao andou"; fi
}
commit_contem() { # <antes> <caminho> <rotulo>
  # Contra o HEAD de antes do turno, e nao contra o commit corrente sozinho: sem commit novo o
  # HEAD e o commit inicial, que lista todo arquivo do repositorio, e a assercao passaria sem
  # o turno ter commitado nada.
  if [ "$(git -C "$destino" rev-parse HEAD)" = "$1" ]; then
    nok "$3" "nao houve commit novo"
  elif git -C "$destino" diff --name-only "$1" HEAD | grep -qxF "$2"; then
    ok "$3"
  else
    nok "$3" "o commit nao lista $2"
  fi
}

# ---- Tarefas de cada perfil -------------------------------------------------------------
# Os ids sao da fila de cada perfil, e a travessia precisa saber o papel de cada um: qual tem
# caminho, qual e de teste, qual e manual. E conhecimento do fixture, nao do harness.
papeis_do_perfil() {
  case "$1" in
    speckit)
      T_CODIGO=T002          # Foundational, cita src/Prova.Nucleo/Calculadora.cs
      T_OUTRA=T003           # aberta, outra tarefa qualquer
      T_SEM_CAMINHO=T001     # Setup, nenhum caminho na descricao
      T_PRIMEIRA=T001        # a primeira aberta da fila
      DESC_CODIGO='Calculadora.Metade'
      outra_feature="specs/002-relatorio"
      arquivo_clarificacao="spec.md"
      forma_implement='/speckit-implement'
      ;;
    speckit-sem-testes)
      T_CODIGO=T003          # US1, cita src/Prova.Nucleo/Calculadora.cs
      T_OUTRA=T005
      T_SEM_CAMINHO=T004     # US1, nenhum caminho na descricao
      T_PRIMEIRA=T003
      DESC_CODIGO='Calculadora.Quadruplicar'
      outra_feature="specs/002-arredondamento"
      arquivo_clarificacao="plan.md"
      forma_implement='/speckit\.implement'
      ;;
  esac
}

# Fila fora do template: o formato que um time reescreveu, com checkbox sem id. O harness nao
# adivinha o que e tarefa ali; recusa.
FILA_FORA_DO_TEMPLATE='# Plano de entrega

## Unit 1 / PR 1

- [x] **1. Failing tests.** Testes da soma.
- [ ] **2. Implementation.** Soma com escala.
'

for perfil in "${perfis[@]}"; do
  destino="$destino_base-$perfil"
  echo
  echo "══════ perfil $perfil ══════"
  papeis_do_perfil "$perfil"
  bash "$here/materializar.sh" "$perfil" "$destino" >/dev/null || {
    echo "verificar: materializacao falhou para $perfil" >&2; exit 1
  }
  cd "$destino" || exit 1
  base="$(git -C "$destino" rev-parse HEAD)"

  inst="$destino/.claude/harness"
  hooks="$inst/hooks"
  ralph="$inst/ralph.sh"
  perfil_inst="$inst/perfil.sh"
  saida="${destino%/}.saida"
  perfil_base="${destino%/}.perfil.base.sh"
  cp "$perfil_inst" "$perfil_base"

  feature="$(sed -n 's/.*"feature_directory" *: *"\([^"]*\)".*/\1/p' "$destino/.specify/feature.json")"
  feature_json="$(cat "$destino/.specify/feature.json")"
  fila="$destino/$feature/tasks.md"
  estado_dir="$destino/.claude/harness/estado"
  estado_arq="$estado_dir/$(basename "$feature").json"
  tmp_laco="${destino%/}.tmp-laco"
  registro_dir="${destino%/}.registro-laco"

  # rearma <modo> [linhas extras de perfil] — devolve o repositorio ao commit inicial e planta
  # o modo pedido. A plantacao vive no perfil, fora do escopo de toda tarefa.
  rearma() {
    local modo="$1"; shift
    git -C "$destino" reset -q --hard "$base"
    git -C "$destino" clean -fdq
    printf '%s\n' "$feature_json" > "$destino/.specify/feature.json"
    cp "$perfil_base" "$perfil_inst"
    if [ "$modo" != "nenhum" ]; then
      printf '\nPERFIL_ENV+=("PROVA_INJETAR=%s")\n' "$modo" >> "$perfil_inst"
    fi
    local extra
    for extra in "$@"; do printf '%s\n' "$extra" >> "$perfil_inst"; done
    rm -f "$estado_dir"/*.json
    rm -f "$hooks/.build-pending" "$hooks/.turn-task" "$hooks/.stop-reentradas" \
      "$hooks/.review-pending" "$hooks/.gitleaks-pending" "$hooks/.commit-do-portao" \
      "$hooks/.lembrete-do-x" "$hooks/.limite-de-uso"
  }

  sessao_propria="sessao-da-travessia"

  # usa_dotnet real|duble — de que `dotnet` sao as etapas do portao daqui em diante. Cada ramo
  # declara o seu: o real onde o assunto e o build, o estilo ou o teste, e um commit de ponta a
  # ponta; o dublado onde o build verde e so a premissa da decisao que o ramo mede.
  dotnet_da_travessia=real
  usa_dotnet() { dotnet_da_travessia="$1"; }

  # roda <tarefa> <arquivo tocado> [stop_hook_active] [caminho de busca] [sessao] — dirige um
  # turno do portao como o laco o deixaria: a tarefa em andamento no estado, o marcador de
  # turno com a sessao dona, o caminho editado no marcador de codigo.
  roda() {
    local tarefa="$1" tocado="$2" reentrada="${3:-false}" busca="${4:-$PATH_COM_DUBLE}"
    local sessao="${5:-$sessao_propria}"
    [ "$dotnet_da_travessia" = duble ] && busca="$dotnet_dir:$busca"
    estado_inicia "$tarefa"
    [ -n "$tocado" ] && printf '%s\n' "$destino/$tocado" > "$hooks/.build-pending"
    uv run --no-project --quiet "$hooks/turno.py" grava "$hooks/.turn-task" "$tarefa" "$sessao"
    printf '{"session_id":"%s","stop_hook_active":%s}' "$sessao_propria" "$reentrada" \
      | PROVA_DUBLE_MODO="${PROVA_DUBLE_MODO:-limpo}" PATH="$busca" \
        bash "$hooks/build-gate.sh" > "$saida" 2>&1
    echo $?
  }

  # acrescenta <classe> — codigo novo e honesto no arquivo que a tarefa de codigo cita.
  acrescenta() {
    printf '\npublic static class %s\n{\n    public static int Um() => 1;\n}\n' "$1" \
      >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  }

  # laco — uma iteracao do laco com o duble do agente registrando a chamada. O duble guarda os
  # argumentos e copia, no instante em que e chamado, o marcador de turno e os arquivos de
  # estado: e o que a sessao encontraria ao comecar. LACO_ITERACOES pede mais de uma iteracao,
  # PROVA_DUBLE_MODO com virgulas da um modo a cada sessao, na ordem, e LACO_OPCOES leva as
  # opcoes do laco, separadas por espaco. O `sleep` do caminho de busca e o duble: as esperas do
  # laco ficam registradas em vez de dormidas.
  # shellcheck disable=SC2086 # as opcoes do laco sao palavras separadas de proposito
  laco() {
    rm -rf "$registro_dir" "$tmp_laco"
    mkdir -p "$tmp_laco"
    PROVA_DUBLE_MODO="${PROVA_DUBLE_MODO:-laco-fim-limpo}" \
    PROVA_DUBLE_REGISTRO="$registro_dir" \
    PROVA_DUBLE_OBSERVAR="$hooks/.turn-task"$'\n'"$estado_arq"$'\n'"$estado_dir/$(basename "$outra_feature").json" \
    PROVA_DUBLE_TURNO="$hooks/.turn-task" PROVA_DUBLE_ESTADO="$estado_arq" \
    PROVA_DUBLE_ESTADO_PY="$here/estado.py" \
    PROVA_DUBLE_COMMIT_DO_PORTAO="$hooks/.commit-do-portao" \
    PROVA_DUBLE_FILA="$fila" \
    PROVA_DUBLE_LIMITE_DO_PORTAO="$hooks/.limite-de-uso" \
    TMPDIR="$tmp_laco" PATH="$PATH_COM_DUBLE" \
      bash "$ralph" ${LACO_OPCOES:-} "${LACO_ITERACOES:-1}" > "$saida" 2>&1
    echo $?
  }
  esperas() { tr -d '\r' < "$registro_dir/sleep" 2>/dev/null; }
  sessao_do_estado() { # <id> — o id da ultima sessao que o estado registra para a tarefa
    uv run --no-project --quiet python -c '
import json, sys
sessoes = json.load(open(sys.argv[1], encoding="utf-8"))["tarefas"][sys.argv[2]]["sessoes"]
print(len(sessoes), sessoes[-1]["sessao"], sessoes[-1].get("desfecho", "-"))
' "$estado_arq" "$1" 2>/dev/null | tr -d '\r'
  }
  argv_depois() { # <opcao> — o valor que a ultima sessao recebeu depois da opcao
    grep -A1 -x -- "$1" "$registro_dir/argv" 2>/dev/null | sed -n '2p' | tr -d '\r'
  }
  sessoes_abertas() { cat "$registro_dir/.chamadas" 2>/dev/null || echo 0; }
  sessao_chamada() { [ -f "$registro_dir/argv" ]; }
  espera_chamada() { # <rotulo>
    if sessao_chamada; then ok "$1"; else nok "$1" "o laco nao abriu sessao do agente"; fi
  }
  nega_chamada() { # <rotulo>
    if sessao_chamada; then nok "$1" "o laco abriu sessao do agente"; else ok "$1"; fi
  }
  escolhida() { sed -n '1p' "$registro_dir/.turn-task" 2>/dev/null | tr -d '\r'; }
  espera_escolhida() { # <id> <rotulo>
    local e; e="$(escolhida)"
    if [ "$e" = "$1" ]; then ok "$2"; else nok "$2" "o laco escolheu '${e:-<nenhuma>}', esperava $1"; fi
  }

  # ---- 0a. a instalacao nao toca em nada versionado ------------------------------------
  # O planejamento e versionado no consumidor Spec Kit, e o time trabalha nele sem saber que o
  # laco existe. Instalar o harness nao pode sujar a arvore, reescrever o contrato do time,
  # registrar o portao para a sessao interativa de ninguem, nem esconder do git o que o time
  # versiona.
  if [ -z "$(git -C "$destino" status --porcelain)" ]; then
    ok "a arvore continua limpa depois da instalacao"
  else
    nok "a arvore continua limpa depois da instalacao" \
      "$(git -C "$destino" status --porcelain | head -n3 | tr '\n' ' ')"
  fi
  if git -C "$destino" ls-files --error-unmatch CLAUDE.md >/dev/null 2>&1; then
    if git -C "$destino" diff --quiet HEAD -- CLAUDE.md; then
      ok "o contrato versionado do time nao e reescrito"
    else
      nok "o contrato versionado do time nao e reescrito" "CLAUDE.md difere do commit"
    fi
  else
    nega_arquivo "$destino/CLAUDE.md" "a instalacao nao cria contrato na raiz"
  fi
  if grep -qs 'build-gate' "$destino/.claude/settings.json" "$destino/.claude/settings.local.json"; then
    nok "nenhuma configuracao de sessao registra o portao" \
      "uma sessao interativa aberta no repositorio dispararia o portao no Stop"
  else
    ok "nenhuma configuracao de sessao registra o portao"
  fi
  for caminho in .specify/memory/novo.md CLAUDE.md specs/003-x/spec.md; do
    if git -C "$destino" check-ignore -q --no-index "$caminho"; then
      nok "a exclusao local nao esconde $caminho" "o git passaria a ignorar o que o time versiona"
    else
      ok "a exclusao local nao esconde $caminho"
    fi
  done
  if git -C "$destino" check-ignore -q --no-index .claude/harness/qualquer; then
    ok "a instalacao do harness fica excluida do controle de versao"
  else
    nok "a instalacao do harness fica excluida do controle de versao" ".claude/harness/ nao e ignorado"
  fi
  espera_arquivo "$destino/.claude/harness/hooks/build-gate.sh" \
    "os ganchos ficam dentro de .claude/harness/"

  # ---- 0b. o gancho de pre-commit so entra com a regra ligada, e nunca por cima ---------
  # Sem a regra nao ha o que ele verificar, e instala-lo tomaria o lugar do gancho que a
  # pessoa talvez ja tenha. Com ela, ele entra — mas nao sobrescreve gancho alheio. A prova
  # usa um repositorio vazio a parte, com um perfil que liga a regra.
  nega_arquivo "$(git -C "$destino" rev-parse --absolute-git-dir)/hooks/pre-commit" \
    "sem a regra de nao-vazamento a instalacao nao poe gancho de pre-commit"
  avulso="${destino%/}.instalacao-avulsa"
  rm -rf "$avulso"
  mkdir -p "$avulso/perfis" "$avulso/contratos" "$avulso/repo"
  printf 'PERFIL_NOME="avulso"\nPERFIL_NAO_VAZAMENTO=1\n' > "$avulso/perfis/avulso.perfil.sh"
  printf '# contrato avulso\n' > "$avulso/contratos/contrato-avulso.md"
  git -C "$avulso/repo" init -q
  instala_avulso() {
    HARNESS_PERFIS_DIR="$avulso/perfis" HARNESS_CONTRATOS_DIR="$avulso/contratos" \
      bash "$here/../harness/instalar.sh" avulso "$avulso/repo" > "$saida" 2>&1
  }
  instala_avulso
  if grep -qs 'guarda de nao-vazamento' "$avulso/repo/.git/hooks/pre-commit"; then
    ok "com a regra ligada a instalacao poe o gancho de pre-commit"
  else
    nok "com a regra ligada a instalacao poe o gancho de pre-commit" "$(tail -n1 "$saida")"
  fi
  printf '#!/bin/sh\necho gancho da pessoa\n' > "$avulso/repo/.git/hooks/pre-commit"
  instala_avulso
  espera_saida 1 "$?" "gancho de pre-commit alheio faz a instalacao parar"
  if grep -qs 'gancho da pessoa' "$avulso/repo/.git/hooks/pre-commit"; then
    ok "o gancho de pre-commit alheio nao e sobrescrito"
  else
    nok "o gancho de pre-commit alheio nao e sobrescrito" "o gancho foi trocado"
  fi

  # ---- 0. conferencia de integridade da instalacao --------------------------------------
  bash "$here/integridade.sh" conferir "$destino" > "$saida" 2>&1
  st=$?
  espera_saida 0 "$st" "a conferencia de integridade passa logo apos materializar"
  if [ -s "$saida" ]; then
    nok "a conferencia fica silenciosa quando nada mudou" "imprimiu: $(head -n1 "$saida")"
  else
    ok "a conferencia fica silenciosa quando nada mudou"
  fi
  printf '\n# edicao a mao, para provar que a conferencia acusa\n' >> "$perfil_inst"
  bash "$here/integridade.sh" conferir "$destino" > "$saida" 2>&1
  st=$?
  espera_saida 1 "$st" "a conferencia acusa edicao a mao no perfil"
  espera_texto "$saida" "ALTERADO .*perfil\.sh" "a conferencia nomeia o arquivo alterado"
  cp "$perfil_base" "$perfil_inst"

  # ---- 0b. o marcador de codigo le o caminho do objeto certo da carga --------------------
  # A carga traz `file_path` em mais de um objeto; o que vale e o da ferramenta.
  rm -f "$hooks/.build-pending"
  carga='{"outro":{"file_path":"/nao/e/esse.cs"},"tool_input":{"file_path":"/e/esse.cs"}}'
  printf '%s' "$carga" | bash "$hooks/mark-build-pending.sh"
  obtido="$(tr -d '\r' < "$hooks/.build-pending" 2>/dev/null)"
  if [ "$obtido" = "/e/esse.cs" ]; then
    ok "o marcador de codigo le o caminho do objeto da ferramenta"
  else
    nok "o marcador de codigo le o caminho do objeto da ferramenta" "veio '$obtido'"
  fi
  printf '%s' '{"tool_input":{"file_path":"/e/esse.md"}}' | bash "$hooks/mark-build-pending.sh"
  if [ "$(wc -l < "$hooks/.build-pending" | tr -d ' ')" = "1" ]; then
    ok "arquivo que nao e codigo nao entra no marcador"
  else
    nok "arquivo que nao e codigo nao entra no marcador" "$(tr '\n' ' ' < "$hooks/.build-pending")"
  fi
  rm -f "$hooks/.build-pending"

  # ---- 1. portao verde, tarefa sem o [X] → o portao cobra o checkbox --------------------
  # O implement do Spec Kit marca o `[X]` da tarefa que concluiu. Portao verde com a linha da
  # tarefa ainda aberta e turno que nao terminou: o portao retem e diz qual linha falta, sem
  # contar tentativa — nao houve reprovacao, houve trabalho por fechar.
  usa_dotnet duble
  rearma nenhum
  acrescenta Aberta
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "verde com a tarefa sem [X] retem o turno"
  espera_texto "$saida" "$T_CODIGO.*\[X\]|\[X\].*$T_CODIGO" "o portao cobra o [X] da tarefa do turno"
  espera_estado "$T_CODIGO" tentativas 0 "cobrar o [X] nao conta tentativa"

  # ---- 1b. parar de novo sem o [X] depois do lembrete conta tentativa -------------------
  # O lembrete vale uma vez por turno. O agente que ouviu e parou de novo sem o `[X]` decidiu
  # nao fechar a tarefa, e isso conta como reprovacao: sem a contagem, a recusa so terminava no
  # teto de reentradas, sem bloquear.
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs true)"
  espera_saida 2 "$st" "a segunda parada sem [X] continua retendo"
  espera_texto "$saida" "lembrado do \[X\]" "o portao diz que o lembrete ja foi dado"
  espera_estado "$T_CODIGO" tentativas 1 "parar de novo sem [X] conta tentativa"

  # ---- 2. build vermelho conta tentativa, e a contagem nao vai para a fila ---------------
  usa_dotnet real
  rearma build
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "build vermelho retem o turno"
  espera_texto "$saida" "error CS" "a saida traz o erro de compilacao"
  espera_estado "$T_CODIGO" tentativas 1 "build vermelho contou a primeira tentativa no estado"
  if git -C "$destino" diff --quiet -- "$feature/tasks.md"; then
    ok "a tentativa nao escreve nada no tasks.md"
  else
    nok "a tentativa nao escreve nada no tasks.md" "o tasks.md mudou"
  fi
  nega_texto "$fila" "^(Estado|Tentativas|Bloqueio):" "a fila nao ganha campo de estado"

  # ---- 3. estilo: o perfil decide se reprova no build ou na etapa de estilo -------------
  rearma estilo
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "violacao de estilo retem o turno"
  if [ "$perfil" = "speckit" ]; then
    espera_texto "$saida" "dotnet build .* FALHOU" "com aviso como erro, a violacao derruba o build"
  else
    espera_texto "$saida" "format style .* FALHOU" "sem aviso como erro, quem reprova e a etapa de estilo"
  fi

  # ---- 4. teste vermelho pre-existente ---------------------------------------------------
  rearma corrigivel
  acrescenta Corrigivel
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  if [ "$perfil" = "speckit" ]; then
    espera_saida 2 "$st" "teste vermelho retem o turno"
    espera_texto "$saida" "dotnet test" "a etapa de teste e nomeada na reprovacao"
  else
    # A suite unica deste perfil nao cobre o teste armado; o portao fica verde e a cobranca do
    # [X] aparece. Suite declarada e o que o portao roda, e o que ela nao cobre nao e verificado.
    espera_saida 2 "$st" "portao verde com a tarefa sem [X] retem o turno"
    espera_texto "$saida" "\[X\]" "e o que retem e a falta do [X], nao o teste"
  fi

  # ---- 4b. tarefa de teste: o vermelho dos testes que ela acrescentou e o esperado -------
  # O Spec Kit manda escrever os testes de uma historia primeiro e ve-los falhar antes da
  # implementacao. Na tarefa que fica sob `### Tests for User Story N`, o portao aceita o
  # vermelho dos testes que ela acrescentou, com o resto da suite verde. Na tarefa de
  # implementacao, esses mesmos testes tem de passar como qualquer outro.
  #
  # O teste escolhido compila contra o codigo que ja existe — `Triplicar` existe e multiplica
  # pelo fator errado —, entao o vermelho e de assercao e nao de compilacao.
  if [ "$perfil" = "speckit" ]; then
    teste_triplicar() {
      awk '
        { print }
        /public void DeveDobrar\(\)/ {
          print ""
          print "    [Fact]"
          print "    public void DeveTriplicar() => Assert.Equal(9, Calculadora.Triplicar(3));"
        }' "$destino/tests/Prova.Tests.Unit/CalculadoraTests.cs" > "$destino/tests/.calc.tmp" \
        && mv "$destino/tests/.calc.tmp" "$destino/tests/Prova.Tests.Unit/CalculadoraTests.cs"
    }

    rearma nenhum
    teste_triplicar
    marca T003
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(roda T003 tests/Prova.Tests.Unit/CalculadoraTests.cs)"
    espera_saida 0 "$st" "tarefa de teste com o teste novo vermelho fecha o turno"
    head_andou "$head_antes" "o teste vermelho de proposito vira commit"
    commit_contem "$head_antes" "tests/Prova.Tests.Unit/CalculadoraTests.cs" "o commit leva o teste novo"
    espera_estado T003 tentativas 0 "o vermelho esperado nao conta tentativa"

    # A implementacao vem depois do teste commitado. Sem a correcao, o mesmo teste continua
    # vermelho, e agora ele e vermelho de verdade.
    marca T004
    acrescenta SemCorrecao
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(roda T004 src/Prova.Nucleo/Calculadora.cs)"
    espera_saida 2 "$st" "na implementacao o teste da historia vermelho retem o turno"
    espera_estado T004 tentativas 1 "o vermelho na implementacao conta tentativa"
    head_igual "$head_antes" "implementacao com o teste vermelho nao vira commit"

    sed -i 's/public static int Triplicar(int valor) => valor \* 2;/public static int Triplicar(int valor) => valor * 3;/' \
      "$destino/src/Prova.Nucleo/Calculadora.cs"
    st="$(roda T004 src/Prova.Nucleo/Calculadora.cs)"
    espera_saida 0 "$st" "com a correcao o teste da historia passa e o turno fecha"
    head_andou "$head_antes" "a implementacao corrigida vira commit"

    # Vermelho que a tarefa de teste nao acrescentou continua sendo vermelho: um teste que ja
    # existia, armado pela injecao, falha pela mesma razao que o novo, e mesmo assim retem.
    rearma corrigivel
    teste_triplicar
    marca T003
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(roda T003 tests/Prova.Tests.Unit/CalculadoraTests.cs)"
    espera_saida 2 "$st" "tarefa de teste com um teste pre-existente vermelho retem o turno"
    espera_texto "$saida" "DeveTriplicarQuandoArmado" "a reprovacao nomeia o teste que nao era da tarefa"
    espera_estado T003 tentativas 1 "o vermelho alheio a tarefa de teste conta tentativa"
    head_igual "$head_antes" "o vermelho alheio impede o commit"
  fi

  # ---- 5. tres reprovacoes seguidas bloqueiam a tarefa ----------------------------------
  # O resumo do bloqueio e a linha de erro da compilacao, e no Windows ela traz caminho
  # absoluto com barra invertida, espaco e dois-pontos. O formato de linha antigo quebrava com
  # isso; o estado em JSON tem de devolver a linha exata.
  rearma build
  st1="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_estado "$T_CODIGO" tentativas 1 "primeira reprovacao contou tentativa"
  st2="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_estado "$T_CODIGO" tentativas 2 "segunda reprovacao contou tentativa"
  st3="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st3" "a terceira reprovacao libera o turno"
  espera_estado "$T_CODIGO" estado bloqueada "a terceira reprovacao bloqueia a tarefa no estado"
  resumo_esperado="$(grep -m1 -E 'error CS[0-9]' "$saida" | tr -d '\r')"
  resumo_gravado="$(estado_le "$T_CODIGO" bloqueio)"
  if [ -n "$resumo_esperado" ] && [ "$resumo_gravado" = "$resumo_esperado" ]; then
    ok "o bloqueio guarda a linha de erro exata, com as barras do caminho"
  else
    nok "o bloqueio guarda a linha de erro exata, com as barras do caminho" \
      "gravado '$resumo_gravado'"
  fi
  espera_aberta "$T_CODIGO" "a tarefa bloqueada continua aberta no tasks.md"

  # ---- 7. falha de infraestrutura nao e culpa do agente ---------------------------------
  if [ "$perfil" = "speckit" ]; then
    rearma infra
    acrescenta Infra
    st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
    espera_saida 1 "$st" "falha de ambiente libera o turno"
    espera_texto "$saida" "INFRAESTRUTURA" "a falha de ambiente e anunciada como tal"
    espera_estado "$T_CODIGO" tentativas 0 "falha de ambiente nao conta tentativa"
  fi

  # ---- 8. segunda parada do turno reverifica, nao libera --------------------------------
  rearma build
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs true)"
  espera_saida 2 "$st" "a segunda parada do turno reverifica o portao"
  espera_texto "$saida" "reverificando o portao" "a reverificacao e anunciada"
  espera_texto "$saida" "\.build-pending: presente, \.turn-task: presente" "os dois marcadores sobreviveram"
  espera_texto "$saida" "error CS" "a reverificacao roda o portao de verdade"

  # ---- 9. teto de reverificacoes dentro do turno ----------------------------------------
  printf '%s' "9" > "$hooks/.stop-reentradas"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs true)"
  espera_saida 0 "$st" "o teto de reverificacoes libera o turno"
  espera_texto "$saida" "teto atingido" "o teto de reverificacoes e anunciado"

  # ---- 9b. o marcador de turno e de uma sessao ------------------------------------------
  usa_dotnet duble
  rearma nenhum
  acrescenta Alheia
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_SO_GITLEAKS" "sessao-alheia")"
  espera_saida 0 "$st" "marcador de outra sessao LIBERA o turno, nao prende"
  espera_texto "$saida" "marcador de turno e da sessao sessao-alheia" \
    "o aviso nomeia a sessao de onde o marcador veio"
  nega_texto "$saida" "\[X\]" "nao cobra o [X] de tarefa que nao e deste turno"
  nega_texto "$saida" "build-gate: portao —" "nenhuma etapa do portao roda para marcador alheio"
  espera_estado "$T_CODIGO" tentativas 0 "marcador alheio nao conta tentativa"
  if [ -f "$hooks/.turn-task" ] && [ -f "$hooks/.build-pending" ]; then
    ok "liberar por marcador alheio nao apaga o marcador da outra sessao"
  else
    nok "liberar por marcador alheio nao apaga o marcador da outra sessao" \
      "o turno vivo de outra sessao foi destruido"
  fi

  rearma nenhum
  acrescenta Propria
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "marcador da propria sessao mantem o portao no comando"
  espera_texto "$saida" "\[X\]" "o turno proprio ainda cobra o [X] da tarefa"

  rearma nenhum
  printf '%s' "9" > "$hooks/.stop-reentradas"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs true "$PATH_SO_GITLEAKS" "sessao-alheia")"
  espera_saida 0 "$st" "reentrada com marcador alheio libera o turno"
  if [ -f "$hooks/.turn-task" ] && [ -f "$hooks/.build-pending" ]; then
    ok "o teto de reentradas nao destroi marcador de outra sessao"
  else
    nok "o teto de reentradas nao destroi marcador de outra sessao" \
      "a sessao presa se libertou destruindo o turno alheio"
  fi

  # O orcamento de reverificacao e do turno. Portao vermelho de proposito, para que a saida 2
  # venha da reprovacao e nao dependa de nenhuma outra regra.
  usa_dotnet real
  rearma build
  printf '%s' "9" > "$hooks/.stop-reentradas"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false)"
  espera_saida 2 "$st" "primeira parada do turno roda o portao mesmo com contador herdado"
  nega_texto "$saida" "teto atingido" "o contador herdado nao libera o turno novo"
  if [ -f "$hooks/.stop-reentradas" ]; then
    nok "a primeira parada do turno zera o contador de reverificacoes" \
      "o contador sobreviveu: $(cat "$hooks/.stop-reentradas")"
  else
    ok "a primeira parada do turno zera o contador de reverificacoes"
  fi

  rearma nenhum
  st="$(RALPH_SEM_PORTAO=1 roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "a valvula de escape libera o turno"
  espera_texto "$saida" "RALPH_SEM_PORTAO declarado" "a valvula de escape se anuncia"
  nega_texto "$saida" "build-gate: portao —" "nenhuma etapa roda com a valvula ligada"

  # ---- 10. perfil sem suite declarada falha, nao segue ----------------------------------
  rearma nenhum 'PERFIL_SUITES=()'
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 1 "$st" "perfil sem suite declarada faz o portao falhar"
  espera_texto "$saida" "nao declara nenhuma suite" "a ausencia de suite e anunciada"

  # ---- 11. selecao de suite pelo fecho de referencias -----------------------------------
  if [ "$perfil" = "speckit" ]; then
    rearma nenhum
    st="$(roda "$T_CODIGO" src/Prova.Api/Servico.cs)"
    espera_texto "$saida" "Prova.Tests.Api" "editar o projeto de entrada seleciona a suite dele"
    # As suites rodadas sao as linhas indentadas logo abaixo de "rodando testes em:"; o grep
    # le linha a linha, e um padrao que atravessasse a quebra nunca casaria.
    rodadas="$(awk '/rodando testes em:/ { lendo = 1; next } lendo && /^  / { print; next } { lendo = 0 }' "$saida")"
    case "$rodadas" in
      *Prova.Tests.Api*) ok "a suite do projeto de entrada esta entre as rodadas" ;;
      *) nok "a suite do projeto de entrada esta entre as rodadas" "rodadas: $rodadas" ;;
    esac
    case "$rodadas" in
      *Prova.Tests.Unit*) nok "e nao seleciona a suite que nao o alcanca" "rodadas: $rodadas" ;;
      *) ok "e nao seleciona a suite que nao o alcanca" ;;
    esac
    nega_texto "$saida" "nenhuma suite declarada alcanca" "o fecho casa o projeto editado com a suite"

    rearma nenhum
    st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
    espera_texto "$saida" "Prova.Tests.Unit" "editar o nucleo seleciona a suite direta"
    espera_texto "$saida" "Prova.Tests.Api" "e tambem a suite que so o alcanca por transitividade"
  fi

  # ---- 12. turno sem nada a preparar nao executa etapa nenhuma --------------------------
  rearma nenhum
  st="$(roda "$T_CODIGO" "")"
  espera_saida 2 "$st" "turno sem nada a preparar retem o turno"
  espera_texto "$saida" "sem marcador de codigo, sem alteracao preparavel" \
    "a mensagem nomeia os dois fatos que compoem a condicao"
  nega_texto "$saida" "build-gate: portao —" "nenhuma etapa do portao foi executada"
  espera_estado "$T_CODIGO" tentativas 1 "turno vazio conta tentativa"

  # ---- 13. comentario que cita procedencia do Spec Kit recusa o commit ------------------
  # O planejamento e versionado, entao nenhum arquivo de planejamento e vazamento. O que
  # continua proibido e o comentario de codigo que cita de onde a decisao veio — requisito,
  # criterio, tarefa, historia, documento — em vez da razao tecnica.
  usa_dotnet duble
  rearma nenhum
  printf '// per FR-003, a metade arredonda em direcao a zero\nnamespace Prova.Nucleo;\n\npublic static class Vaza\n{\n    public static int Um() => 1;\n}\n' \
    > "$destino/src/Prova.Nucleo/Vaza.cs"
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Vaza.cs)"
  espera_saida 2 "$st" "comentario citando requisito recusa o commit"
  espera_texto "$saida" "FR-003" "a recusa aponta a referencia encontrada"
  head_igual "$head_antes" "o comentario com procedencia impede o commit"
  espera_aberta "$T_CODIGO" "o commit recusado devolve a tarefa para [ ]"
  espera_estado "$T_CODIGO" tentativas 1 "a procedencia conta tentativa"

  # ---- 13b. o planejamento versionado entra no commit da tarefa -------------------------
  # E tambem a prova de que o diff do proprio tasks.md — cheio de ids de tarefa — nao dispara
  # a regra acima: ela olha comentario de codigo, nao a fila.
  rearma nenhum
  acrescenta Planejamento
  printf '\n- Acrescentado durante a tarefa: o arredondamento segue a divisao inteira.\n' \
    >> "$destino/$feature/spec.md"
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "tarefa com o spec.md alterado fecha o turno"
  head_andou "$head_antes" "a tarefa com o spec.md alterado produziu commit"
  commit_contem "$head_antes" "$feature/spec.md" "o spec.md alterado entra no commit"

  # ---- 13c. a regra de nao-vazamento responde ao perfil ---------------------------------
  # Desligada nos dois perfis, como em todo consumidor Spec Kit. Ligada, ela recusa o commit
  # pelo pre-commit, e o portao devolve a tarefa e conta a tentativa — o unico caminho em que
  # quem recusa e o gancho do git, e nao o proprio portao. Os nomes procurados vem do perfil.
  # O gancho entra como a instalacao o poe quando o perfil liga a regra (ramo 0b); sem ela,
  # a instalacao nao o instala.
  gancho_pre_commit="$(git -C "$destino" rev-parse --absolute-git-dir)/hooks/pre-commit"
  rearma nenhum 'PERFIL_NAO_VAZAMENTO=1'
  cp "$here/../harness/hooks/pre-commit-nao-vazamento.sh" "$gancho_pre_commit"
  acrescenta NaoVazamento
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "nao-vazamento ligado recusa o commit pelo pre-commit"
  espera_texto "$saida" "leak: nomes rastreados citam caminhos de planejamento" \
    "a recusa do pre-commit chega ao fluxo do portao"
  head_igual "$head_antes" "o pre-commit impede o commit"
  espera_aberta "$T_CODIGO" "o commit recusado pelo pre-commit devolve a tarefa para [ ]"
  espera_estado "$T_CODIGO" tentativas 1 "a recusa do pre-commit conta tentativa"

  rearma nenhum 'PERFIL_NAO_VAZAMENTO=1' 'PERFIL_NOMES_PLANEJAMENTO=("nome-que-nao-aparece")'
  printf '\n// prova\n' >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  git -C "$destino" add -A
  if (cd "$destino" && bash "$gancho_pre_commit") > "$saida" 2>&1; then
    ok "os nomes de planejamento vem do perfil"
  else
    nok "os nomes de planejamento vem do perfil" "$(head -n2 "$saida" | tr '\n' ' ')"
  fi
  rm -f "$gancho_pre_commit"

  # ---- 14. tarefa marcada e limpa vira commit, com o [X] dentro -------------------------
  # O commit de ponta a ponta: as etapas com o `dotnet` de verdade, sobre codigo honesto.
  usa_dotnet real
  rearma nenhum
  acrescenta Extra
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "tarefa marcada com portao verde encerra o turno"
  head_andou "$head_antes" "a tarefa marcada produziu commit"
  commit_contem "$head_antes" "$feature/tasks.md" "o [X] entra no mesmo commit do codigo"
  commit_contem "$head_antes" "src/Prova.Nucleo/Calculadora.cs" "o codigo da tarefa entra no commit"
  # Exatamente duas linhas de diff no tasks.md: a da tarefa saindo de `[ ]` e entrando `[X]`.
  # O filtro tira so os cabecalhos `---`/`+++` do diff: a linha removida da tarefa comeca com
  # `-- [ ]`, e um filtro por "segundo caractere nao e sinal" a descartaria junto.
  mudadas="$(git -C "$destino" show --format= HEAD -- "$feature/tasks.md" \
    | grep -E '^[-+]' | grep -vE '^(---|\+\+\+) ' | tr -d '\r')"
  if [ "$(printf '%s\n' "$mudadas" | grep -c .)" -eq 2 ] \
      && printf '%s\n' "$mudadas" | grep -qE "^-- \[ \] $T_CODIGO " \
      && printf '%s\n' "$mudadas" | grep -qE "^\+- \[X\] $T_CODIGO "; then
    ok "o commit muda so a linha da tarefa no tasks.md"
  else
    nok "o commit muda so a linha da tarefa no tasks.md" "$(printf '%s' "$mudadas" | tr '\n' '|')"
  fi
  if git -C "$destino" log -1 --pretty=%s | grep -qF "$DESC_CODIGO"; then
    ok "a mensagem do commit vem da descricao da tarefa"
  else
    nok "a mensagem do commit vem da descricao da tarefa" "veio '$(git -C "$destino" log -1 --pretty=%s)'"
  fi

  # ---- 14a. a mensagem do commit segue as regras do perfil -----------------------------
  # Um time com gancho `commit-msg` que exige um formato recusaria a descricao crua, e a
  # tarefa bloquearia sem defeito no codigo. O perfil escolhe o formato e os rodapes.
  usa_dotnet duble
  rearma nenhum 'PERFIL_COMMIT_FORMATO=conventional' 'PERFIL_COMMIT_ID=1' \
    'PERFIL_COMMIT_RODAPES=(tarefa sessao)' \
    'PERFIL_COMMIT_AUTOR_NOME="Laco da travessia"' 'PERFIL_COMMIT_AUTOR_EMAIL="laco@travessia"'
  acrescenta Regras
  marca "$T_CODIGO"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "com regras de mensagem, a tarefa marcada vira commit"
  assunto="$(git -C "$destino" log -1 --pretty=%s)"
  case "$assunto" in
    "feat: $T_CODIGO "*"$DESC_CODIGO"*) ok "o titulo segue o formato do perfil, com o id" ;;
    *) nok "o titulo segue o formato do perfil, com o id" "veio '$assunto'" ;;
  esac
  rodapes="$(git -C "$destino" log -1 --pretty=%b | tr -d '\r' | sed '/^$/d' | tr '\n' '|')"
  if [ "$rodapes" = "Tarefa: $T_CODIGO|Sessao: $sessao_propria|" ]; then
    ok "os rodapes pedidos entram no commit"
  else
    nok "os rodapes pedidos entram no commit" "veio '$rodapes'"
  fi
  autor="$(git -C "$destino" log -1 --pretty='%an <%ae>|%cn <%ce>')"
  if [ "$autor" = "Laco da travessia <laco@travessia>|Laco da travessia <laco@travessia>" ]; then
    ok "o commit sai com a identidade do laco declarada no perfil"
  else
    nok "o commit sai com a identidade do laco declarada no perfil" "veio '$autor'"
  fi

  # ---- 14e. commit acima do tamanho maximo do perfil retem e conta tentativa ------------
  # O codigo da tarefa e o [X] sao dois arquivos; com teto de um, o commit nao sai.
  rearma nenhum 'PERFIL_COMMIT_MAX_ARQUIVOS=1'
  acrescenta Grande
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "commit acima do tamanho maximo retem o turno"
  espera_texto "$saida" "passa do tamanho maximo do perfil" "o portao diz que o commit e grande demais"
  head_igual "$head_antes" "o commit grande demais nao sai"
  espera_estado "$T_CODIGO" tentativas 1 "o commit grande demais conta tentativa"

  # ---- 14b. [X] em outra tarefa recusa o turno -----------------------------------------
  # O implement foi restrito a uma tarefa. Se ele invadir a seguinte, o turno nao e o que o
  # laco pediu, e o commit levaria o checkbox de uma tarefa que ninguem conferiu.
  rearma nenhum
  acrescenta Invasao
  marca "$T_CODIGO"
  marca "$T_OUTRA"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "[X] em outra tarefa retem o turno"
  espera_texto "$saida" "$T_OUTRA" "a recusa nomeia a tarefa invadida"
  head_igual "$head_antes" "a invasao impede o commit"
  espera_estado "$T_CODIGO" tentativas 1 "a invasao conta tentativa"

  # ---- 14c. nota indentada sob a propria tarefa e permitida -----------------------------
  # O implement escreve notas sob a tarefa que concluiu; foi o que um tasks.md publico mostrou.
  rearma nenhum
  acrescenta Nota
  marca "$T_CODIGO"
  awk -v id="$T_CODIGO" '
    { print }
    $0 ~ "^- \\[X\\] " id " " { print "  - nota do agente: nenhum ajuste extra foi preciso." }
  ' "$fila" > "$fila.tmp" && mv "$fila.tmp" "$fila"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "nota indentada sob a propria tarefa nao retem o turno"
  head_andou "$head_antes" "a tarefa com nota produziu commit"

  # ---- 14d. tasks.md que o harness nao consegue ler retem ------------------------------
  # O laco commita sozinho; diante de uma fila fora do template ele nao adivinha qual linha e
  # a tarefa do turno.
  rearma nenhum
  acrescenta Ilegivel
  printf '%s' "$FILA_FORA_DO_TEMPLATE" > "$fila"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "tasks.md fora do template retem o turno"
  espera_texto "$saida" "tasks\.md" "a retencao nomeia o tasks.md"
  head_igual "$head_antes" "fila ilegivel impede o commit"

  # ---- 15. os tres desfechos da segunda passada de revisao ------------------------------
  rearma nenhum
  acrescenta RevisaoA
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=finding roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  espera_saida 2 "$st" "finding de revisao recusa o commit"
  espera_texto "$saida" "revisao reprovou" "a reprovacao da revisao e anunciada"
  espera_aberta "$T_CODIGO" "finding devolve a tarefa para [ ]"
  espera_estado "$T_CODIGO" tentativas 1 "finding conta tentativa"
  head_igual "$head_antes" "finding de revisao impede o commit"
  espera_texto "$hooks/.review-pending" "^# Finding [0-9]+:" "o finding fica legivel em .review-pending"

  # O revisor recebe a linha da tarefa e o escopo que ela declara: os caminhos citados na
  # descricao. E o que o eixo de escopo compara com o diff.
  rearma nenhum
  acrescenta RevisaoB
  marca "$T_CODIGO"
  prompt_revisao="${destino%/}.prompt-revisao"
  rm -f "$prompt_revisao"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=limpo PROVA_DUBLE_PROMPT="$prompt_revisao" \
    roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  espera_saida 0 "$st" "revisao sem finding libera o commit"
  espera_texto "$saida" "review: sem findings" "a ausencia de finding e anunciada"
  head_andou "$head_antes" "revisao sem finding produz commit"
  nega_arquivo "$hooks/.review-pending" "revisao limpa apaga o marcador de pendencia"
  espera_texto "$prompt_revisao" "$T_CODIGO .*$DESC_CODIGO" "o revisor recebe a linha da tarefa"
  espera_texto "$prompt_revisao" "src/Prova\.Nucleo/Calculadora\.cs" "o revisor recebe o caminho citado como escopo"

  # Tarefa que nao cita caminho nenhum: o revisor e avisado de que nao ha escopo declarado,
  # em vez de receber um escopo vazio que ele leria como "nada e permitido".
  rearma nenhum
  acrescenta RevisaoSemEscopo
  marca "$T_SEM_CAMINHO"
  rm -f "$prompt_revisao"
  st="$(PROVA_DUBLE_MODO=limpo PROVA_DUBLE_PROMPT="$prompt_revisao" \
    roda "$T_SEM_CAMINHO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  espera_texto "$prompt_revisao" "[Ss]em escopo declarado|[Nn]enhum escopo declarado|escopo n[aã]o declarado" \
    "tarefa sem caminho chega ao revisor como escopo nao declarado"

  # Indisponibilidade nao e veredito, e tambem nao e revisao: o commit espera o veredito de
  # todos os revisores, sem contar tentativa — rede fora ou limite de uso nao sao defeito da
  # tarefa, e um laco que commita sozinho nao commita sem revisao.
  rearma nenhum
  acrescenta RevisaoC
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=infra roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  espera_saida 1 "$st" "revisao indisponivel segura o commit como ambiente"
  espera_texto "$saida" "review: indisponivel para task-reviewer — o binario saiu" \
    "a falta e dita por revisor, com o motivo"
  espera_texto "$saida" "build-gate: revisao FALHOU — INFRAESTRUTURA" "o laco le a falta como ambiente"
  head_igual "$head_antes" "revisao indisponivel impede o commit"
  espera_estado "$T_CODIGO" tentativas 0 "revisao indisponivel nao conta tentativa"
  if grep -qE "^- \[X\] $T_CODIGO " "$fila"; then ok "o [X] fica para a proxima parada revisar"; else
    nok "o [X] fica para a proxima parada revisar" "a linha voltou para [ ]"; fi

  # Sem o binario do agente, o mesmo: nenhum commit sem revisao.
  rearma nenhum
  acrescenta RevisaoSemBinario
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_SO_GITLEAKS")"
  espera_saida 1 "$st" "sem o binario do agente o commit espera"
  espera_texto "$saida" "nao esta no caminho de busca" "a falta do binario e dita"
  head_igual "$head_antes" "sem o binario do agente nao ha commit"

  # Cobertura parcial: um revisor limpo e o outro fora nao commita. Os dois revisores sao
  # declarados aqui porque um dos perfis do fixture declara so o de tarefa.
  rearma nenhum 'PERFIL_REVISORES=(task-reviewer security-reviewer)'
  acrescenta RevisaoParcial
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  rm -rf "$registro_dir"
  st="$(PROVA_DUBLE_MODO=limpo,infra PROVA_DUBLE_REGISTRO="$registro_dir" \
    roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  espera_saida 1 "$st" "cobertura parcial segura o commit"
  espera_texto "$saida" "sem veredito de security-reviewer" "a cobertura parcial nomeia quem faltou"
  head_igual "$head_antes" "cobertura parcial impede o commit"

  # Revisor no limite de uso: o evento fica ao lado dos ganchos para o laco esperar a
  # reabertura, e a parada seguinte da mesma sessao revisa e commita.
  rearma nenhum
  acrescenta RevisaoLimite
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=limite roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  espera_saida 1 "$st" "revisor no limite de uso segura o commit"
  espera_texto "$saida" "limite de uso do plano \(five_hour\), que reabre às" "a reabertura e anunciada"
  espera_arquivo "$hooks/.limite-de-uso" "o evento de limite fica para o laco"
  head_igual "$head_antes" "revisor no limite impede o commit"
  espera_estado "$T_CODIGO" tentativas 0 "revisor no limite nao conta tentativa"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "reaberto o limite, a mesma tarefa revisa e commita"
  head_andou "$head_antes" "a revisao depois do limite produz o commit"
  nega_arquivo "$hooks/.limite-de-uso" "a revisao completa apaga o evento de limite"

  # Nome de revisor sem definicao instalada e erro de configuracao, dito pelo nome.
  rearma nenhum 'PERFIL_REVISORES=(task-reviewer revisor-que-nao-existe)'
  acrescenta RevisaoNome
  marca "$T_CODIGO"
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 1 "$st" "revisor sem definicao segura o commit"
  espera_texto "$saida" "nenhuma definicao instalada em \.claude/agents/revisor-que-nao-existe\.md" \
    "o revisor sem definicao e dito pelo nome"
  head_igual "$head_antes" "revisor sem definicao impede o commit"

  # ---- 15b. os desfechos da varredura deterministica de segredo -------------------------
  if [ "$perfil" = "speckit" ]; then
    rearma nenhum
    acrescenta SegredoA
    marca "$T_CODIGO"
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(PROVA_GITLEAKS_MODO=achou PROVA_DUBLE_MODO=limpo \
      roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    espera_saida 2 "$st" "segredo no indice recusa o commit"
    espera_texto "$saida" "gitleaks reprovou" "a reprovacao da varredura e anunciada"
    espera_aberta "$T_CODIGO" "segredo devolve a tarefa para [ ]"
    espera_estado "$T_CODIGO" tentativas 1 "segredo conta tentativa"
    head_igual "$head_antes" "segredo no indice impede o commit"
    espera_texto "$hooks/.gitleaks-pending" "aws-access-token" "o marcador nomeia a regra que casou"
    espera_texto "$hooks/.gitleaks-pending" "appsettings\.json" "o marcador nomeia o arquivo"
    espera_texto "$hooks/.gitleaks-pending" "Line: +12" "o marcador preserva a linha"
    nega_texto "$saida" "review: (sem findings|indisponivel)" "a varredura retem antes de a revisao ser chamada"

    # Ausencia do binario: fail-closed.
    rearma nenhum
    acrescenta SegredoB
    marca "$T_CODIGO"
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_SEM_AGENTE")"
    espera_saida 2 "$st" "binario ausente retem o turno (fail-closed)"
    espera_texto "$saida" "gitleaks: binario ausente" "a ausencia do binario e anunciada como tal"
    espera_texto "$saida" "winget install gitleaks|brew install gitleaks" "a mensagem ensina como instalar"
    head_igual "$head_antes" "binario ausente impede o commit"

    # Marcador de revisao velho nao sobrevive a uma retencao da varredura.
    rearma nenhum
    printf '# finding de um turno anterior\n' > "$hooks/.review-pending"
    acrescenta SegredoF
    marca "$T_CODIGO"
    st="$(PROVA_GITLEAKS_MODO=achou PROVA_DUBLE_MODO=limpo \
      roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    espera_saida 2 "$st" "segredo retem mesmo com marcador de revisao anterior no lugar"
    nega_arquivo "$hooks/.review-pending" "a retencao por segredo apaga o marcador de revisao velho"

    # Ferramenta que falha sem decidir nao e "limpo".
    rearma nenhum
    acrescenta SegredoC
    marca "$T_CODIGO"
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(PROVA_GITLEAKS_MODO=quebrou PROVA_DUBLE_MODO=limpo \
      roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    espera_saida 2 "$st" "ferramenta que falha sem decidir retem o turno"
    espera_texto "$saida" "a ferramenta falhou" "a falha da ferramenta e distinguida do achado"
    head_igual "$head_antes" "falha da ferramenta impede o commit"

    # Indice limpo: libera e apaga o marcador.
    rearma nenhum
    acrescenta SegredoD
    marca "$T_CODIGO"
    st="$(PROVA_DUBLE_MODO=limpo roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    espera_saida 0 "$st" "indice limpo na varredura libera o commit"
    espera_texto "$saida" "gitleaks: indice limpo" "a varredura limpa e anunciada"
    nega_arquivo "$hooks/.gitleaks-pending" "varredura limpa apaga o marcador"

    # ---- 15c. a ferramenta de verdade, num ramo so -------------------------------------
    if [ -z "$GITLEAKS_REAL" ]; then
      printf '  \033[33mpula\033[0m  a ferramenta real nao esta na maquina — ramo 15c ignorado\n'
    else
      rearma nenhum
      cat > "$destino/src/Prova.Api/credencial.txt" <<'EOF'
aws_access_key_id     = "AKIA2E0A8F3B244C9986"
aws_secret_access_key = "kZ8mN3pQr7TvWxYz1AbCdEfGhJkLmNpQrStUvWxY"
EOF
      marca "$T_CODIGO"
      head_antes="$(git -C "$destino" rev-parse HEAD)"
      st="$(roda "$T_CODIGO" src/Prova.Api/credencial.txt false \
        "$agente_dir:$(dirname "$GITLEAKS_REAL"):$PATH_SEM_AGENTE")"
      espera_saida 2 "$st" "a ferramenta real acha o segredo e retem o turno"
      head_igual "$head_antes" "a ferramenta real impede o commit"
      espera_texto "$hooks/.gitleaks-pending" "credencial\.txt" "o marcador da ferramenta real nomeia o arquivo"
      nega_texto "$hooks/.gitleaks-pending" "kZ8mN3pQr7TvWxYz1AbCdEfGhJkLmNpQrStUvWxY" \
        "o marcador nao carrega o valor do segredo em claro"

      rearma nenhum
      acrescenta SegredoReal
      marca "$T_CODIGO"
      head_antes="$(git -C "$destino" rev-parse HEAD)"
      st="$(roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false \
        "$agente_dir:$(dirname "$GITLEAKS_REAL"):$PATH_SEM_AGENTE")"
      espera_saida 0 "$st" "a ferramenta real libera o indice limpo"
      head_andou "$head_antes" "indice limpo pela ferramenta real produz commit"
    fi
  else
    # Perfil com a varredura desligada: o commit verde sem o binario na maquina e a prova de
    # que o interruptor responde.
    rearma nenhum
    acrescenta SegredoE
    marca "$T_CODIGO"
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(PROVA_DUBLE_MODO=limpo roda "$T_CODIGO" src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    espera_saida 0 "$st" "perfil que desliga a varredura fecha o turno sem ela"
    nega_texto "$saida" "gitleaks:" "o portao nao anuncia varredura que o perfil desligou"
    head_andou "$head_antes" "perfil que desliga a varredura produz commit sem o binario na maquina"
  fi

  # ---- 16. o laco recusa comecar com a arvore suja --------------------------------------
  usa_dotnet real
  # O planejamento e versionado: uma edicao pendente na memoria do projeto entraria no commit
  # da tarefa tanto quanto uma de codigo.
  rearma nenhum
  printf '\n// sujeira deliberada\n' >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  st="$(laco)"
  espera_saida 1 "$st" "o laco recusa comecar com codigo sujo"
  espera_texto "$saida" "árvore de trabalho suja" "a sujeira e nomeada"
  nega_chamada "a arvore suja nao abre sessao"

  rearma nenhum
  printf '\n- edicao pendente\n' >> "$destino/.specify/memory/constitution.md"
  st="$(laco)"
  espera_saida 1 "$st" "o laco recusa comecar com a memoria do projeto suja"
  espera_texto "$saida" "constitution\.md" "o arquivo de planejamento sujo e nomeado"

  # A saida que o perfil declara ignoravel nao suja a arvore para o laco.
  rearma nenhum 'PERFIL_IGNORAVEL+=("relatorios/*" "relatorios")'
  mkdir -p "$destino/relatorios"
  printf 'saida de ferramenta\n' > "$destino/relatorios/cobertura.txt"
  st="$(laco)"
  espera_chamada "o que o perfil declara ignoravel nao impede a rodada"

  # ---- 17. o laco escolhe a tarefa e abre a sessao com ela ------------------------------
  # A selecao e do laco, nao do agente: ele escolhe, grava em andamento no estado, gera o id
  # da sessao, grava o marcador de turno e chama o implement do Spec Kit com o id da tarefa,
  # na forma que o repositorio instalou.
  rearma nenhum 'PERFIL_MODELO_LACO="modelo-da-travessia"'
  st="$(laco)"
  espera_chamada "fila nova: o laco abre a sessao"
  espera_escolhida "$T_PRIMEIRA" "o laco escolhe a primeira tarefa aberta"
  sessao_turno="$(sed -n '2p' "$registro_dir/.turn-task" 2>/dev/null | tr -d '\r')"
  sessao_argv="$(grep -A1 -x -- '--session-id' "$registro_dir/argv" 2>/dev/null | sed -n '2p' | tr -d '\r')"
  if printf '%s' "$sessao_argv" | grep -qiE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'; then
    ok "o laco gera o id da sessao"
  else
    nok "o laco gera o id da sessao" "--session-id veio '${sessao_argv:-<ausente>}'"
  fi
  if [ -n "$sessao_argv" ] && [ "$sessao_turno" = "$sessao_argv" ]; then
    ok "o marcador de turno nasce com a sessao que o laco abriu"
  else
    nok "o marcador de turno nasce com a sessao que o laco abriu" \
      "marcador '$sessao_turno', sessao '$sessao_argv'"
  fi
  espera_texto "$registro_dir/argv" "$forma_implement.*$T_PRIMEIRA" \
    "o prompt chama o implement na forma instalada, com o id da tarefa"
  espera_texto "$registro_dir/argv" "^--settings$" "os ganchos chegam a sessao por --settings"
  espera_texto "$registro_dir/argv" "^--append-system-prompt-file$" "o contrato chega a sessao injetado"
  modelo_argv="$(grep -A1 -x -- '--model' "$registro_dir/argv" 2>/dev/null | sed -n '2p' | tr -d '\r')"
  if [ "$modelo_argv" = "modelo-da-travessia" ]; then
    ok "o modelo do laco vem do perfil"
  else
    nok "o modelo do laco vem do perfil" "--model veio '${modelo_argv:-<ausente>}'"
  fi
  v="$(estado_le "$T_PRIMEIRA" estado "$registro_dir/$(basename "$estado_arq")")"
  if [ "$v" = "em-andamento" ]; then
    ok "a sessao comeca com a tarefa em andamento no estado"
  else
    nok "a sessao comeca com a tarefa em andamento no estado" "estado '$v'"
  fi
  nega_texto "$saida" "testad" "versao conhecida do Spec Kit nao gera aviso"

  # ---- 17a. cada sessao fica registrada na tarefa, com o log num lugar que dura ----------
  # Duas rodadas sobre a mesma tarefa: a primeira termina sem commit, a segunda com. O estado
  # da tarefa lista as duas, com o desfecho de cada uma e o caminho dos dois logs, dentro do
  # diretorio do harness e por feature e tarefa — e nao numa pasta temporaria por iteracao.
  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-fim-limpo laco)"
  espera_saida 1 "$st" "a primeira sessao termina sem commit"
  st="$(PROVA_DUBLE_MODO=laco-commita laco)"
  espera_saida 0 "$st" "a segunda sessao da mesma tarefa termina com commit"
  sessoes="$(estado_cmd sessoes "$estado_arq" "$T_PRIMEIRA")"
  desfechos="$(printf '%s\n' "$sessoes" | cut -f1 | tr '\n' ' ')"
  if [ "$desfechos" = "sem-commit commit " ]; then
    ok "o estado lista as duas sessoes da tarefa, com o desfecho de cada uma"
  else
    nok "o estado lista as duas sessoes da tarefa, com o desfecho de cada uma" "veio '$desfechos'"
  fi
  commit_registrado="$(printf '%s\n' "$sessoes" | sed -n '2p' | cut -f2)"
  if [ -n "$commit_registrado" ] && [ "$commit_registrado" = "$(git -C "$destino" log -1 --pretty=%h)" ]; then
    ok "a sessao com commit guarda o hash dele"
  else
    nok "a sessao com commit guarda o hash dele" "veio '$commit_registrado'"
  fi
  logs_ok=0
  logs_fora=""
  while IFS=$'\t' read -r _ _ fluxo ganchos _; do
    for registrado in "$fluxo" "$ganchos"; do
      case "$registrado" in
        ".claude/harness/logs/$(basename "$feature")/$T_PRIMEIRA/"*) ;;
        *) logs_fora="$logs_fora $registrado" ;;
      esac
      [ -f "$destino/$registrado" ] && logs_ok=$((logs_ok + 1))
    done
  done <<< "$sessoes"
  if [ "$logs_ok" -eq 4 ]; then
    ok "os quatro arquivos de log existem onde o estado aponta"
  else
    nok "os quatro arquivos de log existem onde o estado aponta" "achei $logs_ok de 4"
  fi
  if [ -z "$logs_fora" ]; then
    ok "os logs ficam por feature e por tarefa no diretorio do harness"
  else
    nok "os logs ficam por feature e por tarefa no diretorio do harness" "fora:$logs_fora"
  fi

  # ---- 17b. elegibilidade pela ordem do arquivo e pelas regras do Spec Kit --------------
  # Bloqueada ou manual, a primeira tarefa aberta so deixa o laco seguir para a proxima quando
  # a proxima e paralela, de outra historia, e nao depende dela. Fase fundamental bloqueia
  # todas as historias; a mesma historia segue a ordem dos testes para a implementacao.
  if [ "$perfil" = "speckit" ]; then
    rearma nenhum
    marca T001; fila_commita "T001 feita"
    estado_grava T002 estado=bloqueada tentativas=3 "bloqueio=resumo de prova da T002"
    st="$(laco)"
    espera_saida 1 "$st" "bloqueada na fase fundamental para o laco"
    espera_texto "$saida" "T002" "o laco nomeia a tarefa bloqueada"
    espera_texto "$saida" "resumo de prova da T002" "o laco mostra o motivo do bloqueio"
    nega_chamada "a fase fundamental bloqueada nao deixa nenhuma historia andar"

    rearma nenhum
    marca T001; marca T002; fila_commita "fundacao feita"
    estado_grava T003 estado=bloqueada tentativas=3 "bloqueio=teste nao compila"
    st="$(laco)"
    espera_saida 1 "$st" "bloqueada com a proxima da mesma historia para o laco"
    nega_chamada "a mesma historia nao passa a frente do teste bloqueado"

    rearma nenhum
    marca T001; marca T002; marca T003; fila_commita "testes da US1 feitos"
    estado_grava T004 estado=bloqueada tentativas=3 "bloqueio=implementacao bloqueada"
    st="$(laco)"
    espera_chamada "bloqueada no fim da historia deixa a seguinte paralela andar"
    espera_escolhida T005 "o laco pula para a tarefa paralela de outra historia"

    rearma nenhum
    marca T001; marca T002; marca T003
    sed -i 's/^\(- \[ \] T005 .*\)$/\1 (depends on T004)/' "$fila"
    fila_commita "T005 passa a depender de T004"
    estado_grava T004 estado=bloqueada tentativas=3 "bloqueio=implementacao bloqueada"
    st="$(laco)"
    espera_saida 1 "$st" "a proxima que cita a bloqueada em depends on para o laco"
    nega_chamada "dependencia declarada no texto segura a tarefa"

    rearma nenhum
    for t in T001 T002 T003 T004 T005 T006; do marca "$t"; done
    fila_commita "historias do laco feitas"
    st="$(laco)"
    espera_saida 0 "$st" "so manuais abertas: a fila do laco esta concluida"
    espera_texto "$saida" "concluída" "o encerramento e anunciado como fila concluida"
    espera_texto "$saida" "T007" "as tarefas manuais que ficaram sao nomeadas"
    nega_chamada "tarefa manual nunca abre sessao"

    # A proxima e paralela e de outra historia, mas cita um arquivo que a bloqueada tambem cita.
    # O [P] promete arquivos diferentes; a contradicao e o sinal de dependencia nao declarada.
    rearma nenhum
    marca T001; marca T002; marca T003
    sed -i 's|^\(- \[ \] T005 .*QuadruplicarTests\.cs\),|\1 e src/Prova.Nucleo/Calculadora.cs,|' "$fila"
    fila_commita "T005 passa a citar o arquivo da T004"
    estado_grava T004 estado=bloqueada tentativas=3 "bloqueio=implementacao bloqueada"
    st="$(laco)"
    espera_saida 1 "$st" "a proxima que cita um arquivo da bloqueada para o laco"
    espera_texto "$saida" "Calculadora\.cs, que T004 tambem cita" "o arquivo em comum e nomeado"
    nega_chamada "arquivo em comum com a bloqueada segura a tarefa"

    # ---- 17f. o trabalho da bloqueada nao segue para a proxima tarefa ------------------
    # A bloqueada deixa codigo na arvore. Se a rodada segue para a paralela, esse codigo nao
    # pode entrar no commit dela: o laco o guarda numa referencia com o nome da tarefa, aponta
    # a referencia no estado e devolve a arvore ao ultimo commit antes da proxima sessao.
    rearma nenhum
    marca T001; marca T002; marca T003; fila_commita "testes da US1 feitos"
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    st="$(LACO_ITERACOES=2 PROVA_DUBLE_MODO=laco-bloqueia,laco-commita laco)"
    espera_saida 0 "$st" "depois da bloqueada a rodada segue e a paralela commita"
    espera_escolhida T005 "a sessao seguinte e a da paralela de outra historia"
    vazou="$(git -C "$destino" diff --name-only "$head_antes" HEAD -- src/)"
    if [ -z "$vazou" ] && [ "$(git -C "$destino" rev-parse HEAD)" != "$head_antes" ]; then
      ok "o commit da paralela nao leva o codigo da bloqueada"
    else
      nok "o commit da paralela nao leva o codigo da bloqueada" "levou: $(printf '%s' "$vazou" | tr '\n' ' ')"
    fi
    guardada="$(git -C "$destino" for-each-ref --format='%(refname)' "refs/harness/bloqueadas/$(basename "$feature")/T004/")"
    if [ -n "$guardada" ] \
        && git -C "$destino" show --name-only --format= "$guardada" | grep -qxF src/Prova.Nucleo/BloqueadaT004.cs \
        && git -C "$destino" show --name-only --format= "$guardada" | grep -qxF src/Prova.Nucleo/Calculadora.cs; then
      ok "o trabalho da bloqueada fica guardado numa referencia com o nome dela"
    else
      nok "o trabalho da bloqueada fica guardado numa referencia com o nome dela" "referencia '${guardada:-<nenhuma>}'"
    fi
    apontada="$(estado_cmd sessoes "$estado_arq" T004 | tail -n1 | cut -f5)"
    if [ -n "$guardada" ] && [ "$apontada" = "$guardada" ]; then
      ok "o estado da bloqueada aponta a referencia do trabalho guardado"
    else
      nok "o estado da bloqueada aponta a referencia do trabalho guardado" "estado '$apontada', referencia '$guardada'"
    fi
    espera_texto "$saida" "git cherry-pick --no-commit" "o laco diz como recuperar o trabalho"

    # Duas bloqueadas seguidas na mesma rodada param o laco: a segunda costuma depender da
    # primeira de um jeito que o tasks.md nao declara.
    rearma nenhum
    marca T001; marca T002; marca T003; fila_commita "testes da US1 feitos"
    st="$(LACO_ITERACOES=3 PROVA_DUBLE_MODO=laco-bloqueia,laco-bloqueia,laco-commita laco)"
    espera_saida 1 "$st" "duas bloqueadas em sequencia param a rodada"
    espera_texto "$saida" "bloquearam em sequência" "a parada nomeia o bloqueio em sequencia"
    if [ "$(sessoes_abertas)" = "2" ]; then
      ok "depois da segunda bloqueada nenhuma sessao abre"
    else
      nok "depois da segunda bloqueada nenhuma sessao abre" "o laco abriu $(sessoes_abertas) sessoes"
    fi
    if [ -z "$(git -C "$destino" status --porcelain)" ]; then
      ok "a rodada para com a arvore limpa e o trabalho das duas guardado"
    else
      nok "a rodada para com a arvore limpa e o trabalho das duas guardado" \
        "$(git -C "$destino" status --porcelain | head -n3 | tr '\n' ' ')"
    fi
  else
    rearma nenhum
    estado_grava T003 estado=bloqueada tentativas=3 "bloqueio=resumo de prova da T003"
    st="$(laco)"
    espera_saida 1 "$st" "bloqueada com a proxima da mesma historia para o laco"
    espera_texto "$saida" "T003" "o laco nomeia a tarefa bloqueada"
    espera_texto "$saida" "resumo de prova da T003" "o laco mostra o motivo do bloqueio"
    nega_chamada "a mesma historia nao passa a frente da bloqueada"

    rearma nenhum
    marca T003; marca T004; marca T005; fila_commita "US1 e T005 feitas"
    st="$(laco)"
    espera_saida 0 "$st" "manual na frente de tarefa nao paralela encerra o laco"
    espera_texto "$saida" "T006" "a tarefa manual que segura a fila e nomeada"
    nega_chamada "tarefa manual nunca abre sessao"

    rearma nenhum
    for t in T003 T004 T005 T006; do marca "$t"; done
    fila_commita "historias feitas"
    st="$(laco)"
    espera_chamada "tarefa acrescentada pelo converge e executada"
    espera_escolhida T007 "o laco pula o TXXX e escolhe a tarefa de convergencia"
  fi

  # ---- 17c. a feature vem de onde o Spec Kit diz ----------------------------------------
  rearma nenhum
  st="$(SPECIFY_FEATURE_DIRECTORY="$outra_feature" laco)"
  espera_chamada "a variavel do Spec Kit aponta outra feature"
  espera_escolhida T001 "a tarefa escolhida e a da feature apontada pela variavel"
  espera_arquivo "$registro_dir/$(basename "$outra_feature").json" \
    "o estado da tarefa vai para o arquivo da feature apontada"

  rearma nenhum
  rm -f "$destino/.specify/feature.json"
  st="$(laco)"
  espera_saida 1 "$st" "sem feature apontada o laco nao comeca"
  espera_texto "$saida" "feature\.json" "a mensagem nomeia o ponteiro do Spec Kit"
  espera_texto "$saida" "SPECIFY_FEATURE_DIRECTORY" "a mensagem nomeia a variavel do Spec Kit"
  nega_chamada "sem feature nao ha sessao"

  # ---- 17d. pre-condicoes de uma rodada sem humano --------------------------------------
  # O implement para e pergunta quando ha checklist com item aberto, e em `claude -p` nao ha
  # quem responda. O laco confere antes, e diz o que falta.
  if [ -d "$destino/$feature/checklists" ]; then
    rearma nenhum
    sed -i '0,/^- \[x\]/s//- [ ]/' "$destino/$feature/checklists/requirements.md"
    fila_commita "checklist com item aberto"
    st="$(laco)"
    espera_saida 1 "$st" "checklist com item aberto impede a rodada"
    espera_texto "$saida" "checklists/requirements\.md" "a checklist aberta e nomeada"
    nega_chamada "checklist aberta nao abre sessao"
  fi

  rearma nenhum
  printf '\n- **FR-099**: O resultado MUST [NEEDS CLARIFICATION: arredondar para cima ou para baixo?]\n' \
    >> "$destino/$feature/$arquivo_clarificacao"
  fila_commita "duvida aberta no planejamento"
  st="$(laco)"
  espera_saida 1 "$st" "NEEDS CLARIFICATION sobrando impede a rodada"
  espera_texto "$saida" "$arquivo_clarificacao" "o arquivo com a duvida aberta e nomeado"
  nega_chamada "duvida aberta nao abre sessao"

  # ---- 17g. a extensao git do Spec Kit nao commita por fora do portao --------------------
  # O auto-commit dela roda por um script, que a recusa de `git commit` ao agente nao alcanca.
  # Ligado num evento do implement, o laco nao comeca; desligado, como vem no template, segue.
  rearma nenhum
  mkdir -p "$destino/.specify/extensions/git"
  printf 'auto_commit:\n  default: false\n  after_implement:\n    enabled: true\n    message: "[Spec Kit] Implementation progress"\n' \
    > "$destino/.specify/extensions/git/git-config.yml"
  fila_commita "extensao git com auto-commit no fim do implement"
  st="$(laco)"
  espera_saida 1 "$st" "auto-commit do implement ligado impede a rodada"
  espera_texto "$saida" "auto_commit\.after_implement" "o evento que commitaria e nomeado"
  nega_chamada "auto-commit ligado nao abre sessao"

  rearma nenhum
  mkdir -p "$destino/.specify/extensions/git"
  printf 'auto_commit:\n  default: false\n  after_implement:\n    enabled: false\n' \
    > "$destino/.specify/extensions/git/git-config.yml"
  fila_commita "extensao git com auto-commit desligado"
  st="$(laco)"
  espera_chamada "auto-commit desligado deixa a rodada seguir"

  espera_texto "$inst/settings.json" 'auto-commit\.sh' \
    "a configuracao da sessao recusa o script de auto-commit"

  # ---- 17h. commit que nao passou pelo portao nao conta como a tarefa feita --------------
  # O commit da tarefa e o que o portao grava. Um commit que aparece na sessao por outro
  # caminho e guardado com o nome da tarefa, a branch volta para onde estava e a rodada para.
  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-commita-por-fora laco)"
  espera_saida 1 "$st" "commit por fora do portao para a rodada"
  espera_texto "$saida" "não passou pelo portão" "o commit por fora e anunciado"
  head_igual "$head_antes" "a branch volta para onde estava antes da sessao"
  ref_por_fora="$(git -C "$destino" for-each-ref --format='%(refname)' "refs/harness/fora-do-portao/")"
  if [ -n "$ref_por_fora" ] && git -C "$destino" log --format=%s "$ref_por_fora" | grep -q 'commit por fora do duble'; then
    ok "o commit por fora fica guardado numa referencia com o nome da tarefa"
  else
    nok "o commit por fora fica guardado numa referencia com o nome da tarefa" "ref: '${ref_por_fora:-<nenhuma>}'"
  fi
  desfecho_por_fora="$(estado_cmd sessoes "$estado_arq" "$T_PRIMEIRA" | tail -n1 | cut -f1)"
  if [ "$desfecho_por_fora" = "commit-fora-do-portao" ]; then
    ok "o estado registra a sessao como commit por fora do portao"
  else
    nok "o estado registra a sessao como commit por fora do portao" "veio '$desfecho_por_fora'"
  fi

  # ---- 17e. versao e formato do Spec Kit ------------------------------------------------
  rearma nenhum
  printf '%s' "$FILA_FORA_DO_TEMPLATE" > "$fila"
  fila_commita "fila reescrita fora do template"
  st="$(laco)"
  espera_saida 1 "$st" "tasks.md fora do template impede a rodada"
  espera_texto "$saida" "tasks\.md" "a recusa nomeia o tasks.md"
  nega_chamada "fila ilegivel nao abre sessao"

  rearma nenhum
  sed -i 's/"speckit_version": *"[^"]*"/"speckit_version": "0.1.0"/' "$destino/.specify/init-options.json"
  fila_commita "versao do Spec Kit fora das testadas"
  st="$(laco)"
  espera_texto "$saida" "0\.1\.0.*testad|testad.*0\.1\.0" "versao fora das testadas e avisada"
  espera_chamada "versao fora das testadas avisa e segue"

  # ---- 19. falha de API nao e falha de tarefa ------------------------------------------
  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-api-sem-inicio laco)"
  espera_saida 2 "$st" "sessao que nao comecou sai como ambiente, nao como tarefa"
  espera_texto "$saida" "não chegou a começar" "a sessao que nao comecou e anunciada como tal"
  nega_texto "$saida" "não produziu commit" "sessao que nao comecou nao e culpada pela tarefa"
  espera_texto "$tmp_laco/ralph-sessoes.log" "api-sem-inicio" \
    "o registro guarda o desfecho da sessao que nao comecou"

  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-api-cortada laco)"
  espera_saida 2 "$st" "sessao cortada sai como ambiente, nao como tarefa"
  espera_texto "$saida" "cortada no meio" "a sessao cortada e anunciada como tal"
  espera_texto "$saida" "claude --resume" "o laco oferece retomar a sessao"
  nega_texto "$saida" "não produziu commit" "sessao cortada nao e culpada pela tarefa"
  espera_texto "$tmp_laco/ralph-sessoes.log" "429" "o registro guarda o status da API"

  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-fim-limpo laco)"
  espera_saida 1 "$st" "fim limpo sem commit continua sendo falha de tarefa"
  espera_texto "$saida" "não produziu commit" "fim limpo sem commit mantem a mensagem indistinta"
  nega_texto "$saida" "pausado até" "limite permitido no fluxo nao pausa nada"

  # ---- 19c. limite de uso: o laco pausa ate reabrir e retoma a mesma sessao --------------
  # A sessao parada no limite nao e a tarefa falhando: o trabalho esta na arvore. Dentro da
  # espera maxima, o laco dorme ate a reabertura e retoma a mesma sessao, sem contar tentativa;
  # alem dela, encerra dizendo quando reabre e como retomar. A espera e do duble de `sleep`.
  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-limite-perto,laco-commita laco)"
  espera_saida 0 "$st" "limite com reabertura proxima: a rodada pausa, retoma e fecha a tarefa"
  espera_texto "$saida" "pausado até [0-9]{2}:[0-9]{2}" "a pausa e anunciada com o horario da reabertura"
  espera="$(esperas | sed -n '1p')"
  if [ -n "$espera" ] && [ "$espera" -gt 300 ] && [ "$espera" -le 360 ]; then
    ok "a espera vai ate a reabertura declarada, com folga"
  else
    nok "a espera vai ate a reabertura declarada, com folga" "o laco pediu '${espera:-<nenhuma>}' segundos"
  fi
  if [ "$(sessoes_abertas)" = "2" ]; then ok "a retomada e uma segunda chamada do agente"; else
    nok "a retomada e uma segunda chamada do agente" "$(sessoes_abertas) chamada(s)"; fi
  read -r n_sessoes sid_estado desfecho_limite <<< "$(sessao_do_estado "$T_PRIMEIRA")"
  if [ "$(argv_depois --resume)" = "$sid_estado" ] && ! grep -qx -- '--session-id' "$registro_dir/argv"; then
    ok "a retomada e da mesma sessao, pelo id dela"
  else
    nok "a retomada e da mesma sessao, pelo id dela" "--resume '$(argv_depois --resume)', estado '$sid_estado'"
  fi
  if [ "$n_sessoes" = "1" ] && [ "$desfecho_limite" = "commit" ]; then
    ok "o estado registra uma sessao so, fechada com commit"
  else
    nok "o estado registra uma sessao so, fechada com commit" "$n_sessoes sessao(oes), desfecho '$desfecho_limite'"
  fi
  espera_estado "$T_PRIMEIRA" tentativas "" "corte por limite nao conta tentativa"
  head_andou "$head_antes" "a tarefa retomada fecha com commit"

  # O limite que segurou a revisao do portao espera do mesmo jeito: a sessao terminou bem, e o
  # evento que o portao deixou ao lado dos ganchos e o que o laco le.
  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-limite-do-portao,laco-commita laco)"
  espera_saida 0 "$st" "revisao no limite: o laco pausa, retoma a sessao e a tarefa fecha"
  espera_texto "$saida" "limite de uso \(seven_day\) — pausado até" "a pausa nomeia a janela que o portao achou"
  if [ "$(sessoes_abertas)" = "2" ] && [ -n "$(argv_depois --resume)" ]; then
    ok "a revisao segurada pelo limite volta pela mesma sessao"
  else
    nok "a revisao segurada pelo limite volta pela mesma sessao" "$(sessoes_abertas) chamada(s)"
  fi
  head_andou "$head_antes" "a tarefa segurada pela revisao fecha com commit"
  nega_arquivo "$hooks/.limite-de-uso" "o evento de limite do portao nao sobra"

  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-limite-longe laco)"
  espera_saida 2 "$st" "limite alem da espera maxima encerra como ambiente"
  espera_texto "$saida" "reabre às [0-9]{2}:[0-9]{2}" "o encerramento diz quando o limite reabre"
  espera_texto "$saida" "ralph\.sh --retomar" "o encerramento diz como retomar"
  if [ -z "$(esperas)" ]; then ok "alem da espera maxima o laco nao dorme"; else
    nok "alem da espera maxima o laco nao dorme" "pediu $(esperas | tr '\n' ' ')"; fi
  read -r _ sid_cortada desfecho_limite <<< "$(sessao_do_estado "$T_PRIMEIRA")"
  if [ "$desfecho_limite" = "limite-de-uso" ]; then ok "o estado registra a sessao parada no limite"; else
    nok "o estado registra a sessao parada no limite" "desfecho '$desfecho_limite'"; fi
  espera_estado "$T_PRIMEIRA" tentativas "" "a sessao parada no limite nao conta tentativa"
  espera_estado "$T_PRIMEIRA" estado "em-andamento" "a tarefa parada no limite segue em andamento"

  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-commita LACO_OPCOES=--retomar laco)"
  espera_saida 0 "$st" "--retomar continua a sessao parada, com o trabalho dela na arvore"
  if [ "$(argv_depois --resume)" = "$sid_cortada" ]; then ok "--retomar retoma a sessao que parou no limite"; else
    nok "--retomar retoma a sessao que parou no limite" "--resume '$(argv_depois --resume)', esperava '$sid_cortada'"; fi
  read -r n_sessoes _ desfecho_limite <<< "$(sessao_do_estado "$T_PRIMEIRA")"
  if [ "$n_sessoes" = "1" ] && [ "$desfecho_limite" = "commit" ]; then
    ok "a sessao retomada fecha o mesmo registro com commit"
  else
    nok "a sessao retomada fecha o mesmo registro com commit" "$n_sessoes sessao(oes), desfecho '$desfecho_limite'"
  fi
  head_andou "$head_antes" "a tarefa retomada pelo --retomar fecha com commit"

  rearma nenhum
  st="$(LACO_OPCOES=--retomar laco)"
  espera_saida 1 "$st" "--retomar sem sessao parada no limite recusa"
  nega_chamada "--retomar sem nada a retomar nao abre sessao"

  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-limite-perto LACO_OPCOES='--espera-maxima 0' laco)"
  espera_saida 2 "$st" "espera maxima zero desliga a retomada"
  espera_texto "$saida" "além da espera máxima \(0\)" "o encerramento cita a espera maxima pedida"

  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-limite-sem-reabertura laco)"
  espera_saida 2 "$st" "limite sem reabertura declarada encerra como ambiente"
  espera_texto "$saida" "não diz quando reabre" "o laco diz que nao soube quando reabre"
  if [ -z "$(esperas)" ]; then ok "sem reabertura declarada o laco nao adivinha uma espera"; else
    nok "sem reabertura declarada o laco nao adivinha uma espera" "pediu $(esperas | tr '\n' ' ')"; fi

  # ---- 19e. a sessao nao altera a instalacao do harness ----------------------------------
  # O agente que desliga o portao no perfil estaria verificando o proprio trabalho com regras
  # que ele mesmo trocou. A conferencia antes x depois da sessao pega o que escapou da recusa;
  # a mudanca proposital entre rodadas nao dispara nada.
  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-adultera laco)"
  espera_saida 1 "$st" "sessao que altera a instalacao para a rodada"
  espera_texto "$saida" "alterou a instalação do harness" "a alteracao e anunciada"
  espera_texto "$saida" "alterado: \.claude/harness/perfil\.sh" "a conferencia nomeia o arquivo alterado"
  head_igual "$head_antes" "a sessao que alterou a instalacao nao deixa commit"
  if [ -n "$(git -C "$destino" for-each-ref --format='%(refname)' refs/harness/instalacao-alterada/)" ]; then
    ok "o trabalho da sessao fica guardado com o nome da tarefa"
  else
    nok "o trabalho da sessao fica guardado com o nome da tarefa" "nenhuma referencia em refs/harness/instalacao-alterada/"
  fi
  read -r _ _ desfecho_adulterada <<< "$(sessao_do_estado "$T_PRIMEIRA")"
  if [ "$desfecho_adulterada" = "instalacao-alterada" ]; then ok "o estado registra a sessao que alterou a instalacao"; else
    nok "o estado registra a sessao que alterou a instalacao" "desfecho '$desfecho_adulterada'"; fi
  for ref in $(git -C "$destino" for-each-ref --format='%(refname)' refs/harness/instalacao-alterada/); do
    git -C "$destino" update-ref -d "$ref"
  done

  # Revisor do time editado entre rodadas: a rodada segue normalmente.
  rearma nenhum
  agente_original="${destino%/}.task-reviewer.original"
  cp "$destino/.claude/agents/task-reviewer.md" "$agente_original"
  printf '\nRegra do time, posta entre rodadas.\n' >> "$destino/.claude/agents/task-reviewer.md"
  st="$(PROVA_DUBLE_MODO=laco-commita laco)"
  espera_saida 0 "$st" "mudanca proposital entre rodadas nao para a rodada"
  nega_texto "$saida" "alterou a instalação" "a mudanca entre rodadas nao e acusada"
  cp "$agente_original" "$destino/.claude/agents/task-reviewer.md"
  rm -f "$agente_original"

  espera_texto "$inst/settings.json" 'Edit\(\*\*/\.claude/harness/\*\*\)' \
    "a sessao do laco recusa editar a instalacao"

  # ---- 19d. horario de inicio: as pre-condicoes rodam ja, a rodada espera ate o horario ----
  rearma nenhum
  st="$(PROVA_DUBLE_MODO=laco-commita LACO_OPCOES='--iniciar-em 23:59' laco)"
  espera_saida 0 "$st" "com horario de inicio a rodada espera e comeca"
  espera_texto "$saida" "a rodada começa às 23:59" "o laco anuncia o horario de inicio"
  espera="$(esperas | sed -n '1p')"
  if [ -n "$espera" ] && [ "$espera" -ge 0 ] && [ "$espera" -le 86400 ]; then
    ok "a espera do horario de inicio e de no maximo um dia"
  else
    nok "a espera do horario de inicio e de no maximo um dia" "o laco pediu '${espera:-<nenhuma>}'"
  fi
  rearma nenhum
  st="$(LACO_OPCOES='--iniciar-em 25:00' laco)"
  espera_saida 1 "$st" "horario de inicio invalido impede a rodada"
  espera_texto "$saida" "horario invalido" "a recusa diz que o horario e invalido"
  nega_chamada "horario invalido nao abre sessao"
  rearma nenhum
  st="$(LACO_OPCOES='--espera-maxima seis' laco)"
  espera_saida 1 "$st" "espera maxima invalida impede a rodada"
  nega_chamada "espera maxima invalida nao abre sessao"

  # ---- 19b. a classificacao e o fluxo legivel nao dependem do jq ------------------------
  # O laco classifica o fim e traduz o fluxo pela mesma leitura com ou sem `jq` na maquina:
  # quem decide se a rodada morreu por ambiente ou por tarefa e o `desfecho.py`, e quem torna o
  # fluxo legivel e o `fluxo.py`. Um `jq` alcancavel nao pode mudar nenhum dos dois.
  fluxo_sem_inicio="${destino%/}.fluxo-sem-inicio.jsonl"
  fluxo_cortada="${destino%/}.fluxo-cortada.jsonl"
  PROVA_DUBLE_MODO=laco-api-sem-inicio "$duble_dir/claude" < /dev/null > "$fluxo_sem_inicio" 2>/dev/null
  PROVA_DUBLE_MODO=laco-api-cortada    "$duble_dir/claude" < /dev/null > "$fluxo_cortada"    2>/dev/null

  caminho_sem_jq=""
  IFS=':' read -r -a partes_do_caminho <<< "$PATH"
  for p in "${partes_do_caminho[@]}"; do
    [ -n "$p" ] || continue
    achou_jq=""
    for sufixo in "" .exe .cmd .bat; do
      [ -e "$p/jq$sufixo" ] && achou_jq=1 && break
    done
    [ -n "$achou_jq" ] && continue
    caminho_sem_jq="${caminho_sem_jq:+$caminho_sem_jq:}$p"
  done
  if PATH="$caminho_sem_jq" command -v jq >/dev/null 2>&1; then
    nok "a classificacao do fim concorda sem-jq" "jq continua alcancavel; o ramo nao provaria nada"
    caminho_sem_jq=""
  fi

  for ambiente in com-jq sem-jq; do
    caminho="$PATH"
    [ "$ambiente" = "sem-jq" ] && caminho="$caminho_sem_jq:$uv_dir"
    resultado="$(
      PATH="$caminho"
      a="$(uv run --no-project --quiet "$hooks/desfecho.py" "$fluxo_sem_inicio" | sed -n '1p')"
      b="$(uv run --no-project --quiet "$hooks/desfecho.py" "$fluxo_cortada" | tr '\t\r' ' ' | tr '\n' ' ')"
      printf '%s %s' "$a" "$b"
    )"
    case "$resultado" in
      "sem-inicio cortada 429 rate_limit api_error "*)
        ok "a classificacao do fim concorda $ambiente" ;;
      *)
        nok "a classificacao do fim concorda $ambiente" "veio '$resultado'" ;;
    esac
    legivel="$(PATH="$caminho" uv run --no-project --quiet "$hooks/fluxo.py" "$fluxo_cortada" | tr -d '\r')"
    case "$legivel" in
      *"sessão iniciada  (claude-opus-5-5)"*"→ Edit  src/Prova.Nucleo/Calculadora.cs"*)
        ok "o fluxo legivel sai igual $ambiente" ;;
      *)
        nok "o fluxo legivel sai igual $ambiente" "veio '$legivel'" ;;
    esac
  done
  rm -f "$fluxo_sem_inicio" "$fluxo_cortada"

  # ---- 20. so o laco: sem portao, o commit e do laco e diz que nao passou pelo portao ----
  # O time pode abrir mao do portao por escolha explicita no perfil. A sessao perde os
  # ganchos e continua sem poder commitar; o laco commita a tarefa que ganhou o `[X]`, com um
  # rodape, e sessao sem o `[X]` conta tentativa. Nada disso pode ser silencioso.
  rearma nenhum 'PERFIL_SO_LACO=1'
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-marca laco)"
  espera_saida 0 "$st" "so o laco: a tarefa marcada fecha a iteracao"
  espera_texto "$saida" "portão DESLIGADO" "o laco anuncia que o portao esta desligado"
  config_argv="$(grep -A1 -x -- '--settings' "$registro_dir/argv" 2>/dev/null | sed -n '2p' | tr -d '\r')"
  case "$config_argv" in
    *settings-so-laco.json) ok "a sessao abre sem os ganchos do portao" ;;
    *) nok "a sessao abre sem os ganchos do portao" "--settings veio '${config_argv:-<ausente>}'" ;;
  esac
  if [ "$(git -C "$destino" rev-list --count "$head_antes..HEAD")" = "1" ]; then
    ok "o laco faz um commit so"
  else
    nok "o laco faz um commit so" "$(git -C "$destino" log --oneline "$head_antes..HEAD" | tr '\n' ' ')"
  fi
  if git -C "$destino" log -1 --format=%B | grep -qx 'Portao: desligado'; then
    ok "o commit diz que nao passou pelo portao"
  else
    nok "o commit diz que nao passou pelo portao" "$(git -C "$destino" log -1 --format=%B | tr '\n' ' ')"
  fi
  espera_texto "$estado_arq" '"portao": "desligado"' "a sessao fica registrada como sem portao"
  if [ -e "$hooks/.turn-task" ]; then
    nok "sem portao nao sobra marcador de turno" "o marcador ficou"
  else
    ok "sem portao nao sobra marcador de turno"
  fi

  rearma nenhum 'PERFIL_SO_LACO=1'
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-fim-limpo laco)"
  espera_texto "$saida" "sem o \[X\]" "so o laco: a sessao sem o [X] e dita"
  espera_estado "$T_PRIMEIRA" tentativas 1 "sem portao, sessao sem o [X] conta tentativa"
  if [ "$(git -C "$destino" rev-parse HEAD)" = "$head_antes" ]; then
    ok "sem o [X] nada e commitado"
  else
    nok "sem o [X] nada e commitado" "o HEAD andou"
  fi

  # ---- 20e. so o laco com a extensao git commitando: o laco so confere ------------------
  rearma nenhum 'PERFIL_SO_LACO=1' 'PERFIL_SO_LACO_COMMIT=extensao-git'
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  st="$(PROVA_DUBLE_MODO=laco-extensao laco)"
  espera_saida 0 "$st" "com a extensao commitando, um commit so fecha a tarefa"
  espera_texto "$saida" "commit da extensão git, sem portão" "o laco diz que o commit e da extensao"
  if [ "$(git -C "$destino" rev-list --count "$head_antes..HEAD")" = "1" ]; then
    ok "o commit da extensao fica, sem ser guardado como por fora"
  else
    nok "o commit da extensao fica, sem ser guardado como por fora" \
      "$(git -C "$destino" log --oneline "$head_antes..HEAD" | tr '\n' ' ')"
  fi
  config_argv="$(grep -A1 -x -- '--settings' "$registro_dir/argv" 2>/dev/null | sed -n '2p' | tr -d '\r')"
  case "$config_argv" in
    *settings-so-laco.json) nok "a sessao pode rodar o script da extensao" "veio $config_argv" ;;
    *) ok "a sessao pode rodar o script da extensao" ;;
  esac

  # ---- 20b. assinatura que nao funciona sem pergunta impede a rodada --------------------
  # O portao commita de dentro de um gancho, sem terminal; uma assinatura que pede senha o
  # deixaria parado ate o teto. O programa de assinatura que falha simula a chave ausente
  # sem depender das chaves desta maquina.
  rearma nenhum 'PERFIL_COMMIT_ASSINATURA=exigir'
  git -C "$destino" config gpg.program false
  st="$(laco)"
  git -C "$destino" config --unset gpg.program
  espera_saida 1 "$st" "assinatura exigida que nao funciona impede a rodada"
  nega_chamada "sem assinatura funcionando a rodada nao abre sessao"
  espera_texto "$saida" "assinatura do commit falhou" "o laco diz que o motivo e a assinatura"

  # ---- 20c. branch do laco, branch protegida e push ao fim da rodada --------------------
  # O remoto e um repositorio nu ao lado da copia: o push e provado sem sair da maquina.
  ramo_inicial="$(git -C "$destino" symbolic-ref --short HEAD)"
  ramo_do_laco="laco/$(basename "$feature")"
  remoto="${destino%/}.remoto.git"
  rm -rf "$remoto"
  git init -q --bare "$remoto"
  git -C "$destino" remote add origin "$remoto"
  rearma nenhum 'PERFIL_COMMIT_BRANCH=feature' "PERFIL_BRANCHES_PROTEGIDAS=($ramo_inicial)" \
    'PERFIL_PUSH=fim-da-rodada'
  st="$(PROVA_DUBLE_MODO=laco-commita laco)"
  espera_saida 0 "$st" "com branch do laco, a rodada commita"
  if [ "$(git -C "$destino" symbolic-ref --short HEAD)" = "$ramo_do_laco" ]; then
    ok "a rodada commita na branch do laco, e nao na protegida"
  else
    nok "a rodada commita na branch do laco, e nao na protegida" \
      "HEAD em $(git -C "$destino" symbolic-ref --short HEAD)"
  fi
  if [ "$(git -C "$remoto" rev-parse --verify --quiet "refs/heads/$ramo_do_laco")" \
      = "$(git -C "$destino" rev-parse HEAD)" ]; then
    ok "ao fim da rodada a branch do laco vai para o remoto"
  else
    nok "ao fim da rodada a branch do laco vai para o remoto" "o remoto nao tem o commit"
  fi
  espera_texto "$saida" "push — $ramo_do_laco enviada para origin" "o laco diz o que enviou"
  git -C "$destino" switch -q "$ramo_inicial"
  git -C "$destino" branch -q -D "$ramo_do_laco"

  rearma nenhum "PERFIL_BRANCHES_PROTEGIDAS=($ramo_inicial)"
  st="$(laco)"
  espera_saida 1 "$st" "branch protegida impede a rodada"
  nega_chamada "em branch protegida a rodada nao abre sessao"
  espera_texto "$saida" "protegida no perfil" "o laco diz que a branch e protegida"
  git -C "$destino" remote remove origin
  rm -rf "$remoto"

  # ---- 20d. o gancho commit-msg do time confere a mensagem antes da rodada ---------------
  # O portao nunca pula os ganchos do time. Mensagem fora do formato que o gancho exige faria
  # todo commit de tarefa ser recusado; o laco confere antes de abrir sessao.
  gancho_msg="$(git -C "$destino" rev-parse --git-path hooks/commit-msg)"
  case "$gancho_msg" in /*|[A-Za-z]:*) ;; *) gancho_msg="$destino/$gancho_msg" ;; esac
  cat > "$gancho_msg" <<'GANCHO'
#!/bin/sh
case "$(head -n1 "$1")" in
  feat:*|fix:*|chore:*|test:*) exit 0 ;;
esac
echo "mensagem fora do Conventional Commits" >&2
exit 1
GANCHO
  chmod +x "$gancho_msg"
  rearma nenhum
  st="$(laco)"
  espera_saida 1 "$st" "mensagem que o commit-msg do time recusa impede a rodada"
  nega_chamada "com a mensagem recusada a rodada nao abre sessao"
  espera_texto "$saida" "fora do Conventional Commits" "o laco traz o motivo do gancho do time"
  rearma nenhum 'PERFIL_COMMIT_FORMATO=conventional'
  st="$(laco)"
  espera_chamada "no formato que o gancho aceita, a rodada abre sessao"
  rm -f "$gancho_msg"

  rm -rf "$tmp_laco" "$registro_dir"
done

echo
echo "──────────────────────────────"
printf 'verificar: %s ok, %s falha(s)\n' "$passou" "$falhou"
[ "$falhou" -eq 0 ] || exit 1
exit 0
