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
#
# O mesmo vale para a varredura de segredo, por uma razao irma: ela e dependencia de
# ambiente, entao pode estar instalada aqui e ausente ali, e a travessia mudaria de resultado
# conforme a maquina. Uma instalacao real ainda varreria os arquivos sinteticos fabricados
# abaixo e devolveria veredito que nao e o que se mede. Os dois saem, e os dois voltam
# dublados so onde a assercao os quer.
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
# O caminho absoluto da instalacao real, resolvido ANTES de o filtro acima tirar o binario do
# caminho de busca. Um unico ramo o usa, para exercitar a ferramenta de verdade; todos os
# outros seguem com o duble, pelo determinismo. Guardar o caminho e a unica forma de ter as
# duas coisas — o filtro e por presenca no diretorio, entao depois dele nao ha como reachar.
GITLEAKS_REAL="$(command -v gitleaks 2>/dev/null || true)"

PATH_SEM_AGENTE="$(sem_binarios)"
if PATH="$PATH_SEM_AGENTE" command -v claude >/dev/null 2>&1; then
  echo "verificar: o binario do agente continua alcancavel — a travessia chamaria o modelo." >&2
  echo "verificar: os ramos de commit ficariam a merce do veredito da revisao. Abortando." >&2
  exit 1
fi
if PATH="$PATH_SEM_AGENTE" command -v gitleaks >/dev/null 2>&1; then
  echo "verificar: o binario de varredura continua alcancavel — a travessia varreria de verdade." >&2
  echo "verificar: o veredito passaria a depender da maquina, nao do harness. Abortando." >&2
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

# O dublê da varredura de segredo vive no MESMO diretório, pela mesma razão e com uma a mais.
#
# A varredura é dependência de ambiente: pode não existir na máquina onde a travessia roda. E
# o portão a exige por omissão, então o perfil que não a desliga não fecha turno nenhum sem
# ela — todos os ramos de commit passariam a depender de quem instalou o quê. Com o dublê, a
# travessia responde ao código do harness e não à máquina.
#
# O binário real é tirado do caminho de busca junto com o do agente, pelo mesmo motivo: uma
# instalação de verdade varreria os arquivos sintéticos que este script fabrica e devolveria
# veredito que não é o que se está medindo.
cp "$here/duble-gitleaks.sh" "$duble_dir/gitleaks"
chmod +x "$duble_dir/gitleaks"

# Tres caminhos de busca, e a diferenca entre eles e o que cada assercao quer medir:
#   PATH_SEM_AGENTE  — nenhum dos dois. E o estado de uma maquina sem instalacao nenhuma, e
#                      so quem mede a AUSENCIA passa este.
#   PATH_SO_GITLEAKS — a varredura dublada, o agente fora. O padrao de `roda`, porque e o que
#                      deixa um ramo qualquer chegar ao commit sem chamar modelo e sem parar
#                      na varredura.
#   PATH_COM_DUBLE   — os dois dublados. So os ramos que medem o veredito da revisao.
#
# Os dois dublês vivem no mesmo diretorio, entao separar exige um diretorio proprio para a
# varredura: por o `duble_dir` inteiro no caminho traria o agente junto.
gitleaks_dir="${destino_base}-duble-gitleaks"
rm -rf "$gitleaks_dir"
mkdir -p "$gitleaks_dir"
cp "$here/duble-gitleaks.sh" "$gitleaks_dir/gitleaks"
chmod +x "$gitleaks_dir/gitleaks"
PATH_SO_GITLEAKS="$gitleaks_dir:$PATH_SEM_AGENTE"
PATH_COM_DUBLE="$duble_dir:$PATH_SEM_AGENTE"

# O modo limpo é o default de todo ramo que só quer chegar ao commit. Os ramos que medem a
# varredura em si sobrescrevem a variável na própria asserção, como já se faz com o dublê do
# agente. Declarar aqui evita que cada ramo de commit precise saber que a camada existe.
export PROVA_GITLEAKS_MODO=limpo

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
    rm -f "$hooks/.build-pending" "$hooks/.turn-task" "$hooks/.stop-reentradas" \
      "$hooks/.review-pending" "$hooks/.gitleaks-pending"
  }

  # A sessao que este script diz ser, quando dirige o portao. O marcador de turno guarda de
  # qual sessao veio, e o portao so exerce autoridade sobre o turno que a sessao corrente
  # reivindica: sem um id declarado aqui, cada ramo abaixo estaria medindo o caminho de
  # marcador orfao em vez do caminho normal.
  sessao_propria="sessao-da-travessia"

  # roda <tarefa> <estado> <arquivo tocado> [stop_hook_active] [caminho de busca] [sessao] —
  # dirige um turno do portao. O caminho de busca padrao traz o dublê da varredura de segredo,
  # mas nao o do agente: sao dois binarios com politicas de ausencia opostas, e o default de
  # cada um segue a sua.
  #
  # O agente fica FORA por padrao porque a ausencia dele libera o turno sem veredito — os ramos
  # que nao falam de revisao atravessam sem chamar modelo, que e o que se quer. So quem mede a
  # revisao passa `PATH_COM_DUBLE`.
  #
  # A varredura fica DENTRO por padrao porque a ausencia dela RETEM o turno: com o binario fora,
  # todo ramo que chega ao commit pararia na varredura antes de alcancar o que ele mede, e a
  # falha apareceria em cima de assercoes que nao tem nada a ver com segredo. Quem mede a
  # ausencia passa `PATH_SEM_AGENTE`, que e o estado de uma maquina sem instalacao.
  roda() {
    local tarefa="$1" estado="$2" tocado="$3" reentrada="${4:-false}" busca="${5:-$PATH_SO_GITLEAKS}"
    local sessao="${6:-$sessao_propria}"
    if [ -n "$estado" ]; then
      awk -v id="$tarefa" -v e="$estado" '
        $0 ~ "^## " id " " { dentro = 1 }
        /^## / && $0 !~ "^## " id " " { dentro = 0 }
        dentro && /^Estado:/ { print "Estado: " e; next }
        { print }' "$fila" > "$fila.tmp" && mv "$fila.tmp" "$fila"
    fi
    [ -n "$tocado" ] && printf '%s\n' "$destino/$tocado" > "$hooks/.build-pending"
    # O marcador nasce pelo mesmo formato que o gancho de PostToolUse grava: tarefa na
    # primeira linha, sessao dona na segunda. Escreve-lo cru aqui faria a travessia provar um
    # formato que o harness nao produz mais.
    ( . "$hooks/lib-turno.sh"; turno_grava "$hooks/.turn-task" "$tarefa" "$sessao" )
    printf '{"session_id":"%s","stop_hook_active":%s}' "$sessao_propria" "$reentrada" \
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

  # ---- 9b. o marcador de turno e de uma sessao -----------------------------------------
  # O marcador e arquivo do repositorio, e o turno e de uma conversa. Sem o vinculo, qualquer
  # sessao aberta no mesmo diretorio herdava a tarefa do marcador como se fosse dela: o portao
  # ficava verde, via a tarefa em-andamento e recusava o encerramento — rodando build e as
  # suites a cada recusa, e instruindo o agente contra quem estava na conversa.
  #
  # Os ramos abaixo passam uma sessao dona diferente da que dirige o portao, que e o unico
  # jeito de dizer "este marcador nao e deste turno" pela entrada do gancho.
  rearma nenhum
  st="$(roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs false "$PATH_SO_GITLEAKS" \
    "sessao-alheia")"
  espera_saida 0 "$st" "marcador de outra sessao LIBERA o turno, nao prende"
  espera_texto "$saida" "marcador de turno e da sessao sessao-alheia" \
    "o aviso nomeia a sessao de onde o marcador veio"
  espera_texto "$saida" "para adotar o turno" "o aviso ensina como adotar o marcador"
  nega_texto "$saida" "continua em-andamento com o portao verde" \
    "nao cobra o fechamento de tarefa que nao e deste turno"
  nega_texto "$saida" "build-gate: portao —" "nenhuma etapa do portao roda para marcador alheio"
  espera_campo "$fila" F01 Tentativas 0 "marcador alheio nao conta tentativa"
  # A metade mais cara do defeito: a sessao liberada nao pode levar junto o estado de quem
  # esta trabalhando. Sem `.build-pending` a selecao de escopo cai para "roda todas", e sem
  # `.turn-task` o fechamento e o commit da outra sessao somem.
  if [ -f "$hooks/.turn-task" ] && [ -f "$hooks/.build-pending" ]; then
    ok "liberar por marcador alheio nao apaga o marcador da outra sessao"
  else
    nok "liberar por marcador alheio nao apaga o marcador da outra sessao" \
      "o turno vivo de outra sessao foi destruido"
  fi

  # O caminho normal continua o de antes: marcador da propria sessao cobra o fechamento.
  rearma nenhum
  st="$(roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 2 "$st" "marcador da propria sessao mantem o comportamento de sempre"
  espera_texto "$saida" "continua em-andamento com o portao verde" \
    "o turno proprio ainda cobra o fechamento da tarefa"

  # Teto de reentradas com marcador alheio. Era aqui que a sessao presa se libertava apagando
  # os dois marcadores sem perguntar de quem eram — e a tarefa da outra sessao perdia escopo e
  # ganhava tentativa sem ninguem ter trabalhado nela.
  rearma nenhum
  printf '%s' "9" > "$hooks/.stop-reentradas"
  st="$(roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs true "$PATH_SO_GITLEAKS" \
    "sessao-alheia")"
  espera_saida 0 "$st" "reentrada com marcador alheio libera o turno"
  if [ -f "$hooks/.turn-task" ] && [ -f "$hooks/.build-pending" ]; then
    ok "o teto de reentradas nao destroi marcador de outra sessao"
  else
    nok "o teto de reentradas nao destroi marcador de outra sessao" \
      "a sessao presa se libertou destruindo o turno alheio"
  fi
  espera_campo "$fila" F01 Tentativas 0 "reentrada alheia nao conta tentativa na tarefa da outra sessao"

  # O orcamento de reverificacao e do turno. Sobrevivendo ao turno que o gastou, o turno
  # seguinte — e a sessao seguinte — herdava a conta pela metade e era liberado cedo.
  rearma nenhum
  printf '%s' "9" > "$hooks/.stop-reentradas"
  st="$(roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs false)"
  espera_saida 2 "$st" "primeira parada do turno roda o portao mesmo com contador herdado"
  nega_texto "$saida" "teto atingido" "o contador herdado nao libera o turno novo"
  if [ -f "$hooks/.stop-reentradas" ]; then
    nok "a primeira parada do turno zera o contador de reverificacoes" \
      "o contador sobreviveu: $(cat "$hooks/.stop-reentradas")"
  else
    ok "a primeira parada do turno zera o contador de reverificacoes"
  fi

  # A valvula de escape declarada, na familia de RALPH_PERMITIR_SUJO e RALPH_IN_REVIEW: a
  # sessao que se declara conversacional nao tem turno para o portao verificar.
  rearma nenhum
  st="$(RALPH_SEM_PORTAO=1 roda F01 em-andamento src/Prova.Nucleo/Calculadora.cs)"
  espera_saida 0 "$st" "a valvula de escape libera o turno"
  espera_texto "$saida" "RALPH_SEM_PORTAO declarado" "a valvula de escape se anuncia"
  nega_texto "$saida" "build-gate: portao —" "nenhuma etapa roda com a valvula ligada"
  if [ -f "$hooks/.turn-task" ]; then
    ok "a valvula de escape nao apaga o marcador de turno"
  else
    nok "a valvula de escape nao apaga o marcador de turno" "o marcador foi destruido"
  fi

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

  # ---- 15b. os desfechos da varredura deterministica de segredo -------------------------
  # Mesmo caminho dos ramos acima — tarefa concluída, portao verde, indice preparado —, que e
  # o unico que alcanca a varredura. O que muda e a resposta do dublê, e o perfil: o vizinho
  # declara o desligamento, entao nele o que se prova e o silencio.
  #
  # A varredura roda ANTES da revisao de proposito, e a ordem se ve aqui: nos ramos que ela
  # retem, a revisao nao chega a ser chamada. Isso e o que impede o indice com credencial de
  # viajar para outro processo, e e barato de verificar — o dublê do agente reclamaria alto se
  # fosse invocado sem modo declarado.
  if [ "$perfil" = "catalog" ]; then
    rearma nenhum
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    printf '\npublic static class SegredoA\n{\n    public static int Um() => 1;\n}\n' \
      >> "$destino/src/Prova.Nucleo/Calculadora.cs"
    export PROVA_GITLEAKS_MODO=achou
    export PROVA_DUBLE_MODO=limpo
    st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    export PROVA_GITLEAKS_MODO=limpo
    unset PROVA_DUBLE_MODO
    espera_saida 2 "$st" "segredo no indice recusa o commit"
    espera_texto "$saida" "gitleaks reprovou" "a reprovacao da varredura e anunciada"
    espera_campo "$fila" F01 Estado em-andamento "segredo devolve a tarefa para em-andamento"
    espera_campo "$fila" F01 Tentativas 1 "segredo conta tentativa"
    if [ "$(git -C "$destino" rev-parse HEAD)" = "$head_antes" ]; then
      ok "segredo no indice impede o commit"
    else
      nok "segredo no indice impede o commit" "HEAD andou mesmo com segredo"
    fi
    # O marcador precisa carregar arquivo e linha: e isso que faz o proximo turno corrigir a
    # linha certa em vez de so saber que falhou.
    espera_texto "$hooks/.gitleaks-pending" "aws-access-token" "o marcador nomeia a regra que casou"
    espera_texto "$hooks/.gitleaks-pending" "appsettings\.json" "o marcador nomeia o arquivo"
    espera_texto "$hooks/.gitleaks-pending" "^Line: +12|Line: +12" "o marcador preserva a linha"
    nega_texto "$saida" "review: (sem findings|indisponivel)" \
      "a varredura retem antes de a revisao ser chamada"
    git -C "$destino" reset -q 2>/dev/null || true
    git -C "$destino" checkout -q -- . 2>/dev/null || true

    # Ausencia do binario: fail-closed. E o ramo que justifica a camada inteira — num laco que
    # commita sozinho, seguir sem varredura e commitar credencial sem ninguem olhando. O
    # caminho de busca sem dublê nenhum e exatamente o estado de uma maquina sem instalacao.
    rearma nenhum
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    printf '\npublic static class SegredoB\n{\n    public static int Um() => 1;\n}\n' \
      >> "$destino/src/Prova.Nucleo/Calculadora.cs"
    st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_SEM_AGENTE")"
    espera_saida 2 "$st" "binario ausente retem o turno (fail-closed)"
    espera_texto "$saida" "gitleaks: binario ausente" "a ausencia do binario e anunciada como tal"
    espera_texto "$saida" "winget install gitleaks|brew install gitleaks" \
      "a mensagem ensina como instalar"
    if [ "$(git -C "$destino" rev-parse HEAD)" = "$head_antes" ]; then
      ok "binario ausente impede o commit"
    else
      nok "binario ausente impede o commit" "HEAD andou sem a varredura ter corrido"
    fi
    espera_texto "$hooks/.gitleaks-pending" "dependencia de ambiente|nao e correcao de codigo|instalar o binario" \
      "o marcador diz que nao e correcao de codigo"
    git -C "$destino" reset -q 2>/dev/null || true
    git -C "$destino" checkout -q -- . 2>/dev/null || true

    # Marcador de revisao velho nao sobrevive a uma retencao da varredura. Reter aqui pula a
    # revisao, e com ela a limpeza que a revisao faz do proprio marcador ao comecar: sem esta
    # remocao, o finding do turno anterior continuaria em .review-pending e o contrato mandaria
    # o agente corrigi-lo, enquanto o segredo segue no indice. O marcador so vale para o indice
    # que o produziu.
    rearma nenhum
    printf '# finding de um turno anterior\n' > "$hooks/.review-pending"
    printf '\npublic static class SegredoF\n{\n    public static int Um() => 1;\n}\n' \
      >> "$destino/src/Prova.Nucleo/Calculadora.cs"
    export PROVA_GITLEAKS_MODO=achou
    export PROVA_DUBLE_MODO=limpo
    st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    export PROVA_GITLEAKS_MODO=limpo
    unset PROVA_DUBLE_MODO
    espera_saida 2 "$st" "segredo retem mesmo com marcador de revisao anterior no lugar"
    if [ -f "$hooks/.review-pending" ]; then
      nok "a retencao por segredo apaga o marcador de revisao velho" \
        "o marcador do turno anterior sobreviveu e mandaria corrigir o finding errado"
    else
      ok "a retencao por segredo apaga o marcador de revisao velho"
    fi
    git -C "$destino" reset -q 2>/dev/null || true
    git -C "$destino" checkout -q -- . 2>/dev/null || true

    # Ferramenta que falha sem decidir nao e "limpo". Ler status desconhecido como ausencia de
    # segredo seria o modo silencioso de perder a camada: ela continuaria no lugar, sempre
    # verde, sem nunca ter varrido.
    rearma nenhum
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    printf '\npublic static class SegredoC\n{\n    public static int Um() => 1;\n}\n' \
      >> "$destino/src/Prova.Nucleo/Calculadora.cs"
    export PROVA_GITLEAKS_MODO=quebrou
    export PROVA_DUBLE_MODO=limpo
    st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    export PROVA_GITLEAKS_MODO=limpo
    unset PROVA_DUBLE_MODO
    espera_saida 2 "$st" "ferramenta que falha sem decidir retem o turno"
    espera_texto "$saida" "a ferramenta falhou" "a falha da ferramenta e distinguida do achado"
    if [ "$(git -C "$destino" rev-parse HEAD)" = "$head_antes" ]; then
      ok "falha da ferramenta impede o commit"
    else
      nok "falha da ferramenta impede o commit" "HEAD andou sem veredito"
    fi
    git -C "$destino" reset -q 2>/dev/null || true
    git -C "$destino" checkout -q -- . 2>/dev/null || true

    # Indice limpo: libera e apaga o marcador. Marcador sobrevivente mandaria o proximo turno
    # corrigir o que ja foi saneado.
    rearma nenhum
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    printf '\npublic static class SegredoD\n{\n    public static int Um() => 1;\n}\n' \
      >> "$destino/src/Prova.Nucleo/Calculadora.cs"
    export PROVA_DUBLE_MODO=limpo
    st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    unset PROVA_DUBLE_MODO
    espera_saida 0 "$st" "indice limpo na varredura libera o commit"
    espera_texto "$saida" "gitleaks: indice limpo" "a varredura limpa e anunciada"
    if [ -f "$hooks/.gitleaks-pending" ]; then
      nok "varredura limpa apaga o marcador" "o marcador sobreviveu"
    else
      ok "varredura limpa apaga o marcador"
    fi

    # ---- 15c. a ferramenta de verdade, num ramo so -------------------------------------
    # Tudo acima passa pelo duble, e o duble responde o que mandaram responder: prova que o
    # portao reage certo a 0, a 1 e a status estranho, e nao prova que a ferramenta produz
    # esses codigos NESSA sintaxe. Sao duas afirmacoes diferentes, e a segunda so se verifica
    # chamando o binario.
    #
    # Este ramo cobre a juncao — sintaxe da chamada, codigo de saida e formato do relatorio —
    # e por isso usa o caminho absoluto resolvido la em cima, em vez de repor a instalacao no
    # caminho de busca: assim o duble segue valendo para todos os outros ramos e um so ponto
    # depende da maquina.
    #
    # A ausencia do binario aqui PULA, nao reprova. A travessia tem de fechar igual numa
    # maquina sem instalacao — o fail-closed da ausencia ja tem ramo proprio, logo acima, e e
    # dublado justamente para nao depender de quem instalou o que.
    if [ -z "$GITLEAKS_REAL" ]; then
      printf '  \033[33mpula\033[0m  a ferramenta real nao esta na maquina — ramo 15c ignorado\n'
    else
      rearma nenhum
      head_antes="$(git -C "$destino" rev-parse HEAD)"
      # O par completo, e nao so a chave de acesso: a regra casa o PAR. E nunca as chaves de
      # exemplo da documentacao da AWS, que sao allowlisted e devolveriam 0 — teste escrito
      # com elas parece furo do portao quando e dado ruim.
      cat > "$destino/src/Prova.Api/credencial.txt" <<'EOF'
aws_access_key_id     = "AKIA2E0A8F3B244C9986"
aws_secret_access_key = "kZ8mN3pQr7TvWxYz1AbCdEfGhJkLmNpQrStUvWxY"
EOF
      # O diretorio do binario real entra no caminho de busca no lugar do duble; o agente
      # segue fora, como em todo ramo que nao mede revisao.
      st="$(roda F01 concluída src/Prova.Api/credencial.txt false \
        "$(dirname "$GITLEAKS_REAL"):$PATH_SEM_AGENTE")"
      espera_saida 2 "$st" "a ferramenta real acha o segredo e retem o turno"
      espera_texto "$saida" "gitleaks reprovou" "a reprovacao da ferramenta real e anunciada"
      if [ "$(git -C "$destino" rev-parse HEAD)" = "$head_antes" ]; then
        ok "a ferramenta real impede o commit"
      else
        nok "a ferramenta real impede o commit" "HEAD andou com credencial no indice"
      fi
      # O que o duble nao podia provar: que o relatorio REAL traz o endereco do achado. Sem
      # `-v` a ferramenta imprime so a contagem, e o marcador nasceria sem arquivo nem linha —
      # o proximo turno saberia que falhou e nao onde corrigir.
      espera_texto "$hooks/.gitleaks-pending" "credencial\.txt" \
        "o marcador da ferramenta real nomeia o arquivo"
      espera_texto "$hooks/.gitleaks-pending" "Line: +[0-9]+" \
        "o marcador da ferramenta real traz a linha"
      espera_texto "$hooks/.gitleaks-pending" "RuleID: +[a-z-]+" \
        "o marcador da ferramenta real nomeia a regra"
      # E que o valor NAO viaja junto. O marcador e lido para dentro do contexto do agente;
      # sem `--redact` a camada que existe para impedir credencial de vazar entregaria a
      # credencial em claro ao processo seguinte.
      nega_texto "$hooks/.gitleaks-pending" "kZ8mN3pQr7TvWxYz1AbCdEfGhJkLmNpQrStUvWxY" \
        "o marcador nao carrega o valor do segredo em claro"
      espera_texto "$hooks/.gitleaks-pending" "REDACTED" "o valor aparece redigido no lugar"
      git -C "$destino" reset -q 2>/dev/null || true
      rm -f "$destino/src/Prova.Api/credencial.txt"

      # Indice limpo contra a ferramenta real: o outro lado do codigo de saida. Sem este par,
      # um portao que retivesse sempre passaria no ramo acima e ninguem veria.
      rearma nenhum
      head_antes="$(git -C "$destino" rev-parse HEAD)"
      printf '\npublic static class SegredoReal\n{\n    public static int Um() => 1;\n}\n' \
        >> "$destino/src/Prova.Nucleo/Calculadora.cs"
      st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false \
        "$(dirname "$GITLEAKS_REAL"):$PATH_SEM_AGENTE")"
      espera_saida 0 "$st" "a ferramenta real libera o indice limpo"
      espera_texto "$saida" "gitleaks: indice limpo" "a varredura real limpa e anunciada"
      if [ "$(git -C "$destino" rev-parse HEAD)" != "$head_antes" ]; then
        ok "indice limpo pela ferramenta real produz commit"
      else
        nok "indice limpo pela ferramenta real produz commit" "HEAD nao andou"
      fi
    fi
  else
    # Perfil com a varredura desligada: o portao nao a chama, e o dublê fica intocado. Sem o
    # binario no caminho de busca, um perfil que ainda a exigisse retera o turno — entao o
    # commit verde abaixo e a propria prova de que o interruptor responde.
    rearma nenhum
    head_antes="$(git -C "$destino" rev-parse HEAD)"
    printf '\npublic static class SegredoE\n{\n    public static int Um() => 1;\n}\n' \
      >> "$destino/src/Prova.Nucleo/Calculadora.cs"
    export PROVA_DUBLE_MODO=limpo
    st="$(roda F01 concluída src/Prova.Nucleo/Calculadora.cs false "$PATH_COM_DUBLE")"
    unset PROVA_DUBLE_MODO
    espera_saida 0 "$st" "perfil que desliga a varredura fecha o turno sem ela"
    nega_texto "$saida" "gitleaks:" "o portao nao anuncia varredura que o perfil desligou"
    if [ "$(git -C "$destino" rev-parse HEAD)" != "$head_antes" ]; then
      ok "perfil que desliga a varredura produz commit sem o binario na maquina"
    else
      nok "perfil que desliga a varredura produz commit sem o binario na maquina" "HEAD nao andou"
    fi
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

  # ---- 19. falha de API nao e falha de tarefa -----------------------------------------
  # Duas rodadas reais morreram por indisponibilidade de API e as duas foram anunciadas como
  # tarefa que nao fechou, o que leva a refazer trabalho que esta integro no disco. A
  # distincao e estrutural de proposito: nenhum dos ramos le status numerico nem texto de
  # mensagem, porque a lista de falhas de API cresce do lado de fora e todo tipo novo cairia
  # no lado errado. O registro guarda o tipo; a decisao nao depende dele.
  rearma nenhum
  # O laco cria um diretorio de log por rodada dentro de TMPDIR. Apontado para dentro da
  # instalacao, ele deixaria tres diretorios de sobra na arvore que a conferencia de
  # integridade vigia; um diretorio proprio, apagado ao fim, mantem a arvore como estava.
  tmp_laco="${destino%/}.tmp-laco"
  rm -rf "$tmp_laco"; mkdir -p "$tmp_laco"

  export PROVA_DUBLE_MODO=laco-api-sem-inicio
  TMPDIR="$tmp_laco" PATH="$PATH_COM_DUBLE" \
    bash "$destino/.claude/ralph.sh" 1 > "$saida" 2>&1
  st=$?
  unset PROVA_DUBLE_MODO
  espera_saida 2 "$st" "sessao que nao comecou sai como ambiente, nao como tarefa"
  espera_texto "$saida" "não chegou a começar" "a sessao que nao comecou e anunciada como tal"
  nega_texto "$saida" "não produziu commit" "sessao que nao comecou nao e culpada pela tarefa"
  espera_texto "$tmp_laco/ralph-sessoes.log" "api-sem-inicio" \
    "o registro guarda o desfecho da sessao que nao comecou"

  export PROVA_DUBLE_MODO=laco-api-cortada
  TMPDIR="$tmp_laco" PATH="$PATH_COM_DUBLE" \
    bash "$destino/.claude/ralph.sh" 1 > "$saida" 2>&1
  st=$?
  unset PROVA_DUBLE_MODO
  espera_saida 2 "$st" "sessao cortada sai como ambiente, nao como tarefa"
  espera_texto "$saida" "cortada no meio" "a sessao cortada e anunciada como tal"
  espera_texto "$saida" "pode estar íntegro na árvore" "o laco avisa que o trabalho pode estar na arvore"
  espera_texto "$saida" "claude --resume" "o laco oferece retomar a sessao"
  nega_texto "$saida" "não produziu commit" "sessao cortada nao e culpada pela tarefa"
  # O tipo do erro fica registrado sem que a decisao dependa dele: e o que permite entender
  # depois o que aconteceu, quando o .jsonl da iteracao ja tiver sido apagado.
  espera_texto "$tmp_laco/ralph-sessoes.log" "api-cortada" \
    "o registro guarda o desfecho da sessao cortada"
  espera_texto "$tmp_laco/ralph-sessoes.log" "429" "o registro guarda o status da API"
  espera_texto "$tmp_laco/ralph-sessoes.log" "rate_limit" "o registro guarda o erro da API"

  # Controle: fim limpo sem commit continua sendo problema de tarefa. Sem este ramo, os dois
  # acima poderiam estar capturando todo fim sem commit e a distincao seria aparente.
  export PROVA_DUBLE_MODO=laco-fim-limpo
  TMPDIR="$tmp_laco" PATH="$PATH_COM_DUBLE" \
    bash "$destino/.claude/ralph.sh" 1 > "$saida" 2>&1
  st=$?
  unset PROVA_DUBLE_MODO
  espera_saida 1 "$st" "fim limpo sem commit continua sendo falha de tarefa"
  espera_texto "$saida" "não produziu commit" "fim limpo sem commit mantem a mensagem indistinta"
  rm -rf "$tmp_laco"

  # ---- 19b. a classificacao degrada sem jq ---------------------------------------------
  # `jq` e opcional no laco, e esta classificacao decide se a rodada morreu por ambiente ou
  # por tarefa. Ficar indisponivel em quem nao tem `jq` devolveria o defeito que ela conserta,
  # entao os dois caminhos precisam concordar. As funcoes sao carregadas do laco instalado e
  # exercitadas com `jq` fora do caminho de busca.
  fluxo_sem_inicio="${destino%/}.fluxo-sem-inicio.jsonl"
  fluxo_cortada="${destino%/}.fluxo-cortada.jsonl"
  PROVA_DUBLE_MODO=laco-api-sem-inicio "$duble_dir/claude" < /dev/null > "$fluxo_sem_inicio" 2>/dev/null
  PROVA_DUBLE_MODO=laco-api-cortada    "$duble_dir/claude" < /dev/null > "$fluxo_cortada"    2>/dev/null

  # O filtro de binarios da travessia tira `claude` e `gitleaks`, nao `jq` — sem tirar tambem
  # o `jq` os dois ambientes abaixo seriam o mesmo caminho, e a assercao passaria sem provar
  # nada. A verificacao logo apos o laco confirma que ele saiu mesmo do caminho de busca.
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
    [ "$ambiente" = "sem-jq" ] && caminho="$caminho_sem_jq"
    resultado="$(
      PATH="$caminho"
      # shellcheck disable=SC1090
      . "$hooks/lib-desfecho.sh"
      sessao_produziu_trabalho "$fluxo_sem_inicio" && a=sim || a=nao
      fim_foi_erro "$fluxo_cortada" && b=sim || b=nao
      printf '%s %s %s' "$a" "$b" "$(detalhe_do_erro "$fluxo_cortada" | tr '\t' ' ')"
    )"
    case "$resultado" in
      "nao sim 429 rate_limit api_error "*)
        ok "a classificacao do fim concorda $ambiente" ;;
      *)
        nok "a classificacao do fim concorda $ambiente" "veio '$resultado'" ;;
    esac
  done
  rm -f "$fluxo_sem_inicio" "$fluxo_cortada"
done

echo
echo "──────────────────────────────"
printf 'verificar: %s ok, %s falha(s)\n' "$passou" "$falhou"
[ "$falhou" -eq 0 ] || exit 1
exit 0
