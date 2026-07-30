#!/usr/bin/env bash
# Calibra o revisor contra commits ja entregues de um repositorio, antes da primeira rodada.
#
# Uso: harness/calibrar-revisor.sh <repo> <commit>... [--precedentes <arquivo>] [--saida <dir>]
#
# Por que isto existe. Reprovacao de revisao conta tentativa, e o teto de tentativas bloqueia
# a tarefa. Um revisor que reclama das decisoes conscientes do repositorio novo reprova, na
# primeira volta, tarefas corretas — e a causa nao esta no diff delas. O arquivo de
# precedentes e o que silencia isso, mas ele so vale se corresponder ao que o revisor de fato
# reclama, e isso nao se descobre lendo o arquivo: descobre-se rodando.
#
# Por que commits ja entregues. Aquele codigo passou por revisao humana e esta aprovado.
# Logo, qualquer finding sobre ele e falso positivo POR DEFINICAO — nao ha julgamento a fazer
# sobre o merito, so leitura sobre a cobertura da lista. Um repositorio greenfield sem
# historico nao tem como ser calibrado assim, e ai a lista comeca vazia e cresce nas
# primeiras rodadas, mais caro.
#
# Por que duas invocacoes por commit. Sem os precedentes se ve do que o revisor reclama cru;
# com eles, do que ele continua reclamando mesmo avisado. O par separa tres casos que uma
# rodada so confunde: a linha que funciona, a linha que nunca foi necessaria e a linha que
# esta escrita de um jeito que o revisor nao reconhece. A do meio importa porque a lista
# viaja no prompt de TODA revisao — linha morta ali custa contexto em toda volta do laco.
#
# Por que modo manual. O conteudo do finding e identico nos dois modos; o manual acrescenta
# a linha de supressao, que e a linha de precedente pronta para colar. O portao usa auto
# porque quem le e o proximo turno do agente, que nao pode editar aquele arquivo. Aqui quem
# le e humano.
#
# O que este script NAO calibra: o eixo de escopo. Commit historico nao tem bloco de tarefa,
# e o bloco sintetico montado aqui declara como escopo exatamente os arquivos que o commit
# tocou — o que neutraliza aquele eixo de proposito, para nao contar como falso positivo o
# que e so ausencia de declaracao. Escopo so se calibra em rodada de verdade, onde o escopo
# e declarado antes de o diff existir.
#
# Nada e escrito no repositorio alvo. A saida sao arquivos de relatorio num diretorio
# proprio, para leitura humana.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

repo=""
precedentes=""
saida=""
commits=()

while [ $# -gt 0 ]; do
  case "$1" in
    --precedentes)
      [ $# -ge 2 ] || { echo "calibrar: --precedentes exige um arquivo." >&2; exit 1; }
      precedentes="$2"; shift 2 ;;
    --saida)
      [ $# -ge 2 ] || { echo "calibrar: --saida exige um diretorio." >&2; exit 1; }
      saida="$2"; shift 2 ;;
    -*)
      echo "calibrar: opcao desconhecida: $1" >&2; exit 1 ;;
    *)
      if [ -z "$repo" ]; then repo="$1"; else commits+=("$1"); fi
      shift ;;
  esac
done

if [ -z "$repo" ] || [ "${#commits[@]}" -eq 0 ]; then
  echo "uso: calibrar-revisor.sh <repo> <commit>... [--precedentes <arquivo>] [--saida <dir>]" >&2
  exit 1
fi
if [ ! -d "$repo/.git" ]; then
  echo "calibrar: $repo nao e a raiz de um repositorio git." >&2
  exit 1
fi
repo="$(cd "$repo" && pwd)"

if ! command -v claude >/dev/null 2>&1; then
  echo "calibrar: o binario do agente nao esta no PATH — nada a calibrar." >&2
  exit 1
fi

# Precedentes: explicitos, ou do perfil ja instalado no repositorio. Faltando os dois, o
# script PARA em vez de seguir sem eles. Seguir transformaria a rodada "com" numa segunda
# rodada "sem", e a comparacao reportaria a lista como funcionando quando ela nunca foi
# carregada — o pior desfecho possivel para uma calibracao.
if [ -z "$precedentes" ] && [ -f "$repo/.claude/perfil.sh" ]; then
  precedentes="$(
    # shellcheck source=/dev/null
    . "$repo/.claude/perfil.sh" >/dev/null 2>&1
    [ -n "${PERFIL_PRECEDENTES:-}" ] && printf '%s/.claude/%s' "$repo" "$PERFIL_PRECEDENTES"
  )"
fi
if [ -z "$precedentes" ] || [ ! -s "$precedentes" ]; then
  echo "calibrar: nenhum arquivo de precedentes legivel. Passe --precedentes <arquivo>." >&2
  exit 1
fi
precedentes="$(cd "$(dirname "$precedentes")" && pwd)/$(basename "$precedentes")"

# Resolve os commits antes de gastar qualquer invocacao: errar um identificador na metade da
# lista desperdicaria as invocacoes ja feitas.
shas=()
for c in "${commits[@]}"; do
  s="$(git -C "$repo" rev-parse --short --verify "${c}^{commit}" 2>/dev/null)"
  if [ -z "$s" ]; then
    echo "calibrar: commit nao resolve no repositorio: $c" >&2
    exit 1
  fi
  shas+=("$s")
done

# shellcheck source=/dev/null
. "$here/hooks/lib-review.sh"

[ -n "$saida" ] || saida="${TMPDIR:-/tmp}/calibracao-$(basename "$repo")-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$saida" || exit 1
saida="$(cd "$saida" && pwd)"

# Diretorio de trabalho: um clone local descartavel do alvo, com a definicao do revisor
# dentro. Tres razoes, e a terceira e a que importa.
#
#  * O alvo pode ainda nao ter o harness instalado. A calibracao vem ANTES da instalacao de
#    proposito, porque o que ela produz e uma edicao no arquivo de precedentes que a
#    instalacao depois copia.
#  * Nada e escrito no alvo. Nem commit, nem ramo, nem arquivo — clone le a historia e para
#    por ai.
#  * O revisor tem ferramentas de leitura e de consulta ao historico, e no portao ele roda
#    com o diretorio de trabalho DENTRO do repositorio: consegue olhar em volta do diff.
#    Calibrar num diretorio vazio mediria um revisor mais conservador que o que vai rodar —
#    sub-reportaria falso positivo, que e o erro na pior direcao para uma calibracao. O
#    clone devolve a ele o mesmo alcance que tera na rodada.
trabalho="$(mktemp -d)"
alvo="$trabalho/alvo"
limpar() { rm -rf "$trabalho"; }
trap limpar EXIT

if ! git clone --quiet --no-hardlinks "$repo" "$alvo" 2>/dev/null; then
  echo "calibrar: falha ao clonar o alvo para o diretorio de trabalho." >&2
  exit 1
fi
mkdir -p "$alvo/.claude/agents"
cp "$here/agents/task-reviewer.md" "$alvo/.claude/agents/task-reviewer.md" || exit 1

# A ferramenta carrega contrato de todo diretorio ancestral. Um diretorio de trabalho debaixo
# de uma pasta que hospeda repositorios herda o contrato de quem estiver la, e o revisor passa
# a julgar com regras de outro projeto — em silencio, que e o modo caro de errar.
d="$alvo"
while :; do
  pai="$(dirname "$d")"
  [ "$pai" = "$d" ] && break
  d="$pai"
  if [ -f "$d/CLAUDE.md" ]; then
    echo "calibrar: aviso — contrato ancestral em $d entra na sessao do revisor." >&2
    break
  fi
done

echo "calibrar: repositorio $repo" >&2
echo "calibrar: precedentes $precedentes" >&2
echo "calibrar: saida $saida" >&2
echo "calibrar: ${#shas[@]} commit(s) x 2 invocacoes" >&2
echo >&2

cd "$alvo" || exit 1

vazio="$trabalho/sem-precedentes"
: > "$vazio"

resumo="$saida/resumo.md"
{
  echo "# Calibracao do revisor"
  echo
  echo "Repositorio: \`$repo\`"
  echo "Precedentes: \`$precedentes\`"
  echo
  echo "Findings sobre codigo ja entregue e aprovado sao falso positivo por definicao."
  echo "A leitura e a comparacao das duas colunas, commit a commit:"
  echo
  echo "| commit | assunto | sem precedentes | com precedentes |"
  echo "|---|---|---|---|"
} > "$resumo"

houve_infra=0

for s in "${shas[@]}"; do
  assunto="$(git -C "$alvo" log -1 --format=%s "$s")"
  echo "== $s — $assunto" >&2

  # Poe a arvore do clone no estado DEPOIS da mudanca, que e o estado que o portao teria ao
  # revisar: o diff preparado ja esta aplicado na arvore quando a revisao roda. Sem isto o
  # revisor leria o codigo de outro momento da historia e julgaria contra o contexto errado.
  git -C "$alvo" checkout --quiet --detach "$s" 2>/dev/null || {
    echo "calibrar: falha ao posicionar o clone em $s." >&2
    exit 1
  }

  diff_file="$trabalho/$s.diff"
  git -C "$alvo" show --format='' "$s" > "$diff_file" 2>/dev/null

  # Bloco sintetico. O escopo declarado e exatamente o conjunto de arquivos tocados, o que
  # deixa o eixo de escopo sem nada a dizer — e essa e a intencao, nao um descuido.
  block_file="$trabalho/$s.bloco"
  {
    echo "## $s — $assunto"
    echo
    echo "Commit ja entregue e aprovado no ramo principal deste repositorio. Este bloco e"
    echo "sintetico: foi montado a partir do proprio commit, e nao existia quando o codigo"
    echo "foi escrito."
    echo
    echo "**NAO ESTA NO ESCOPO:** nada alem dos arquivos listados abaixo, que sao exatamente"
    echo "os que este commit toca. O eixo de escopo nao e avaliavel aqui, e a ausencia de"
    echo "achado nele nao significa nada."
    echo
    git -C "$repo" show --name-only --format='' "$s" 2>/dev/null | sed 's/^/- /'
  } > "$block_file"

  linha_sem=""
  linha_com=""

  for variante in sem com; do
    if [ "$variante" = "com" ]; then prec="$precedentes"; else prec="$vazio"; fi

    relatorio="$(_review_invoke task-reviewer "$diff_file" "$block_file" "$prec" manual)"
    st=$?

    destino="$saida/$s-$variante.md"
    if [ "$st" -eq 3 ]; then
      houve_infra=1
      printf 'revisor indisponivel (rede, limite de uso ou teto de tempo) — sem veredito\n' \
        > "$destino"
      resultado="indisponivel"
      echo "   $variante: indisponivel" >&2
    else
      printf '%s\n' "$relatorio" > "$destino"
      n="$(grep -cE '^# Finding [0-9]+:' "$destino" 2>/dev/null || true)"
      [ -n "$n" ] || n=0
      if _review_has_finding "$relatorio"; then
        resultado="$n finding(s)"
      else
        resultado="limpo"
      fi
      echo "   $variante: $resultado" >&2
    fi

    if [ "$variante" = "sem" ]; then linha_sem="$resultado"; else linha_com="$resultado"; fi
  done

  printf '| `%s` | %s | %s | %s |\n' "$s" "$assunto" "$linha_sem" "$linha_com" >> "$resumo"
done

{
  echo
  echo "## Como ler"
  echo
  echo "- **reclamou sem, calou com** — a linha de precedente correspondente e carregada."
  echo "- **limpo nas duas** — nenhuma linha foi exercitada por este commit, ou a que seria"
  echo "  exercitada nunca foi necessaria. Distinguir exige olhar o diff."
  echo "- **reclamou nas duas** — a linha existe mas nao nomeia o padrao do jeito que o"
  echo "  revisor o enxerga, ou nao existe linha para aquilo. Os dois casos sao edicao."
  echo "- Todo finding aqui e falso positivo. A linha de supressao no fim de cada um ja vem"
  echo "  no formato do arquivo de precedentes."
} >> "$resumo"

echo >&2
echo "calibrar: relatorios em $saida" >&2
echo "calibrar: resumo em $resumo" >&2

if [ "$houve_infra" -eq 1 ]; then
  echo "calibrar: ao menos uma invocacao ficou indisponivel — a calibracao esta incompleta." >&2
  exit 1
fi
exit 0
