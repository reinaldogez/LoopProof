#!/usr/bin/env bash
# Varredura deterministica de segredo sobre o indice, carregada com source pelo gate.
#
# Nada aqui roda ao ser carregado: sao apenas definicoes de funcao.
#
# Por que existe, e por que e separado da guarda de nao-vazamento. Sao duas regras
# diferentes com dois interruptores diferentes. A guarda de nao-vazamento protege o
# entregavel de citar o proprio processo, e existe so onde os artefatos de planejamento
# saem do controle de versao. Esta protege o repositorio de receber credencial, e vale
# em qualquer repositorio — inclusive num que versione o proprio metodo. Juntar as duas
# amarraria o segundo interruptor ao primeiro, e desligar o vazamento apagaria o segredo
# junto, em silencio.
#
# Por que uma ferramenta externa e nao mais um `grep`. O revisor de modelo tem um ponto
# cego conhecido: a chave literal de alta entropia que nao casa padrao semantico nenhum.
# Regex mais entropia acerta isso sem errar, e e barato. A leitura do modelo roda por cima
# e pega o complementar — o segredo montado em pedacos, que a entropia nao casa. As duas
# camadas nao se substituem.
#
# Dependencia de AMBIENTE, nao artefato do harness. O instalador copia artefato; nao
# instala binario na maquina de ninguem. Por isso a ausencia e tratada aqui, em tempo de
# execucao, e nao pressuposta pela instalacao.

# gitleaks_pending_path <here> — caminho do marcador efemero, irmao de .review-pending.
gitleaks_pending_path() {
  printf '%s/.gitleaks-pending\n' "$1"
}

# gitleaks_disponivel — 0 se o binario esta no caminho de busca.
gitleaks_disponivel() { command -v gitleaks >/dev/null 2>&1; }

# _gitleaks_instrucao — imprime como instalar, por sistema. Uma mensagem que diz "faltou"
# sem dizer o que fazer transfere ao consumidor um trabalho de busca que cabe aqui.
_gitleaks_instrucao() {
  cat <<'EOF'
  macOS ........ brew install gitleaks
  Linux ........ veja o pacote da distribuicao, ou baixe o binario da pagina de releases
  Windows ...... winget install gitleaks   (ou scoop install gitleaks)
  qualquer um .. https://github.com/gitleaks/gitleaks/releases
EOF
}

# gitleaks_gate <repo_root> <here> — varre o indice preparado e decide o turno.
# Retorna 0 = liberado (indice limpo), nao-zero = reter (segredo achado, ou binario
# ausente). Escreve o achado em .gitleaks-pending; remove o marcador quando limpo.
#
# Fail-closed na ausencia do binario, ao contrario da auditoria sob demanda, que degrada
# para so o julgamento do modelo e avisa alto. A assimetria e deliberada e vem de quem le
# o aviso: na auditoria ha um humano na frente do relatorio, que ve o furo e decide; aqui
# quem segue e um laco que commita sozinho, e nao ha quem leia. Um aviso ignorado num
# caminho automatico e o mesmo que nao verificar — e o commit ja foi.
gitleaks_gate() {
  local repo_root="$1" here="$2"
  local pending; pending="$(gitleaks_pending_path "$here")"

  # Sempre reescreve do zero, como o marcador da revisao: o arquivo reflete a ULTIMA
  # rodada. Achado velho de uma tarefa ja saneada mandaria o proximo turno corrigir o que
  # nao existe mais.
  rm -f "$pending"

  [ "${PERFIL_GITLEAKS:-1}" = "1" ] || return 0

  if ! gitleaks_disponivel; then
    {
      echo "# Segredo no indice — verificacao nao executada"
      echo
      echo "O portao exige gitleaks e o binario nao esta no caminho de busca, entao o indice"
      echo "seguiu sem a varredura deterministica de segredo. O turno fica retido: num laco"
      echo "que commita sozinho, seguir sem esta camada e commitar credencial sem ninguem"
      echo "olhando."
      echo
      echo "Isto NAO se resolve editando codigo — e dependencia de ambiente, e a correcao e"
      echo "instalar o binario na maquina:"
      echo
      _gitleaks_instrucao
      echo
      echo "Se este repositorio realmente nao deve exigir a varredura, a decisao e humana e"
      echo "se escreve no perfil, com a razao: PERFIL_GITLEAKS=0."
    } > "$pending"
    echo "gitleaks: binario ausente no caminho de busca — turno retido (o portao exige)." >&2
    _gitleaks_instrucao >&2
    echo "gitleaks: veja .gitleaks-pending; nao e correcao de codigo." >&2
    return 1
  fi

  # A varredura e do que esta preparado agora, e nao do repositorio inteiro. O gate corre
  # a cada turno e o que ele decide e este commit: varrer o historico faria uma violacao
  # antiga reprovar todo turno de toda tarefa, sem que o turno tenha como sanea-la.
  # Historico sujo e trabalho de uma tarefa propria, e da auditoria sob demanda.
  # `-v` é o que faz o relatório trazer arquivo, linha e regra. Sem ele a ferramenta imprime
  # apenas a contagem — "leaks found: 1" —, e o marcador nasceria sem o endereço do achado,
  # que é justamente o que o próximo turno precisa para corrigir a linha certa em vez de só
  # saber que falhou.
  #
  # `--redact` troca o valor casado por REDACTED, preservando arquivo, linha e regra. O
  # marcador é lido para dentro do contexto do agente, e sem isto a camada que existe para
  # impedir credencial de vazar entregaria a credencial em claro ao processo seguinte — o
  # mesmo motivo pelo qual esta varredura roda antes da revisão. O endereço basta: o valor
  # o turno lê do próprio arquivo.
  local out st
  out="$(cd "$repo_root" && gitleaks git --staged . -v --redact 2>&1)"
  st=$?

  # 0 = limpo, 1 = achou. Qualquer outro status e a ferramenta falhando (configuracao
  # invalida, repositorio ilegivel), e nao um veredito sobre o indice. Tratar essa falha
  # como "limpo" seria o modo silencioso de perder a camada inteira; ela retem o turno
  # tambem, mas dizendo que quem falhou foi a ferramenta.
  if [ "$st" -eq 0 ]; then
    rm -f "$pending"
    echo "gitleaks: indice limpo." >&2
    return 0
  fi

  {
    if [ "$st" -eq 1 ]; then
      echo "# Segredo no indice — transitorio"
      echo
      echo "gitleaks achou o que esta abaixo no que voce preparou para commit. O turno fica"
      echo "retido ate o indice sair limpo."
      echo
      echo "Correcao: tire o valor do arquivo e ponha-o fora do controle de versao — variavel"
      echo "de ambiente, cofre, arquivo ignorado. Nao basta trocar o valor por outro literal,"
      echo "e nao vale mascarar o padrao para a ferramenta parar de acusar: o que se corrige e"
      echo "o segredo estar no repositorio, nao o alarme."
      echo
      echo "Se o valor acusado for de teste e nao um segredo real, quem dispensa falso positivo"
      echo "e o humano, no arquivo de configuracao da propria ferramenta — nunca o turno."
    else
      echo "# gitleaks falhou — verificacao nao concluida"
      echo
      echo "A ferramenta saiu com status $st, que nao e veredito sobre o indice: ela nao"
      echo "chegou a decidir. O turno fica retido porque seguir seria seguir sem a camada."
    fi
    echo
    echo '```'
    printf '%s\n' "$out"
    echo '```'
  } > "$pending"

  if [ "$st" -eq 1 ]; then
    echo "gitleaks: segredo no indice preparado — turno retido." >&2
  else
    echo "gitleaks: a ferramenta falhou (status $st) — turno retido sem veredito." >&2
  fi
  printf '%s\n' "$out" >&2
  echo "gitleaks: veja .gitleaks-pending para os achados." >&2
  return 1
}
