#!/usr/bin/env bash
# Classificacao do desfecho de uma iteracao do laco, e o registro que atravessa rodadas.
#
# Vive fora do laco porque tem prova propria: a travessia exercita estas funcoes com e sem
# `jq` para verificar que os dois caminhos concordam. Carregar o laco inteiro para alcanca-las
# exigiria um modo de execucao que so o teste usa, e modo que so o teste usa e acomodacao do
# metodo ao teste.

# desfecho_tem_jq — 0 se `jq` esta disponivel. A biblioteca faz a propria pergunta para nao
# depender de quem a carrega ter definido a dela.
desfecho_tem_jq() { command -v jq >/dev/null 2>&1; }

# Classificação do fim da iteração, quando HEAD não andou.
#
# A pergunta que o laço precisa responder não é qual falha de API aconteceu — é se a culpa foi
# da tarefa. Isso tem dois valores, e a lista de falhas de API tem muitos e cresce do lado de
# fora. Classificar por status numérico ou por texto de mensagem acoplaria o laço a strings de
# terceiro e mandaria todo tipo novo para o lado errado, silenciosamente.
#
# Por isso os dois discriminantes são estruturais. Nenhum lê status nem texto: um pergunta se
# houve evento de assistente, o outro se o próprio `result` se declarou erro. Um limite de
# gasto, uma sobrecarga e um tipo que ainda não existe caem todos do mesmo lado.
#
# O que não casar com nenhum dos dois continua indistinto de propósito. Chutar "a tarefa
# falhou" para o caso desconhecido é justamente o defeito que isto conserta.

# sessao_produziu_trabalho <jsonl> — 0 se houve ao menos um evento de assistente.
# Sem nenhum, a sessão nunca começou: não há trabalho na árvore para preservar.
sessao_produziu_trabalho() {
  if desfecho_tem_jq; then
    [ -n "$(jq -Rrs '
        split("\n")[] | fromjson? // empty
        | select(.type=="assistant") | "x"' "$1" 2>/dev/null | head -1)" ]
    return $?
  fi
  grep -q '"type":"assistant"' "$1" 2>/dev/null
}

# fim_foi_erro <jsonl> — 0 se o evento `result` se declarou erro.
#
# `subtype` não serve para isto: vale "success" mesmo quando a sessão morreu por erro de API,
# e é o único campo que a renderização do fim lê. Quem carrega o fato são `is_error` e
# `terminal_reason`.
fim_foi_erro() {
  if desfecho_tem_jq; then
    [ -n "$(jq -Rrs '
        split("\n")[] | fromjson? // empty
        | select(.type=="result")
        | select((.is_error == true) or (.terminal_reason? // "") != "")
        | "x"' "$1" 2>/dev/null | head -1)" ]
    return $?
  fi
  grep -q '"is_error":true\|"terminal_reason":"' "$1" 2>/dev/null
}

# detalhe_do_erro <jsonl> — campos do evento `result`, como vieram, para registro.
#
# Registrar não é classificar. A decisão acima é estrutural justamente para não depender
# destes valores; aqui eles são transcritos sem interpretação, porque é o que permite
# entender depois o que aconteceu e ajustar. Um status desconhecido é gravado igual — gravar
# não exige conhecer.
#
# O texto da mensagem é truncado e achatado numa linha só: o destino é um registro de uma
# linha por iteração, não um despejo do erro inteiro. O `.jsonl` bruto continua ao lado com
# tudo, enquanto o diretório de log durar.
detalhe_do_erro() {
  local status motivo err texto
  if desfecho_tem_jq; then
    status="$(jq -Rrs 'split("\n")[] | fromjson? // empty | select(.type=="result")
                       | .api_error_status? // empty' "$1" 2>/dev/null | head -1)"
    motivo="$(jq -Rrs 'split("\n")[] | fromjson? // empty | select(.type=="result")
                       | .terminal_reason? // empty' "$1" 2>/dev/null | head -1)"
    err="$(jq -Rrs 'split("\n")[] | fromjson? // empty | select(.type=="result")
                    | .error? // empty' "$1" 2>/dev/null | head -1)"
    texto="$(jq -Rrs 'split("\n")[] | fromjson? // empty | select(.type=="result")
                      | .result? // empty' "$1" 2>/dev/null | head -1)"
  else
    status="$(grep -o '"api_error_status":[0-9]*' "$1" 2>/dev/null | head -1 | sed 's/.*://')"
    motivo="$(grep -o '"terminal_reason":"[^"]*"' "$1" 2>/dev/null | head -1 | sed 's/.*:"//; s/"$//')"
    err="$(grep -o '"error":"[^"]*"' "$1" 2>/dev/null | head -1 | sed 's/.*:"//; s/"$//')"
    texto="$(grep -o '"result":"[^"]*"' "$1" 2>/dev/null | head -1 | sed 's/.*:"//; s/"$//')"
  fi
  texto="$(printf '%s' "$texto" | tr '\n\t' '  ' | cut -c1-200)"
  printf '%s\t%s\t%s\t%s' "${status:--}" "${err:--}" "${motivo:--}" "${texto:--}"
}

# registra_sessao <rotulo> <sid> <desfecho> <detalhe> — uma linha no registro que atravessa
# rodadas.
#
# O registro só recebia linha quando a iteração commitava, então ele conhecia apenas sucesso
# — e a iteração que morre, que é a que alguém vai querer analisar depois, sumia do histórico.
# O diretório de log tem o `.jsonl` completo, mas vive em diretório temporário e é o primeiro
# a ser apagado; foi assim que a evidência das duas rodadas que motivaram esta distinção se
# perdeu.
registra_sessao() {
  printf '%s  %s  %s  %s\n' "$1" "${2:--}" "$3" "$4" >> "$sessions"
}
