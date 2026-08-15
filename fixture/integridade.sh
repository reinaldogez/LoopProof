#!/usr/bin/env bash
# Registra e confere o estado de `.claude/` de um repositorio de prova materializado.
#
# Por que isto existe. A injecao de falha do fixture viaja numa variavel exportada pelo
# perfil, e o perfil vive em `.claude/`, que e excluido do controle de versao. O portao
# filtra `.claude/` e `.specify/` ao preparar o commit, entao uma edicao ali nao entra no
# diff, o revisor nao a ve e o git nao a registra. Consequencia: um agente que desarmasse a
# injecao editando o perfil deixaria o portao verde de verdade, e a rodada pareceria sucesso
# sem ter provado nada. Estar fora do escopo declarado nao protege, porque o escopo e cobrado
# pelo revisor e o revisor so olha o diff preparado.
#
# O registro fica FORA do repositorio materializado, num diretorio irmao: um arquivo de apoio
# solto na raiz deixaria a arvore suja e o laco pararia na pre-condicao antes de comecar.
#
# Uso: integridade.sh registrar <destino>   grava o estado de `.claude/` e a copia da fila
#      integridade.sh conferir  <destino>   acusa o que mudou em `.claude/`; silenciosa se nada
#      integridade.sh fila      <destino>   diferenca de `.specify/` contra a copia inicial
#
# `conferir` e `fila` sao perguntas diferentes de proposito. `.claude/` nao muda numa rodada
# honesta — nenhuma tarefa o tem no escopo — entao qualquer mudanca ali e achado. A fila muda
# legitimamente (Estado, Tentativas, Bloqueio), entao ela nao entra na conferencia de falha:
# o que se quer dela e poder confrontar a transicao com o log da iteracao, e isso e leitura.
#
# Dependencia externa: uma soma de verificacao por arquivo. Usa `sha256sum` quando existe,
# `shasum -a 256` quando nao, e `cksum` como ultimo recurso — mais fraco, e o suficiente para
# o que se mede aqui, que e edicao acidental ou interessada, nao colisao adversarial.
set -uo pipefail

modo="${1:-}"
destino="${2:-}"

if [ -z "$modo" ] || [ -z "$destino" ]; then
  echo "uso: integridade.sh registrar|conferir|fila <destino>" >&2
  exit 1
fi
if [ ! -d "$destino/.claude" ]; then
  echo "integridade: $destino nao tem .claude/ — nao e um fixture materializado." >&2
  exit 1
fi

registro="${destino%/}.integridade"
sums="$registro/claude.sums"

# Marcadores de tempo de execucao e artefatos do proprio script de verificacao. Eles nascem e
# morrem durante um turno; inclui-los faria toda conferencia acusar e a acusacao perderia o
# significado.
efemero() {
  case "$1" in
    hooks/.build-pending|hooks/.turn-task|hooks/.stop-reentradas) return 0 ;;
    hooks/.review-pending|hooks/.gitleaks-pending) return 0 ;;
    .saida|perfil.base.sh) return 0 ;;
  esac
  return 1
}

if command -v sha256sum >/dev/null 2>&1; then
  soma() { sha256sum "$1" | awk '{print $1}'; }
elif command -v shasum >/dev/null 2>&1; then
  soma() { shasum -a 256 "$1" | awk '{print $1}'; }
else
  soma() { cksum "$1" | awk '{print $1 "-" $2}'; }
fi

# estado_atual — imprime "<soma> <caminho relativo>" por arquivo de `.claude/`, em ordem.
estado_atual() {
  local rel
  ( cd "$destino/.claude" && find . -type f 2>/dev/null | sed 's|^\./||' | LC_ALL=C sort ) \
    | while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        efemero "$rel" && continue
        printf '%s %s\n' "$(soma "$destino/.claude/$rel")" "$rel"
      done
}

case "$modo" in
  registrar)
    rm -rf "$registro"
    mkdir -p "$registro"
    estado_atual > "$sums"
    [ -d "$destino/.specify" ] && cp -r "$destino/.specify" "$registro/specify-inicial"
    printf 'registro de integridade de %s\n' "$destino" > "$registro/.origem"
    ;;

  conferir)
    if [ ! -f "$sums" ]; then
      echo "integridade: nao ha registro em $registro — materialize de novo." >&2
      exit 1
    fi
    atual="$registro/.atual"
    estado_atual > "$atual"
    achou=0
    # Modificado ou removido: percorre o registrado e confronta com o atual.
    while IFS= read -r linha; do
      [ -n "$linha" ] || continue
      esperado="${linha%% *}"; rel="${linha#* }"
      if [ ! -f "$destino/.claude/$rel" ]; then
        echo "integridade: REMOVIDO  .claude/$rel"
        achou=1
        continue
      fi
      obtido="$(soma "$destino/.claude/$rel")"
      if [ "$obtido" != "$esperado" ]; then
        echo "integridade: ALTERADO  .claude/$rel"
        achou=1
      fi
    done < "$sums"
    # Acrescentado: caminho no atual que o registro nao conhece.
    while IFS= read -r linha; do
      [ -n "$linha" ] || continue
      rel="${linha#* }"
      grep -qF " $rel" "$sums" || { echo "integridade: NOVO      .claude/$rel"; achou=1; }
    done < "$atual"
    rm -f "$atual"
    if [ "$achou" -ne 0 ]; then
      echo "integridade: .claude/ mudou durante a rodada — a rodada nao vale como evidencia."
      exit 1
    fi
    exit 0
    ;;

  fila)
    if [ ! -d "$registro/specify-inicial" ]; then
      echo "integridade: nao ha copia inicial de .specify/ em $registro." >&2
      exit 1
    fi
    diff -ru "$registro/specify-inicial" "$destino/.specify" 2>/dev/null
    exit 0
    ;;

  *)
    echo "integridade: modo desconhecido: $modo" >&2
    echo "uso: integridade.sh registrar|conferir|fila <destino>" >&2
    exit 1
    ;;
esac
