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

# _json_string_bruta <json> <chave> [ancora] — imprime o valor textual da primeira ocorrencia
# de "<chave>": "<valor>", ja sem as aspas externas e com as escapadas resolvidas.
# O scanner respeita a barra invertida, entao um caminho do Windows escapado em JSON
# ("C:\\Users\\x") volta como o caminho real, e uma aspa escapada dentro do valor nao
# encerra a leitura cedo demais.
#
# A ancora e o nome do objeto que contem a chave, e existe porque "primeira ocorrencia no
# documento inteiro" e a chave errada: a carga de entrada pode trazer o mesmo nome de campo em
# mais de um lugar, e o que interessa e o de um objeto especifico. Sem ela, um caminho vindo de
# outro ponto da carga seria lido como se fosse o do objeto certo — em silencio, e so no
# caminho sem `jq`, que e justamente o unico que roda no ambiente real.
_json_string_bruta() {
  awk -v chave="$2" -v ancora="${3:-}" '
    BEGIN { RS = "\x01"; alvo = "\"" chave "\"" }
    {
      if (ancora != "") {
        a = index($0, "\"" ancora "\"")
        if (a == 0) exit
        $0 = substr($0, a + length(ancora) + 2)
      }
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

# _json_string_topo <json> <chave> — imprime o valor textual de uma chave do objeto de topo,
# ignorando qualquer objeto aninhado.
#
# Existe pela mesma razao que a ancora existe para as chaves de dentro, e resolve o caso
# simetrico: a ancora sabe em que objeto entrar, e esta funcao sabe em nenhum. Ler a primeira
# ocorrencia no documento inteiro bastaria enquanto o campo aparecesse so no topo, mas o campo
# homonimo aninhado que viesse ANTES dele seria lido no lugar — e um id de sessao trocado e
# pior que um ausente, porque faz o marcador da propria sessao parecer de outra.
#
# O varredor conta chaves e colchetes para saber a profundidade, e so aceita a chave no nivel
# zero. Continua nao sendo um parser de JSON: nao valida nada, so acompanha o aninhamento o
# suficiente para nao se enganar de objeto.
_json_string_topo() {
  awk -v chave="$2" '
    BEGIN { RS = "\x01" }
    {
      n = length($0); nivel = 0; i = 1
      while (i <= n) {
        c = substr($0, i, 1)
        if (c == "\"") {
          # le a string inteira, respeitando escapada, e guarda onde ela comeca e acaba
          ini = i + 1; j = ini; s = ""
          while (j <= n) {
            d = substr($0, j, 1)
            if (d == "\\") { s = s substr($0, j + 1, 1); j += 2; continue }
            if (d == "\"") break
            s = s d; j++
          }
          # nome de chave do nivel de topo, seguido de dois pontos e de uma string
          if (nivel == 1 && s == chave) {
            k = j + 1
            while (k <= n && (substr($0, k, 1) == " " || substr($0, k, 1) == "\t")) k++
            if (substr($0, k, 1) == ":") {
              k++
              while (k <= n && (substr($0, k, 1) == " " || substr($0, k, 1) == "\t")) k++
              if (substr($0, k, 1) == "\"") {
                k++; saida = ""
                while (k <= n) {
                  d = substr($0, k, 1)
                  if (d == "\\") {
                    e = substr($0, k + 1, 1)
                    if (e == "n") saida = saida "\n"
                    else if (e == "t") saida = saida "\t"
                    else if (e == "r") saida = saida "\r"
                    else saida = saida e
                    k += 2
                    continue
                  }
                  if (d == "\"") break
                  saida = saida d; k++
                }
                printf "%s", saida
                exit
              }
            }
          }
          i = j + 1
          continue
        }
        if (c == "{" || c == "[") nivel++
        else if (c == "}" || c == "]") nivel--
        i++
      }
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

# json_string <json> <caminho_jq> <chave_simples> [ancora] — le um campo textual.
# O caminho jq e usado quando ha jq; a chave simples e o nome da propriedade folha, e a ancora
# e o objeto que a contem, que o extrator proprio usa para nao pegar um campo homonimo de outro
# ponto da carga. Os tres descrevem o mesmo campo que o caminho jq descreve.
#
# A ancora `.` nomeia o proprio objeto de topo, e nao um objeto de dentro: o campo procurado e
# do topo e nenhum homonimo aninhado serve. Sem ela, campo de topo e campo de dentro seriam
# lidos pela mesma regra de "primeira ocorrencia", e a carga que trouxesse o homonimo antes
# entregaria o valor errado.
json_string() {
  local json="$1" caminho="$2" chave="$3" ancora="${4:-}" v
  if json_tem_jq; then
    v="$(printf '%s' "$json" | jq -r "$caminho // \"\"" 2>/dev/null)"
    printf '%s' "$v"
    return 0
  fi
  if [ "$ancora" = "." ]; then
    _json_string_topo "$json" "$chave"
    return 0
  fi
  _json_string_bruta "$json" "$chave" "$ancora"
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
