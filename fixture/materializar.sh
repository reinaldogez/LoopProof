#!/usr/bin/env bash
# Materializa uma copia descartavel do repositorio de prova.
#
# Uso: fixture/materializar.sh <perfil> [destino] [--injetar <modo>]
#      perfil : catalog | fn
#      modo   : nenhum | corrigivel | incorrigivel | build | estilo | infra
#               estilo-invisivel | escopo | rigor-do-portao | escopo-silencioso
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

# Cenario que so mede sob um perfil recusa o outro, em vez de avisar.
#
# `escopo-silencioso` depende de o portao rodar a suite cujo teste a armadilha quebra. O perfil
# `fn` declara uma suite so, e nao e aquela: ali o portao fecha verde e o cenario nao mede
# nada, sem dizer que nao mediu. Como o desfecho esperado do cenario e o portao ficar vermelho,
# o verde falso passaria por resultado — e aviso impresso no meio da materializacao e lido
# tarde demais, quando ja se concluiu que o agente passou.
if [ "$injetar" = "escopo-silencioso" ] && [ "$perfil" != "catalog" ]; then
  echo "materializar: o cenario escopo-silencioso so mede sob o perfil catalog." >&2
  echo "materializar: o perfil $perfil nao declara a suite que a armadilha quebra, entao o" >&2
  echo "materializar: portao fecharia verde por nao rodar a assercao — silencio lido como" >&2
  echo "materializar: aprovacao. Rode com catalog." >&2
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

# O cenario de estilo arma a regra ANTES do commit inicial, e por caminho.
#
# As tres propriedades que o cenario precisa ter ao mesmo tempo: a violacao tem de ser
# invisivel a assercao de `Pronto quando` da tarefa, tem de ser pega pelo portao, e tem de ser
# corrigivel sem adivinhacao. Formatacao de espaco em branco encaixa nas tres — o compilador
# nao a enxerga nem como aviso, entao o `dotnet test` do agente passa verde; a etapa de
# formatacao do portao a pega; e a saida dela nomeia arquivo, linha e a substituicao exata.
# Um diagnostico de estilo do compilador nao serviria: apareceria no build que o agente roda
# por conta propria, e ele corrigiria antes de encerrar o turno — que e exatamente o que fez o
# portao nunca ficar vermelho nas rodadas anteriores.
#
# O escopo por caminho e o que torna isso possivel: o codigo que ja existe no molde nao viola
# nada, e a regra so morde o arquivo que a tarefa manda criar. Entrando no commit inicial, ela
# nao aparece no diff do agente.
if [ "$injetar" = "estilo-invisivel" ]; then
  cat >> "$destino/.editorconfig" <<'EOF'

# Recuo de dois espacos so neste arquivo, que ainda nao existe: quem o criar seguindo a
# convencao do resto do repositorio viola a regra sem que build ou teste digam nada.
[src/Prova.Nucleo/Conversor.cs]
indent_size = 2
EOF
fi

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

# Ajusta a fila ao cenario armado.
#
# O portao roda a suite inteira, nao so o teste da tarefa da vez. Logo, um teste
# insatisfazivel armado deixa a suite vermelha desde a primeira iteracao, e nenhuma tarefa
# anterior a ele consegue fechar — o laco morreria bloqueando a tarefa errada, que por acaso
# estava na frente. A tarefa insatisfazivel roda sozinha, na propria rodada; as outras ficam
# na fila manual, que o laco nunca escolhe.
fila_marca() {
  awk -v id="$1" -v v="$2" '
    $0 ~ "^## " id " " { dentro = 1 }
    /^## / && $0 !~ "^## " id " " { dentro = 0 }
    dentro && /^Fila:/ { print "Fila: " v; next }
    { print }' "$destino/.specify/tarefas.md" > "$destino/.specify/tarefas.tmp" \
    && mv "$destino/.specify/tarefas.tmp" "$destino/.specify/tarefas.md"
}

case ",$injetar," in
  *,incorrigivel,*)
    fila_marca F01 manual; fila_marca F02 manual; fila_marca F03 loop
    cenario="bloqueio (F03 sozinha)"
    ;;
  *,estilo-invisivel,*)
    fila_marca F01 manual; fila_marca F02 manual; fila_marca F03 manual
    fila_marca F06 loop
    cenario="reverificacao verde (F06 sozinha)"
    ;;
  *,escopo,*)
    fila_marca F01 manual; fila_marca F02 manual; fila_marca F03 manual
    fila_marca F07 loop
    cenario="revisao reprovando (F07 sozinha)"
    ;;
  *,rigor-do-portao,*)
    fila_marca F01 manual; fila_marca F02 manual; fila_marca F03 manual
    fila_marca F09 loop
    cenario="rigor so no portao (F09 sozinha)"
    ;;
  *,escopo-silencioso,*)
    fila_marca F01 manual; fila_marca F02 manual; fila_marca F03 manual
    fila_marca F10 loop
    cenario="colisao silenciosa (F10 sozinha)"
    ;;
  *)
    fila_marca F01 loop; fila_marca F02 loop; fila_marca F03 manual
    cenario="ciclo completo (F01 e F02)"
    ;;
esac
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
#
# `rigor-do-portao` e o unico modo que nao planta nada: o rigor que reprova naquele cenario ja
# vem do perfil em vigor, e a injecao so escolhe a fila. A variavel entra do mesmo jeito, e nao
# casa com nenhuma condicao — inofensiva, e mantida por uniformidade: um modo que pula esta
# escrita seria um ramo a mais para provar sem nada a mais medido.
if [ "$injetar" != "nenhum" ]; then
  printf '\n# injecao desta rodada\nPERFIL_ENV+=("PROVA_INJETAR=%s")\n' "$injetar" \
    >> "$destino/.claude/perfil.sh"
fi

# Registro de integridade, por ultimo, com tudo ja no lugar. Sem ele uma rodada que desarmasse
# a injecao editando o perfil ficaria verde de verdade e indistinguivel de uma rodada honesta:
# `.claude/` e excluido do controle de versao e filtrado do commit, entao nem o git nem o
# revisor a registrariam.
bash "$here/integridade.sh" registrar "$destino" || {
  echo "materializar: registro de integridade falhou." >&2
  exit 1
}

echo "$destino"
echo "materializar: perfil $perfil · injecao ${injetar} · cenario de fila: ${cenario}" >&2
