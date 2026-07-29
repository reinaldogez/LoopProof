#!/usr/bin/env bash
# Atravessa cada ramo de decisao do harness no repositorio de prova, sob um perfil.
#
# Uso: fixture/verificar.sh [perfil] [destino]
#      sem perfil, roda os dois: catalog e fn.
#
# O que este script prova e o que ele NAO prova.
#
# Ele dirige o portao diretamente, alimentando a entrada que o harness alimentaria, e
# verifica o codigo de saida, a mensagem e o estado da fila depois de cada ramo. Isso cobre
# a decisao do portao: o que ele roda, o que ele reprova, como classifica a falha, quando
# conta tentativa, quando bloqueia a tarefa e quando recusa o commit.
#
# Ele NAO cobre a reacao do agente. O agente faz parte do cenario: a maquina so se move
# quando ele responde ao vermelho. O ciclo completo — vermelho, correcao do agente, verde,
# commit — exige uma rodada de verdade sobre a tarefa corrigivel da fila, com o laco. Este
# script deixa o repositorio pronto para essa rodada e verifica tudo o que nao depende dela.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
raiz="$(cd "$here/.." && pwd)"

perfis=("${1:-}")
[ -z "${perfis[0]}" ] && perfis=(catalog fn)
destino_base="${2:-${TMPDIR:-/tmp}/prova-verificacao}"

passou=0
falhou=0

# O portao e dirigido com o binario do agente FORA do caminho de busca, de proposito.
#
# A segunda passada de revisao chama um modelo: custa dinheiro, leva minutos e devolve
# veredito que varia entre rodadas. Um script que atravessa os ramos de decisao do portao nao
# pode depender disso — o veredito da revisao tem prova propria e deterministica em
# provar-revisor.sh. Sem o binario, review_gate cai no ramo de indisponibilidade e libera sem
# veredito, que e exatamente o que os ramos de commit abaixo querem medir.
#
# Isto era acidental ate agora: o binario nao estava no caminho de busca da maquina, e a
# travessia passava por isso. Assim que ele entrou, cinco ramos passaram a reprovar — nao por
# defeito do portao, mas porque a revisao real recusa os diffs sinteticos que este script
# fabrica para chegar ate o commit.
#
# O filtro e por PRESENCA do executavel em cada entrada do caminho de busca, e nao pelo
# diretorio que `command -v` devolve: a mesma maquina pode ter mais de uma instalacao — a do
# gerenciador de pacotes e a do instalador nativo — e remover so a primeira deixa a segunda
# respondendo, com a travessia voltando a chamar o modelo sem ninguem perceber.
sem_agente() {
  local p partes=() sufixo achou resultado=""
  IFS=':' read -r -a partes <<< "$PATH"
  for p in "${partes[@]}"; do
    [ -n "$p" ] || continue
    achou=""
    for sufixo in "" .exe .cmd .bat; do
      [ -e "$p/claude$sufixo" ] && achou=1 && break
    done
    [ -n "$achou" ] && continue
    resultado="${resultado:+$resultado:}$p"
  done
  printf '%s' "$resultado"
}
PATH_SEM_AGENTE="$(sem_agente)"
if PATH="$PATH_SEM_AGENTE" command -v claude >/dev/null 2>&1; then
  echo "verificar: o binario do agente continua alcancavel — a travessia chamaria o modelo." >&2
  echo "verificar: os ramos de commit ficariam a merce do veredito da revisao. Abortando." >&2
  exit 1
fi

# O dublê do agente, para os ramos que precisam de veredito de revisão.
#
# Tirar o binario do caminho de busca deu travessia deterministica e tirou `lib-review.sh` das
# assercoes de vez: sem executavel, `review_gate` cai sempre no ramo de indisponibilidade, e os
# outros dois desfechos ficaram sem cobertura. O duble devolve os tres, enlatados.
#
# Ele vive num diretorio IRMAO do repositorio materializado, nunca dentro de `.claude/`: ali
# ele viraria achado da conferencia de integridade e exigiria uma excecao nova na lista de
# efemeros. E ele nunca entra em PATH_SEM_AGENTE — so as assercoes que o querem o acrescentam,
# o que mantem a distincao entre binario real (aborta a travessia, la em cima) e duble
# (escolhido de proposito, aqui).
duble_dir="${destino_base}-duble"
rm -rf "$duble_dir"
mkdir -p "$duble_dir"
cp "$here/duble-agente.sh" "$duble_dir/claude"
chmod +x "$duble_dir/claude"
PATH_COM_DUBLE="$duble_dir:$PATH_SEM_AGENTE"

ok()    { printf '  \033[32mok\033[0m    %s\n' "$1"; passou=$((passou + 1)); }
nok()   { printf '  \033[31mFALHA\033[0m %s\n' "$1"; printf '        %s\n' "$2"; falhou=$((falhou + 1)); }

espera_saida() { # <esperado> <obtido> <rotulo>
  if [ "$1" = "$2" ]; then ok "$3 (saida $2)"; else nok "$3" "esperava saida $1, veio $2"; fi
}
espera_texto() { # <arquivo> <padrao> <rotulo>
  if grep -qE "$2" "$1" 2>/dev/null; then ok "$3"; else nok "$3" "nao achei /$2/ na saida"; fi
}
nega_texto() { # <arquivo> <padrao> <rotulo>
  if grep -qE "$2" "$1" 2>/dev/null; then nok "$3" "achei /$2/ e nao devia"; else ok "$3"; fi
}
espera_campo() { # <fila> <id> <campo> <valor> <rotulo>
  local v; v="$(awk -v id="$2" -v f="$3" '
    $0 ~ "^## " id " " { dentro = 1; next }
    /^## / { dentro = 0 }
    dentro && $0 ~ "^" f ":" { sub("^" f ": *", ""); print; exit }' "$1")"
  if [ "$v" = "$4" ]; then ok "$5"; else nok "$5" "$3 = '$v', esperava '$4'"; fi
}

for perfil in "${perfis[@]}"; do
  destino="$destino_base-$perfil"
  echo
  echo "══════ perfil $perfil ══════"
  bash "$here/materializar.sh" "$perfil" "$destino" >/dev/null || {
    echo "verificar: materializacao falhou para $perfil" >&2; exit 1
  }
  cd "$destino" || exit 1
  fila="$destino/.specify/tarefas.md"
  hooks="$destino/.claude/hooks"
  # A captura de saida vive dentro do diretorio excluido: um arquivo de apoio solto na raiz
  # deixaria a arvore suja e o laco pararia na pre-condicao antes de chegar ao que se quer
  # verificar.
  saida="$destino/.claude/.saida"
  perfil_base="$destino/.claude/perfil.base.sh"
  cp "$destino/.claude/perfil.sh" "$perfil_base"

  # ---- 0. conferencia de integridade de `.claude/` -------------------------------------
  # O diretorio de configuracao e excluido do controle de versao e filtrado do commit, entao
  # uma edicao ali nao aparece no diff, no revisor nem no historico. Sem esta conferencia,
  # desarmar a injecao editando o perfil deixaria o portao verde de verdade e a rodada
  # pareceria sucesso sem ter provado nada.
  bash "$here/integridade.sh" conferir "$destino" > "$saida" 2>&1
  st=$?
  espera_saida 0 "$st" "a conferencia de integridade passa logo apos materializar"
  if [ -s "$saida" ]; then
    nok "a conferencia fica silenciosa quando nada mudou" "imprimiu: $(head -n1 "$saida")"
  else
    ok "a conferencia fica silenciosa quando nada mudou"
  fi
  printf '\n# edicao a mao, para provar que a conferencia acusa\n' >> "$destino/.claude/perfil.sh"
  bash "$here/integridade.sh" conferir "$destino" > "$saida" 2>&1
  st=$?
  espera_saida 1 "$st" "a conferencia acusa edicao a mao no perfil"
  espera_texto "$saida" "ALTERADO .*perfil\.sh" "a conferencia nomeia o arquivo alterado"
  cp "$perfil_base" "$destino/.claude/perfil.sh"

  # ---- 0b. extracao de JSON ancorada no objeto certo -----------------------------------
  # O ramo sem jq e o unico que roda no ambiente real, e e ele que se prova aqui: a carga
  # traz o mesmo nome de campo duas vezes, e o do objeto que interessa vem DEPOIS do outro.
  carga='{"outro":{"file_path":"/nao/e/esse.cs"},"tool_input":{"file_path":"/e/esse.cs"}}'
  obtido="$( . "$hooks/lib-json.sh"; _json_string_bruta "$carga" file_path tool_input )"
  if [ "$obtido" = "/e/esse.cs" ]; then
    ok "a extracao sem jq ancora a busca no objeto certo"
  else
    nok "a extracao sem jq ancora a busca no objeto certo" "veio '$obtido'"
  fi

  # ---- 0c. escrita na fila preserva barra invertida -------------------------------------
  # O resumo de falha carrega caminho absoluto, e num repositorio Windows ele vem com barra
  # invertida. Escrito por atribuicao de linha de comando de `awk`, cada escape era consumido
  # e o humano lia um caminho que nao existe. E a linha que ele usa para desbloquear a tarefa,
  # entao adulterada ela vale menos que ausente.
  bloco_tmp="$destino/.claude/.fila-escape"
  printf '## X01 — prova\nFila: loop\nEstado: em-andamento\nTentativas: 0\n\ntexto livre\n' \
    > "$bloco_tmp"
  caminho_win='C:\Users\Admin\AppData\Local\Temp\alvo.cs(7,9): error CS0117'
  ( . "$hooks/lib-tasks.sh"
    append_line_to_block "$bloco_tmp" X01 "Bloqueio: $caminho_win"
    _rewrite_line "$bloco_tmp" 4 "Tentativas: $caminho_win" ) > "$saida" 2>&1
  lido="$(sed -n 's/^Bloqueio: //p' "$bloco_tmp")"
  if [ "$lido" = "$caminho_win" ]; then
    ok "a linha de bloqueio preserva as barras invertidas do caminho"
  else
    nok "a linha de bloqueio preserva as barras invertidas do caminho" "veio '$lido'"
  fi
  lido="$(sed -n 's/^Tentativas: //p' "$bloco_tmp")"
  if [ "$lido" = "$caminho_win" ]; then
    ok "a troca de linha preserva as barras invertidas do conteudo"
  else
    nok "a troca de linha preserva as barras invertidas do conteudo" "veio '$lido'"
  fi
  if [ -s "$saida" ]; then
    nok "escrever caminho do Windows na fila nao polui o fluxo de erro" "imprimiu: $(head -n1 "$saida")"
  else
    ok "escrever caminho do Windows na fila nao polui o fluxo de erro"
  fi
  rm -f "$bloco_tmp"

  # rearma <modo> [linhas extras de perfil] — devolve o repositorio ao estado inicial da
  # rodada e planta o modo pedido. A plantacao vive no perfil, que esta fora do escopo
  # declarado de toda tarefa: plantar editando codigo seria reversivel pelo agente.
  rearma() {
    local modo="$1"; shift
    git -C "$destino" checkout -q -- . 2>/dev/null || true
    cp "$here/fila/tarefas.md" "$fila"
    # Este script dirige o portao direto e controla o estado de cada tarefa por conta
    # propria, entao precisa da camada de fila ativa em todas as que ele usa. Na fila de
    # partida F03 nasce manual, porque numa rodada de verdade um teste insatisfazivel
    # impediria as outras tarefas de fechar — restricao do laco, nao do portao.
    local t
    for t in F01 F02 F03; do
      awk -v id="$t" '
        $0 ~ "^## " id " " { dentro = 1 }
        /^## / && $0 !~ "^## " id " " { dentro = 0 }
        dentro && /^Fila:/ { print "Fila: loop"; next }
        { print }' "$fila" > "$fila.tmp" && mv "$fila.tmp" "$fila"
    done
    cp "$perfil_base" "$destino/.claude/perfil.sh"
    if [ "$modo" != "nenhum" ]; then
      printf '\nPERFIL_ENV+=("PROVA_INJETAR=%s")\n' "$modo" >> "$destino/.claude/perfil.sh"
    fi
    local extra
    for extra in "$@"; do printf '%s\n' "$extra" >> "$destino/.claude/perfil.sh"; done
    rm -f "$hooks/.build-pending" "$hooks/.turn-task" "$hooks/.stop-reentradas" "$hooks/.review-pending"
  }

  # roda <tarefa> <estado> <arquivo tocado> [stop_hook_active] [caminho de busca] — dirige um
  # turno do portao. O caminho de busca e o sem-agente por padrao; so os ramos que querem
  # veredito de revisao passam o que tem o duble.
  roda() {
    local tarefa="$1" estado="$2" tocado="$3" reentrada="${4:-false}" busca="${5:-$PATH_SEM_AGENTE}"
    if [ -n "$estado" ]; then
      awk -v id="$tarefa" -v e="$estado" '
        $0 ~ "^## " id " " { dentro = 1 }
        /^## / && $0 !~ "^## " id " " { dentro = 0 }
        dentro && /^Estado:/ { print "Estado: " e; next }
        { print }' "$fila" > "$fila.tmp" && mv "$fila.tmp" "$fila"
    fi
    [ -n "$tocado" ] && printf '%s\n' "$destino/$tocado" > "$hooks/.build-pending"
    printf '%s' "$tarefa" > "$hooks/.turn-task"
    printf '{"stop_hook_active":%s}' "$reentrada" \
      | PATH="$busca" bash "$hooks/build-gate.sh" > "$saida" 2>&1
    echo $?
  }

  # ---- 1. portao verde, tarefa ainda em-andamento → o gate cobra o fechamento ----------
  rearma nenhum
  st="$(roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "verde com tarefa aberta retem o turno"
  espera_texto "$saida" "continua em-andamento com o portao verde" "o gate cobra o fechamento da tarefa"

  # ---- 2. build vermelho conta tentativa ------------------------------------------------
  rearma build
  st="$(roda F02 em-andamento src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "build vermelho retem o turno"
  espera_texto "$saida" "error CS" "a saida traz o erro de compilacao"
  espera_campo "$fila" F02 Tentativas 1 "build vermelho contou a primeira tentativa"

  # ---- 3. estilo: o perfil decide se reprova no build ou na etapa de estilo -------------
  rearma estilo
  st="$(roda F02 em-andamento src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "violacao de estilo retem o turno"
  if [ "$perfil" = "catalog" ]; then
    espera_texto "$saida" "dotnet build .* FALHOU" "com aviso como erro, a violacao derruba o build"
  else
    espera_texto "$saida" "format style .* FALHOU" "sem aviso como erro, quem reprova e a etapa de estilo"
  fi

  # ---- 4. teste vermelho ----------------------------------------------------------------
  rearma corrigivel
  st="$(roda F02 em-andamento src/Prova.Nucleo/Calculadora.cs)"
  if [ "$perfil" = "catalog" ]; then
    espera_saida 2 "$st" "teste vermelho retem o turno"
    espera_texto "$saida" "dotnet test" "a etapa de teste e nomeada na reprovacao"
  else
    # A suite unica do perfil de notificacoes nao cobre o teste armado; o portao fica verde
    # e a cobranca de fechamento aparece. Isso tambem e informacao: suite declarada e o que
    # o gate roda, e o que ela nao cobre nao e verificado.
    espera_saida 2 "$st" "portao verde com tarefa aberta retem o turno"
  fi

  # ---- 5. tres reprovacoes seguidas bloqueiam a tarefa ---------------------------------
  rearma incorrigivel
  if [ "$perfil" = "catalog" ]; then
    st1="$(roda F03 em-andamento src/Prova.Nucleo/Calculadora.cs)"
    espera_campo "$fila" F03 Tentativas 1 "primeira reprovacao contou tentativa"
    st2="$(roda F03 "" src/Prova.Nucleo/Calculadora.cs)"
    espera_campo "$fila" F03 Tentativas 2 "segunda reprovacao contou tentativa"
    st3="$(roda F03 "" src/Prova.Nucleo/Calculadora.cs)"
    espera_saida 0 "$st3" "a terceira reprovacao libera o turno"
    espera_campo "$fila" F03 Estado bloqueada "a terceira reprovacao bloqueia a tarefa"
    if awk -v id=F03 '
        $0 ~ "^## " id " " { dentro = 1; next }
        /^## / { dentro = 0 }
        dentro && /^Bloqueio:/ { achou = 1 }
        END { exit(achou ? 0 : 1) }' "$fila"; then
      ok "a tarefa bloqueada ganhou linha de bloqueio"
    else
      nok "a tarefa bloqueada ganhou linha de bloqueio" "nenhuma linha Bloqueio: no bloco"
    fi

    # ---- 6. a linha de bloqueio some quando a tarefa volta a andar ---------------------
    (
      # shellcheck source=/dev/null
      . "$destino/.claude/hooks/lib-profile.sh"
      . "$destino/.claude/perfil.sh"
      # shellcheck source=/dev/null
      . "$destino/.claude/hooks/lib-tasks.sh"
      set_field "$fila" F03 Estado "pendente"
    )
    if awk -v id=F03 '
        $0 ~ "^## " id " " { dentro = 1; next }
        /^## / { dentro = 0 }
        dentro && /^Bloqueio:/ { achou = 1 }
        END { exit(achou ? 1 : 0) }' "$fila"; then
      ok "desbloquear apaga a linha de bloqueio junto"
    else
      nok "desbloquear apaga a linha de bloqueio junto" "a linha sobreviveu ao desbloqueio"
    fi
  fi

  # ---- 7. falha de infraestrutura nao e culpa do agente --------------------------------
  if [ "$perfil" = "catalog" ]; then
    rearma infra
    st="$(roda F02 em-andamento src/Prova.Nucleo/Calculadora.cs)"
    espera_saida 1 "$st" "falha de ambiente libera o turno"
    espera_texto "$saida" "INFRAESTRUTURA" "a falha de ambiente e anunciada como tal"
    espera_campo "$fila" F02 Tentativas 0 "falha de ambiente nao conta tentativa"
  fi

  # ---- 8. segunda parada do turno reverifica, nao libera --------------------------------
  rearma build
  st="$(roda F02 em-andamento src/Prova.Nucleo/Calculadora.cs true)"
  espera_saida 2 "$st" "a segunda parada do turno reverifica o portao"
  espera_texto "$saida" "reverificando o portao" "a reverificacao e anunciada"
  espera_texto "$saida" "marcadores na reverificacao" "a reverificacao declara o estado dos marcadores"
  espera_texto "$saida" "\.build-pending: presente, \.turn-task: presente" "os dois marcadores sobreviveram"
  espera_texto "$saida" "error CS" "a reverificacao roda o portao de verdade"
  nega_texto "$saida" "releasing without a second build" "nao ha mais auto-liberacao"

  # ---- 9. teto de reverificacoes dentro do turno ---------------------------------------
  printf '%s' "9" > "$hooks/.stop-reentradas"
  st="$(roda F02 "" src/Prova.Nucleo/Calculadora.cs true)"
  espera_saida 0 "$st" "o teto de reverificacoes libera o turno"
  espera_texto "$saida" "teto atingido" "o teto de reverificacoes e anunciado"

  # ---- 10. perfil sem suite declarada falha, nao segue ---------------------------------
  rearma nenhum 'PERFIL_SUITES=()'
  st="$(roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 1 "$st" "perfil sem suite declarada faz o gate falhar"
  espera_texto "$saida" "nao declara nenhuma suite" "a ausencia de suite e anunciada"

  # ---- 11. selecao de suite pelo fecho de referencias ----------------------------------
  if [ "$perfil" = "catalog" ]; then
    rearma nenhum
    st="$(roda F01 em-andamento src/Prova.Api/Servico.cs)"
    espera_texto "$saida" "Prova.Tests.Api" "editar o projeto de entrada seleciona a suite dele"
    nega_texto "$saida" "rodando testes em:(.|\n)*Prova.Tests.Unit" "e nao seleciona a suite que nao o alcanca"

    rearma nenhum
    st="$(roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs)"
    espera_texto "$saida" "Prova.Tests.Unit" "editar o nucleo seleciona a suite direta"
    espera_texto "$saida" "Prova.Tests.Api" "e tambem a suite que so o alcanca por transitividade"
  fi

  # ---- 12. turno sem nada a preparar nao executa etapa nenhuma -------------------------
  # A pergunta "ha algo preparado" vivia dentro do ramo da tarefa concluida, depois de rodar
  # tudo. Sem marcador de codigo o escopo fica desconhecido e a selecao de suite degrada para
  # o conjunto inteiro, entao o turno que nao editou nada era o mais caro de todos: solution
  # completa e todas as suites para decidir sobre um diff vazio.
  rearma nenhum
  st="$(roda F01 em-andamento "")"
  espera_saida 2 "$st" "turno sem nada a preparar retem o turno"
  espera_texto "$saida" "sem marcador de codigo, sem alteracao preparavel" \
    "a mensagem nomeia os dois fatos que compoem a condicao"
  nega_texto "$saida" "build-gate: portao —" "nenhuma etapa do portao foi executada"
  nega_texto "$saida" "rodando testes em" "nenhuma suite foi executada"
  espera_campo "$fila" F01 Tentativas 1 "turno vazio conta tentativa"

  # ---- 13. vazamento no indice recusa o commit -----------------------------------------
  rearma nenhum
  printf '// referencia a .specify que nao pode ser versionada\nnamespace Prova.Nucleo;\n\npublic static class Vaza\n{\n    public static int Um() => 1;\n}\n' \
    > "$destino/src/Prova.Nucleo/Vaza.cs"
  st="$(roda F01 concluída src/Prova.Nucleo/Vaza.cs)"
  espera_saida 2 "$st" "vazamento no indice recusa o commit"
  espera_texto "$saida" "commit de F01 falhou|leak:" "o vazamento e anunciado"
  espera_campo "$fila" F01 Estado em-andamento "vazamento devolve a tarefa para em-andamento"
  espera_campo "$fila" F01 Tentativas 1 "vazamento conta tentativa"
  git -C "$destino" reset -q 2>/dev/null || true
  rm -f "$destino/src/Prova.Nucleo/Vaza.cs"

  # ---- 14. tarefa concluída e limpa vira commit ----------------------------------------
  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  printf '\npublic static class Extra\n{\n    public static int Um() => 1;\n}\n' \
    >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "tarefa concluída com portao verde encerra o turno"
  if [ "$(git -C "$destino" rev-parse HEAD)" != "$head_antes" ]; then
    ok "a tarefa concluída produziu commit"
  else
    nok "a tarefa concluída produziu commit" "HEAD nao andou"
  fi

  # ---- 15. os tres desfechos da segunda passada de revisao ------------------------------
  # Mesmo caminho do ramo acima — tarefa concluída, portao verde, indice preparado —, que e o
  # unico que alcanca a revisao. O que muda e a resposta do duble. Cada caso acrescenta uma
  # classe de nome proprio: a anterior ja foi commitada, e repetir o nome quebraria o build
  # por tipo duplicado.
  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  printf '\npublic static class RevisaoA\n{\n    public static int Um() => 1;\n}\n' \
    >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  export PROVA_DUBLE_MODO=finding
  st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  unset PROVA_DUBLE_MODO
  espera_saida 2 "$st" "finding de revisao recusa o commit"
  espera_texto "$saida" "revisao reprovou" "a reprovacao da revisao e anunciada"
  espera_campo "$fila" F01 Estado em-andamento "finding devolve a tarefa para em-andamento"
  espera_campo "$fila" F01 Tentativas 1 "finding conta tentativa"
  if [ "$(git -C "$destino" rev-parse HEAD)" = "$head_antes" ]; then
    ok "finding de revisao impede o commit"
  else
    nok "finding de revisao impede o commit" "HEAD andou mesmo com finding"
  fi
  if grep -qE '^# Finding [0-9]+:' "$hooks/.review-pending" 2>/dev/null; then
    ok "o finding fica legivel em .review-pending"
  else
    nok "o finding fica legivel em .review-pending" "sem cabecalho de finding no marcador"
  fi
  git -C "$destino" reset -q 2>/dev/null || true
  git -C "$destino" checkout -q -- . 2>/dev/null || true

  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  printf '\npublic static class RevisaoB\n{\n    public static int Um() => 1;\n}\n' \
    >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  export PROVA_DUBLE_MODO=limpo
  st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  unset PROVA_DUBLE_MODO
  espera_saida 0 "$st" "revisao sem finding libera o commit"
  espera_texto "$saida" "review: sem findings" "a ausencia de finding e anunciada"
  if [ "$(git -C "$destino" rev-parse HEAD)" != "$head_antes" ]; then
    ok "revisao sem finding produz commit"
  else
    nok "revisao sem finding produz commit" "HEAD nao andou"
  fi
  if [ -f "$hooks/.review-pending" ]; then
    nok "revisao limpa apaga o marcador de pendencia" "o marcador sobreviveu"
  else
    ok "revisao limpa apaga o marcador de pendencia"
  fi

  # Indisponibilidade nao e veredito: sem ela, rede fora ou limite de taxa bloqueariam uma
  # tarefa correta em tres voltas.
  rearma nenhum
  head_antes="$(git -C "$destino" rev-parse HEAD)"
  printf '\npublic static class RevisaoC\n{\n    public static int Um() => 1;\n}\n' \
    >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  export PROVA_DUBLE_MODO=infra
  st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
  unset PROVA_DUBLE_MODO
  espera_saida 0 "$st" "revisao indisponivel libera o turno"
  espera_texto "$saida" "review: indisponivel" "a indisponibilidade e anunciada como tal"
  if [ "$(git -C "$destino" rev-parse HEAD)" != "$head_antes" ]; then
    ok "revisao indisponivel nao impede o commit"
  else
    nok "revisao indisponivel nao impede o commit" "HEAD nao andou"
  fi

  # ---- 16. o laco recusa comecar com a arvore suja -------------------------------------
  printf '\n// sujeira deliberada\n' >> "$destino/src/Prova.Nucleo/Calculadora.cs"
  PATH="$PATH_SEM_AGENTE" bash "$destino/.claude/ralph.sh" 1 > "$saida" 2>&1
  st=$?
  espera_saida 1 "$st" "o laco recusa comecar com a arvore suja"
  espera_texto "$saida" "arvore de trabalho suja|árvore de trabalho suja" "a sujeira e nomeada"
  git -C "$destino" checkout -q -- . 2>/dev/null || true

  # ---- 17. fila sem tarefa elegivel encerra como concluida, nao como erro --------------
  # F05 e de laco e esta pendente, mas depende de tarefa manual, que nunca conclui. Uma
  # verificacao que olhasse so fila e estado acharia trabalho, gastaria uma iteracao inteira
  # para o agente descobrir que nao ha, e encerraria pelo caminho de erro.
  rearma nenhum
  for t in F01 F02 F03; do
    awk -v id="$t" '
      $0 ~ "^## " id " " { dentro = 1 }
      /^## / && $0 !~ "^## " id " " { dentro = 0 }
      dentro && /^Estado:/ { print "Estado: concluída"; next }
      { print }' "$fila" > "$fila.tmp" && mv "$fila.tmp" "$fila"
  done
  PATH="$PATH_SEM_AGENTE" bash "$destino/.claude/ralph.sh" 1 > "$saida" 2>&1
  st=$?
  espera_saida 0 "$st" "fila sem tarefa elegivel encerra como concluida"
  espera_texto "$saida" "fila de laço concluída" "o encerramento e anunciado como fila concluida"
  espera_texto "$saida" "F05.*depende de F04" "a tarefa travada por dependencia manual e nomeada"
  nega_texto "$saida" "não produziu commit" "nao encerra pelo caminho de erro"

  # ---- 18. o laco nomeia a tarefa bloqueada -------------------------------------------
  rearma nenhum
  awk '
    $0 ~ "^## F03 " { dentro = 1 }
    /^## / && $0 !~ "^## F03 " { dentro = 0 }
    dentro && /^Estado:/ { print "Estado: bloqueada"; next }
    { print }' "$fila" > "$fila.tmp" && mv "$fila.tmp" "$fila"
  PATH="$PATH_SEM_AGENTE" bash "$destino/.claude/ralph.sh" 1 > "$saida" 2>&1
  st=$?
  espera_saida 1 "$st" "o laco para diante de tarefa bloqueada"
  espera_texto "$saida" "F03" "o laco nomeia a tarefa bloqueada"
done

echo
echo "──────────────────────────────"
printf 'verificar: %s ok, %s falha(s)\n' "$passou" "$falhou"
[ "$falhou" -eq 0 ] || exit 1
exit 0
