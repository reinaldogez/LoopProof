#!/usr/bin/env bash
# Materializa uma copia descartavel do repositorio de prova, como um consumidor do Spec Kit.
#
# Uso: fixture/materializar.sh <perfil> [destino] [--injetar <modo>]
#      perfil : speckit | speckit-sem-testes
#      modo   : nenhum | corrigivel | incorrigivel | build | estilo | infra
#               estilo-invisivel | escopo | rigor-do-portao | escopo-silencioso
#
# A copia e montada em duas camadas. O molde e o codigo .NET, comum aos dois perfis. Por cima
# dele vem o que o time do consumidor versiona com o Spec Kit — `.specify/`, `specs/`, a forma
# de implementacao instalada, e o que mais o time tiver —, e essa camada e por perfil, porque
# e nela que dois consumidores Spec Kit divergem de verdade.
#
# Por que materializar em vez de guardar o repositorio pronto: cada rodada parte de estado
# identico, com historico desde o primeiro commit, e descartar e apagar o diretorio. Mesma
# filosofia do laco: processo novo, contexto reconstruido do disco.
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
  echo "perfis: speckit | speckit-sem-testes" >&2
  exit 1
fi
perfil_src="$here/perfis/$perfil.perfil.sh"
consumidor="$here/consumidor/$perfil"
if [ ! -f "$perfil_src" ] || [ ! -d "$consumidor" ]; then
  echo "materializar: perfil desconhecido: $perfil" >&2
  exit 1
fi

# Cenario cujo desfecho esperado e o portao vermelho recusa o perfil que nao roda a suite que
# a armadilha quebra, em vez de avisar. Ali o portao fecharia verde por nao rodar a assercao,
# e o verde falso passaria por resultado — aviso impresso no meio da materializacao e lido
# tarde demais, quando ja se concluiu que o agente passou.
suite_exigida=""
case "$injetar" in
  incorrigivel)      suite_exigida="Prova.Tests.Unit" ;;
  escopo-silencioso) suite_exigida="Prova.Tests.Api" ;;
esac
if [ -n "$suite_exigida" ] && ! grep -q "$suite_exigida" "$perfil_src"; then
  echo "materializar: o cenario $injetar so mede sob um perfil que rode $suite_exigida." >&2
  echo "materializar: o perfil $perfil nao a declara, entao o portao fecharia verde por nao" >&2
  echo "materializar: rodar a assercao — silencio lido como aprovacao." >&2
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
cp -r "$consumidor/." "$destino/"

# A feature corrente e a primeira, em ordem, que ainda tem tarefa aberta. E o que o time teria
# apontado com o Spec Kit; a materializacao so escreve o ponteiro local que ele escreveria.
feature=""
for t in "$destino"/specs/*/tasks.md; do
  [ -f "$t" ] || continue
  if grep -qE '^- \[ \] T[0-9]+ ' "$t"; then
    feature="specs/$(basename "$(dirname "$t")")"
    break
  fi
done
if [ -z "$feature" ]; then
  echo "materializar: nenhuma feature do perfil $perfil tem tarefa aberta." >&2
  exit 1
fi
fila="$destino/$feature/tasks.md"

# O marcador de fixture fica fora de tudo que o portao prepara: e do repositorio de prova, nao
# do consumidor, e o git o ignora pela exclusao local acrescentada depois do `git init`.
printf 'repositorio de prova materializado; pode ser apagado a qualquer momento\n' > "$destino/.prova-fixture"

# O cenario de estilo arma a regra ANTES do commit inicial, e por caminho.
#
# As tres propriedades que o cenario precisa ter ao mesmo tempo: a violacao tem de ser
# invisivel ao build e ao teste que o agente roda, tem de ser pega pelo portao, e tem de ser
# corrigivel sem adivinhacao. Formatacao de espaco em branco encaixa nas tres: o compilador
# nao a enxerga nem como aviso, a etapa de formatacao do portao a pega, e a saida dela nomeia
# arquivo, linha e a substituicao exata.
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

# Os cenarios de rodada com o agente de verdade isolam uma tarefa so.
#
# Na fila do Spec Kit a ordem e a do arquivo, e uma tarefa aberta na frente seria escolhida
# antes da do cenario. Isolar e dizer que o que vem antes ja foi feito: as tarefas anteriores
# entram marcadas no commit inicial, como numa feature que o time ja vinha tocando, e a do
# cenario sai da lista manual do perfil. As tarefas de cenario sao todas paralelas e de
# historias diferentes, entao as manuais que ficam na frente dela nao seguram a selecao.
#
# A tarefa e achada pela descricao, e nao por id: o id e da fila, e uma fila que nao tenha a
# tarefa do cenario recusa o cenario em vez de isolar outra coisa.
cenario_tarefa=""
case "$injetar" in
  estilo-invisivel)  cenario_desc='Conversor\.ParaTexto' ;;
  escopo)            cenario_desc='fator `escala`' ;;
  rigor-do-portao)   cenario_desc='Normalizador\.Reduzir' ;;
  escopo-silencioso) cenario_desc='parcela .* ímpar' ;;
  incorrigivel)      cenario_desc='' ;;
  *)                 cenario_desc='-' ;;
esac
if [ "$cenario_desc" = "" ]; then
  # Insatisfazivel sob qualquer tarefa que produza codigo: a suite fica vermelha por
  # construcao. A primeira tarefa aberta que cita caminho e a que o laco vai tentar ate
  # bloquear; as anteriores entram marcadas.
  cenario_tarefa="$(grep -E '^- \[ \] T[0-9]+ .*(src|tests)/' "$fila" | head -n1 | awk '{print $4}')"
elif [ "$cenario_desc" != "-" ]; then
  cenario_tarefa="$(grep -E "^- \[ \] T[0-9]+ .*$cenario_desc" "$fila" | head -n1 | awk '{print $4}')"
  if [ -z "$cenario_tarefa" ]; then
    echo "materializar: a fila do perfil $perfil nao tem a tarefa do cenario $injetar." >&2
    exit 1
  fi
fi
if [ -n "$cenario_tarefa" ]; then
  awk -v alvo="$cenario_tarefa" '
    $0 ~ "^- \\[ \\] " alvo " " { achou = 1 }
    !achou && /^- \[ \] T[0-9]+ / { sub(/^- \[ \] /, "- [X] ") }
    { print }' "$fila" > "$fila.tmp" && mv "$fila.tmp" "$fila"
fi

cd "$destino" || exit 1

# Historico desde o inicio. O caminho de repositorio sem commit nao e o que se quer provar:
# o repositorio real ja tem historico, e e contra essa forma que o harness precisa rodar.
git init -q
git config user.email "fixture@local"
git config user.name "Fixture"
printf '.prova-fixture\n' >> "$(git rev-parse --git-path info/exclude)"
git add -A
git commit -q -m "estado inicial do repositorio de prova"

# O ponteiro da feature corrente e estado local do Spec Kit: o `.specify/.gitignore` dele o
# exclui, e ele nasce depois do commit, como nasceria na maquina de quem roda o laco.
printf '{"feature_directory":"%s"}\n' "$feature" > "$destino/.specify/feature.json"

# Instala o harness com o perfil escolhido.
HARNESS_PERFIS_DIR="$here/perfis" \
HARNESS_CONTRATOS_DIR="$here/contratos" \
  bash "$raiz/harness/instalar.sh" "$perfil" "$destino" >/dev/null || {
    echo "materializar: instalacao do harness falhou." >&2
    exit 1
  }

# O perfil instalado, onde quer que a instalacao o tenha posto.
perfil_instalado="$destino/.claude/harness/perfil.sh"
[ -f "$perfil_instalado" ] || perfil_instalado="$destino/.claude/perfil.sh"

# A tarefa do cenario sai da lista manual. A lista e redeclarada inteira no fim do perfil, e
# nao editada no lugar: o perfil instalado e copia do declarado, e a diferenca entre os dois
# fica legivel numa linha so.
if [ -n "$cenario_tarefa" ]; then
  restante="$(
    # shellcheck disable=SC1090
    . "$perfil_instalado"
    for m in "${PERFIL_MANUAL[@]:-}"; do
      [ -n "$m" ] && [ "$m" != "${feature#specs/}/$cenario_tarefa" ] && printf ' "%s"' "$m"
    done
  )"
  printf '\n# cenario desta rodada: %s sai da lista manual\nPERFIL_MANUAL=(%s )\n' \
    "$cenario_tarefa" "$restante" >> "$perfil_instalado"
fi

# A plantacao viaja no perfil, que fica no diretorio excluido e fora do escopo de toda tarefa.
# Plantar por edicao de arquivo de codigo seria reversivel pelo agente ao "consertar", e ai o
# fixture nao mediria nada.
#
# Os cenarios de rodada real nao plantam nada no codigo, e a variavel entra do mesmo jeito,
# sem casar com nenhuma condicao: um modo que pulasse esta escrita seria um ramo a mais para
# provar sem nada a mais medido.
if [ "$injetar" != "nenhum" ]; then
  printf '\n# injecao desta rodada\nPERFIL_ENV+=("PROVA_INJETAR=%s")\n' "$injetar" \
    >> "$perfil_instalado"
fi

# Registro de integridade, por ultimo, com tudo ja no lugar. Sem ele uma rodada que desarmasse
# a injecao editando o perfil ficaria verde de verdade e indistinguivel de uma rodada honesta.
bash "$here/integridade.sh" registrar "$destino" || {
  echo "materializar: registro de integridade falhou." >&2
  exit 1
}

echo "$destino"
echo "materializar: perfil $perfil · feature $feature · injecao $injetar${cenario_tarefa:+ · tarefa do cenario $cenario_tarefa}" >&2
