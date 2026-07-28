#!/usr/bin/env bash
# Materializa uma copia descartavel do repositorio de prova.
#
# Uso: fixture/materializar.sh <perfil> [destino] [--injetar <modo>]
#      perfil : catalog | fn
#      modo   : nenhum | corrigivel | incorrigivel | build | estilo | infra
#
# Por que materializar em vez de guardar o repositorio pronto e restaura-lo:
#
#  * A fila vive num diretorio excluido do controle de versao, logo ela nao e versionada,
#    logo desfazer alteracoes locais nao a restaura. Versiona-la reintroduziria, dentro do
#    fixture, o mesmo bloqueio de commit que o layout do toolkit tinha.
#  * O molde e guardado como arquivos comuns e versionados; cada rodada parte de estado
#    identico, e descartar e apagar o diretorio.
#
# Mesma filosofia do laco: processo novo, contexto reconstruido do disco.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
raiz="$(cd "$here/.." && pwd)"

perfil="${1:-}"
destino="${2:-}"
injetar="nenhum"

# terceiro e quarto argumentos, quando presentes, sao a injecao
if [ "${3:-}" = "--injetar" ]; then injetar="${4:-nenhum}"; fi
if [ "${2:-}" = "--injetar" ]; then injetar="${3:-nenhum}"; destino=""; fi

if [ -z "$perfil" ]; then
  echo "uso: materializar.sh <perfil> [destino] [--injetar <modo>]" >&2
  echo "perfis: catalog | fn" >&2
  exit 1
fi
if [ ! -f "$here/perfis/$perfil.perfil.sh" ]; then
  echo "materializar: perfil desconhecido: $perfil" >&2
  exit 1
fi

if [ -z "$destino" ]; then
  destino="${TMPDIR:-/tmp}/prova-$perfil-$(date +%Y%m%d-%H%M%S)"
fi

# Nunca materializar por cima de um diretorio que nao seja um fixture ja materializado.
if [ -e "$destino" ]; then
  if [ ! -f "$destino/.prova-fixture" ]; then
    echo "materializar: $destino existe e nao e um fixture — recusando sobrescrever." >&2
    exit 1
  fi
  rm -rf "$destino"
fi

mkdir -p "$destino"
cp -r "$here/molde/." "$destino/"
printf 'repositorio de prova materializado; pode ser apagado a qualquer momento\n' > "$destino/.prova-fixture"

cd "$destino" || exit 1

# Historico desde o inicio. O caminho de repositorio sem commit nao e o que se quer provar:
# o repositorio real ja tem historico, e e contra essa forma que o harness precisa rodar.
git init -q
git config user.email "fixture@local"
git config user.name "Fixture"
git add -A
git commit -q -m "estado inicial do repositorio de prova"

# Instala o harness com o perfil escolhido. Isto escreve `.claude/`, o contrato, o gancho
# nativo de pre-commit e as entradas de exclusao local.
HARNESS_PERFIS_DIR="$here/perfis" \
HARNESS_CONTRATOS_DIR="$here/contratos" \
  bash "$raiz/harness/instalar.sh" "$perfil" "$destino" >/dev/null || {
    echo "materializar: instalacao do harness falhou." >&2
    exit 1
  }

# A fila e a injecao entram depois da instalacao, no diretorio excluido.
mkdir -p "$destino/.specify"
cp "$here/fila/tarefas.md" "$destino/.specify/tarefas.md"
cat > "$destino/.specify/repo-facts.md" <<'EOF'
# Fatos verificados — repositório de prova

- `src/Prova.Nucleo/Injecao.cs` e `tests/Prova.Tests.Unit/InjecaoTests.cs` são o ponto de
  injeção de falha. O modo ativo chega por variável de ambiente exportada pelo perfil; os
  testes ficam inertes fora do modo que os arma.
- O repositório é descartável e é recriado do molde a cada rodada. Nada aqui merece ser
  preservado entre rodadas.
EOF

# A plantacao viaja no perfil, que fica no diretorio excluido e fora do escopo declarado de
# toda tarefa. Plantar por edicao de arquivo de codigo seria reversivel pelo agente ao
# "consertar", e ai o fixture nao mediria nada.
if [ "$injetar" != "nenhum" ]; then
  printf '\n# injecao desta rodada\nPERFIL_ENV+=("PROVA_INJETAR=%s")\n' "$injetar" \
    >> "$destino/.claude/perfil.sh"
fi

echo "$destino"
