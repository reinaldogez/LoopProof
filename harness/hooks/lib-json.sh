#!/usr/bin/env bash
# Leitura dos poucos campos que os ganchos precisam do JSON de entrada.
#
# Por que isto existe. Os ganchos liam o JSON com `jq`, e `jq` nao vem instalado por padrao
# no ambiente de Git Bash no Windows nem em varias imagens minimas de Linux. Faltando o
# binario, a substituicao de comando devolve vazio e o gancho segue como se o campo nao
# existisse: o marcador de codigo nunca e gravado, o escopo fica sempre desconhecido, e a
# guarda de reentrancia nunca dispara. Nada disso falha alto — o harness simplesmente passa
# a decidir errado em silencio, que e exatamente a classe de defeito que ele deveria pegar.
#
# A saida e usar `jq` quando existir e cair num extrator proprio quando nao existir. O
# extrator so precisa dar conta de dois campos, ambos escalares e de forma previsivel:
# um booleano e um caminho de arquivo. Nao e um parser de JSON e nao pretende ser.

# json_tem_jq — 0 se `jq` esta disponivel.
json_tem_jq() { command -v jq >/dev/null 2>&1; }

# _json_string_bruta <json> <chave> — imprime o valor textual da primeira ocorrencia de
# "<chave>": "<valor>", ja sem as aspas externas e com as escapadas resolvidas.
# O scanner respeita a barra invertida, entao um caminho do Windows escapado em JSON
# ("C:\\Users\\x") volta como o caminho real, e uma aspa escapada dentro do valor nao
# encerra a leitura cedo demais.
_json_string_bruta() {
  awk -v chave="$2" '
    BEGIN { RS = "\x01"; alvo = "\"" chave "\"" }
    {
      n = index($0, alvo)
      if (n == 0) exit
      resto = substr($0, n + length(alvo))
      # pula espacos e os dois pontos
      i = 1
      while (i <= length(resto) && (substr(resto, i, 1) == " " || substr(resto, i, 1) == "\t")) i++
      if (substr(resto, i, 1) != ":") exit
      i++
      while (i <= length(resto) && (substr(resto, i, 1) == " " || substr(resto, i, 1) == "\t")) i++
      if (substr(resto, i, 1) != "\"") exit
      i++
      saida = ""
      while (i <= length(resto)) {
        c = substr(resto, i, 1)
        if (c == "\\") {
          d = substr(resto, i + 1, 1)
          if (d == "n") saida = saida "\n"
          else if (d == "t") saida = saida "\t"
          else if (d == "r") saida = saida "\r"
          else saida = saida d
          i += 2
          continue
        }
        if (c == "\"") break
        saida = saida c
        i++
      }
      printf "%s", saida
      exit
    }
  ' <<< "$1"
}

# _json_bool_bruto <json> <chave> — imprime true/false da primeira ocorrencia da chave.
# Ausencia imprime nada, e quem chama trata como false.
_json_bool_bruto() {
  printf '%s' "$1" \
    | grep -oE "\"$2\"[[:space:]]*:[[:space:]]*(true|false)" \
    | head -n1 \
    | grep -oE '(true|false)$' || true
}

# json_string <json> <caminho_jq> <chave_simples> — le um campo textual.
# O caminho jq e usado quando ha jq; a chave simples e o nome da propriedade folha, que o
# extrator proprio procura. Os dois descrevem o mesmo campo.
json_string() {
  local json="$1" caminho="$2" chave="$3" v
  if json_tem_jq; then
    v="$(printf '%s' "$json" | jq -r "$caminho // \"\"" 2>/dev/null)"
    printf '%s' "$v"
    return 0
  fi
  _json_string_bruta "$json" "$chave"
}

# json_bool <json> <caminho_jq> <chave_simples> — le um campo booleano; imprime true ou false.
json_bool() {
  local json="$1" caminho="$2" chave="$3" v
  if json_tem_jq; then
    v="$(printf '%s' "$json" | jq -r "$caminho // false" 2>/dev/null)"
    [ "$v" = "true" ] && printf 'true' || printf 'false'
    return 0
  fi
  v="$(_json_bool_bruto "$json" "$chave")"
  [ "$v" = "true" ] && printf 'true' || printf 'false'
}
