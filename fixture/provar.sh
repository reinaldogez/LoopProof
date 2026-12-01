#!/usr/bin/env bash
# A prova inteira de um commit: o que esta preparado no indice, copiado para uma pasta nova, com
# o `pytest` do harness e os testes com Qt rodando ao mesmo tempo que a travessia dos dois
# perfis. Copiar o indice, e nao a arvore, e o que deixa seguir editando enquanto a prova roda:
# ela mede exatamente o que vai para o commit.
#
# Uso: fixture/provar.sh <pasta-nova>
#
# A pasta precisa nao existir. A travessia usa o destino padrao do `verificar.sh`, entao roda
# uma prova por vez. Leva uns dez minutos; e o nivel mais caro da prova, para o que todo cenario
# usa e para fechar uma etapa.
set -u

if [ $# -ne 1 ] || [ -z "$1" ]; then
  echo "uso: fixture/provar.sh <pasta-nova>" >&2
  exit 1
fi
raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
foto="$1"
if [ -e "$foto" ]; then
  echo "provar: ja existe: $foto" >&2
  exit 1
fi
if ! command -v uv >/dev/null 2>&1; then
  echo "provar: uv nao esta no caminho de busca." >&2
  exit 1
fi

git -C "$raiz" log -1 --oneline
git -C "$raiz" status --short
git -C "$raiz" checkout-index -a --prefix="$foto/"
foto="$(cd "$foto" && pwd)"
inicio=$(date +%s)
(
  cd "$foto/harness" || exit 1
  uv run --no-project --with pytest pytest -q tests 2>&1 | tail -1
  # Sem PySide6 a rodada acima pula os testes de tela; esta roda cada arquivo que os tem.
  # shellcheck disable=SC2046
  QT_QPA_PLATFORM=offscreen uv run --no-project --with pytest --with "PySide6>=6.8" \
    pytest -q $(grep -l PySide6 tests/test_*.py) 2>&1 | tail -1
  echo "pytest em $(( $(date +%s) - inicio )) s"
) > "$foto.pytest" 2>&1 &
testes=$!
(cd "$foto" && bash fixture/verificar.sh) > "$foto.verificar" 2>&1
echo "travessia em $(( $(date +%s) - inicio )) s"
wait "$testes"
cat "$foto.pytest"
grep -a "FALHA" -A1 "$foto.verificar" | head -40
tail -3 "$foto.verificar"
