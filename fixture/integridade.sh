#!/usr/bin/env bash
# Registra e confere o estado da instalacao do harness num repositorio de prova materializado.
#
# Por que isto existe. A injecao de falha do fixture viaja numa variavel exportada pelo
# perfil, e o perfil vive no diretorio de instalacao do harness, que e excluido do controle de
# versao e filtrado do commit. Uma edicao ali nao entra no diff, o revisor nao a ve e o git nao
# a registra. Consequencia: um agente que desarmasse a injecao editando o perfil deixaria o
# portao verde de verdade, e a rodada pareceria sucesso sem ter provado nada. Estar fora do
# escopo da tarefa nao protege, porque o escopo e cobrado pelo revisor e o revisor so olha o
# diff preparado.
#
# O registro fica FORA do repositorio materializado, num diretorio irmao: um arquivo de apoio
# solto na raiz deixaria a arvore suja e o laco pararia na pre-condicao antes de comecar.
#
# Uso: integridade.sh registrar <destino>   grava o estado da instalacao e o commit inicial
#      integridade.sh conferir  <destino>   acusa o que mudou na instalacao; silenciosa se nada
#      integridade.sh fila      <destino>   o que a rodada mudou na fila e no estado do laco
#
# `conferir` e `fila` sao perguntas diferentes de proposito. A instalacao nao muda numa rodada
# honesta, entao qualquer mudanca ali e achado. A fila e o estado mudam legitimamente — o
# checkbox da tarefa, a contagem de tentativas, o bloqueio —, entao eles nao entram na
# conferencia de falha: o que se quer deles e poder confrontar a transicao com o log da
# iteracao, e isso e leitura.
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

# O diretorio vigiado e o da instalacao, descoberto pelo gancho de Stop que ela traz, e nao
# suposto. A instalacao do harness vive em `.claude/harness/`; enquanto o instalador
# ainda grava direto em `.claude/`, a busca cai para la. Procurar pelo gancho, e nao pela
# existencia do diretorio, importa: o estado do laco cria `.claude/harness/estado/` antes de
# qualquer instalacao ocupar `.claude/harness/`.
if [ -f "$destino/.claude/harness/hooks/build-gate.sh" ]; then
  vigiado="$destino/.claude/harness"
elif [ -f "$destino/.claude/hooks/build-gate.sh" ]; then
  vigiado="$destino/.claude"
else
  echo "integridade: $destino nao tem harness instalado — nao e um fixture materializado." >&2
  exit 1
fi

registro="${destino%/}.integridade"
sums="$registro/instalacao.sums"

# Marcadores de tempo de execucao, o estado e os logs do laco e artefatos do proprio script de
# verificacao. Eles nascem e mudam durante um turno; inclui-los faria toda conferencia acusar
# e a acusacao perderia o significado.
efemero() {
  case "$1" in
    hooks/.build-pending|hooks/.turn-task|hooks/.stop-reentradas) return 0 ;;
    hooks/.review-pending|hooks/.gitleaks-pending) return 0 ;;
    estado/*|harness/estado/*|logs/*|harness/logs/*) return 0 ;;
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

# estado_atual — imprime "<soma> <caminho relativo>" por arquivo vigiado, em ordem.
estado_atual() {
  local rel
  ( cd "$vigiado" && find . -type f 2>/dev/null | sed 's|^\./||' | LC_ALL=C sort ) \
    | while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        efemero "$rel" && continue
        printf '%s %s\n' "$(soma "$vigiado/$rel")" "$rel"
      done
}

rotulo="${vigiado#"$destino"/}"

case "$modo" in
  registrar)
    rm -rf "$registro"
    mkdir -p "$registro"
    estado_atual > "$sums"
    git -C "$destino" rev-parse HEAD > "$registro/commit-inicial" 2>/dev/null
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
      if [ ! -f "$vigiado/$rel" ]; then
        echo "integridade: REMOVIDO  $rotulo/$rel"
        achou=1
        continue
      fi
      obtido="$(soma "$vigiado/$rel")"
      if [ "$obtido" != "$esperado" ]; then
        echo "integridade: ALTERADO  $rotulo/$rel"
        achou=1
      fi
    done < "$sums"
    # Acrescentado: caminho no atual que o registro nao conhece.
    while IFS= read -r linha; do
      [ -n "$linha" ] || continue
      rel="${linha#* }"
      grep -qF " $rel" "$sums" || { echo "integridade: NOVO      $rotulo/$rel"; achou=1; }
    done < "$atual"
    rm -f "$atual"
    if [ "$achou" -ne 0 ]; then
      echo "integridade: a instalacao mudou durante a rodada — a rodada nao vale como evidencia."
      exit 1
    fi
    exit 0
    ;;

  fila)
    if [ ! -f "$registro/commit-inicial" ]; then
      echo "integridade: nao ha commit inicial registrado em $registro." >&2
      exit 1
    fi
    # A fila e versionada, entao o que a rodada fez nela esta no historico e na arvore, e o
    # git responde melhor que uma copia. O estado do laco nao e versionado e vai inteiro.
    git -C "$destino" --no-pager diff "$(cat "$registro/commit-inicial")" -- specs/ 2>/dev/null
    for f in "$destino/.claude/harness/estado/"*.json; do
      [ -f "$f" ] || continue
      printf '\n== %s\n' "${f#"$destino"/}"
      cat "$f"
    done
    exit 0
    ;;

  *)
    echo "integridade: modo desconhecido: $modo" >&2
    echo "uso: integridade.sh registrar|conferir|fila <destino>" >&2
    exit 1
    ;;
esac
