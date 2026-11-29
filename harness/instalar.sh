#!/usr/bin/env bash
# Instala o harness num repositorio consumidor.
#
# Uso: harness/instalar.sh <perfil> <caminho-do-repositorio>
#      harness/instalar.sh --listar
#
# O que a instalacao faz, e por que cada parte:
#   * copia os ganchos, o laco, o perfil e a configuracao de sessao para `<repo>/.claude/harness/`;
#   * copia os revisores para `<repo>/.claude/agents/`, que e onde o agente os acha pelo nome;
#   * monta o contrato do laco em `<repo>/.claude/harness/contrato.md`, juntando o contrato de
#     metodo, identico em todo repositorio, ao contrato daquele repositorio;
#   * instala o gancho nativo de pre-commit so quando o perfil liga a regra de nao-vazamento;
#   * exclui do controle de versao, localmente, exatamente os arquivos que gravou.
#
# O que ela nao faz e tao importante quanto: nao escreve no `CLAUDE.md` nem no
# `.claude/settings.json`. Os dois sao do time, versionados, e lidos por toda sessao aberta no
# repositorio. Contrato e ganchos chegam so as sessoes do laco, pela linha de comando que o
# `ralph.sh` monta; quem abre uma conversa no repositorio nao ganha portao no `Stop`.
#
# A exclusao e sempre local, nunca por arquivo de ignore rastreado: o time nao precisa saber
# que o laco existe, e um `.gitignore` alterado seria o harness no historico dele. E ela e
# por arquivo, e nao por diretorio: `.claude/` e `.specify/` guardam o que o time versiona —
# as skills e comandos do Spec Kit, a memoria do projeto —, e excluir o diretorio inteiro
# esconderia do `git status` o arquivo novo que alguem do time criasse ali.
#
# O criterio de aceite da portabilidade e que este script baste — instalar num repositorio
# novo sem editar nenhum `.sh` do harness. Se algum `.sh` precisar de edicao, o que forcou a
# edicao ainda e perfil disfarcado de metodo.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# De onde vem o perfil, o contrato do repositorio e os precedentes. O repositorio de prova
# tem os seus proprios, fora da arvore do harness, e apontar para eles por variavel evita
# misturar perfil de teste com perfil de repositorio real.
perfis_dir="${HARNESS_PERFIS_DIR:-$here/perfis}"
contratos_dir="${HARNESS_CONTRATOS_DIR:-$here/contratos}"

listar() {
  local p
  echo "Perfis disponiveis:"
  for p in "$perfis_dir"/*.perfil.sh; do
    [ -e "$p" ] || continue
    printf '  %s\n' "$(basename "$p" .perfil.sh)"
  done
}

if [ "${1:-}" = "--listar" ]; then listar; exit 0; fi

perfil="${1:-}"
destino="${2:-}"

if [ -z "$perfil" ] || [ -z "$destino" ]; then
  echo "uso: instalar.sh <perfil> <caminho-do-repositorio>" >&2
  listar >&2
  exit 1
fi

perfil_src="$perfis_dir/$perfil.perfil.sh"
contrato_src="$contratos_dir/contrato-$perfil.md"
precedentes_src="$perfis_dir/precedentes-$perfil.md"

if [ ! -f "$perfil_src" ]; then
  echo "instalar: perfil desconhecido: $perfil" >&2
  listar >&2
  exit 1
fi
if [ ! -f "$contrato_src" ]; then
  echo "instalar: falta o contrato do repositorio: $contrato_src" >&2
  exit 1
fi
if [ ! -d "$destino/.git" ]; then
  echo "instalar: $destino nao e a raiz de um repositorio git." >&2
  exit 1
fi

# Instalacao no lugar antigo, direto em `.claude/`: ela registrou o portao no
# `.claude/settings.json` e escreveu o contrato no `CLAUDE.md`, e instalar por cima deixaria o
# portao rodando duas vezes em cada sessao do laco e uma vez em toda conversa do time. Os
# arquivos dela nao sao apagados daqui, porque dois deles podem ser do time.
if [ -f "$destino/.claude/hooks/build-gate.sh" ] || [ -f "$destino/.claude/ralph.sh" ]; then
  echo "instalar: ha uma instalacao antiga do harness direto em .claude/ — remova-a antes:" >&2
  echo "  .claude/hooks/, .claude/ralph.sh, .claude/perfil.sh, .claude/precedentes.md e" >&2
  echo "  .claude/ralph-como-achar-a-conversa.md;" >&2
  echo "  o .claude/settings.json, se foi o harness que o criou (git checkout dele, se e do time);" >&2
  echo "  o CLAUDE.md, se foi o harness que o criou (o original pode estar em CLAUDE.md.anterior)." >&2
  exit 1
fi

alvo="$destino/.claude/harness"
mkdir -p "$alvo/hooks" "$destino/.claude/agents"

# O que a instalacao grava, relativo a raiz, para a exclusao local. A configuracao local do
# agente entra sempre: ela e local por definicao do proprio agente.
excluir=('.claude/harness/' '.claude/settings.local.json')

# Ganchos e bibliotecas. O gancho nativo de pre-commit nao vai para ca: quando o perfil o
# pede, ele e instalado no diretorio de ganchos do controle de versao, mais abaixo.
for f in build-gate.sh lib-tasks.sh lib-review.sh lib-profile.sh lib-json.sh lib-gitleaks.sh lib-turno.sh lib-desfecho.sh mark-build-pending.sh; do
  cp "$here/hooks/$f" "$alvo/hooks/$f"
done
# Os modulos Python da fila e do estado do laco vao todos, ao lado da casca que os chama: o
# `fila.py` importa os vizinhos pelo diretorio em que esta.
for f in "$here/hooks/"*.py; do
  [ -e "$f" ] || continue
  cp "$f" "$alvo/hooks/$(basename "$f")"
done
# Todas as definicoes de agente, e nao so as que o perfil deste repositorio invoca. Definicao
# instalada e nao usada nao custa nada; definicao ausente que o perfil nomeia custa silencio —
# a invocacao falha e o portao classifica como indisponibilidade, liberando o turno sem
# veredito. Instalar de mais e o lado barato do erro. Elas ficam fora de `.claude/harness/`
# porque o agente so acha subagente pelo nome em `.claude/agents/`, e sao excluidas uma a uma:
# o diretorio pode guardar agentes do time.
for f in "$here/agents/"*.md; do
  [ -e "$f" ] || continue
  cp "$f" "$destino/.claude/agents/$(basename "$f")"
  excluir+=(".claude/agents/$(basename "$f")")
done
cp "$here/ralph.sh" "$alvo/ralph.sh"
cp "$here/ralph-como-achar-a-conversa.md" "$alvo/ralph-como-achar-a-conversa.md"
chmod +x "$alvo/ralph.sh" "$alvo/hooks/"*.sh 2>/dev/null || true

# Configuracao de sessao do laco: os ganchos e a recusa de `git commit`. O `ralph.sh` a passa
# por `--settings`, e ela se soma a do projeto so nas sessoes que ele abre.
cp "$here/settings.json" "$alvo/settings.json"

# Perfil e precedentes.
cp "$perfil_src" "$alvo/perfil.sh"
if [ -f "$precedentes_src" ]; then
  cp "$precedentes_src" "$alvo/precedentes.md"
else
  echo "instalar: aviso — nao ha arquivo de precedentes para $perfil; o revisor rodara sem." >&2
fi

# Skills de referencia daquele repositorio, quando existirem.
#
# O destino e removido antes de copiar. Copiar um diretorio por cima de um diretorio de mesmo
# nome que ja existe aninha a origem dentro dele em vez de substitui-la, e o aninhado nunca
# mais e alcancado por uma reinstalacao: a copia de fora envelhece enquanto a de dentro recebe
# o texto novo, e quem le a skill le sempre a velha. Reinstalar e rotina, e uma referencia que
# nao acompanha o harness e pior do que nenhuma.
if [ -d "$here/skills" ]; then
  mkdir -p "$destino/.claude/skills"
  for d in "$here/skills"/*/; do
    [ -d "$d" ] || continue
    nome="$(basename "$d")"
    case "$nome" in
      "$perfil"-*)
        rm -rf "$destino/.claude/skills/$nome"
        cp -r "$d" "$destino/.claude/skills/$nome"
        excluir+=(".claude/skills/$nome/")
        ;;
    esac
  done
fi

# Contrato do laco = metodo + repositorio. O metodo e identico em todo repositorio; o que
# varia fica na segunda metade. O `ralph.sh` o acrescenta ao prompt de sistema da sessao; o
# `CLAUDE.md` do time, se houver, continua sendo lido como em qualquer sessao.
{
  cat "$here/contratos/contrato-metodo.md"
  printf '\n\n---\n\n'
  cat "$contrato_src"
} > "$alvo/contrato.md"

# Gancho nativo de pre-commit, so com a regra de nao-vazamento ligada. Sem ela nao ha o que
# ele verificar, e instala-lo seria tomar o lugar de um gancho que a pessoa talvez ja tenha.
# Com ela, ele nunca sobrescreve gancho alheio nem escreve num diretorio de ganchos
# configurado pelo repositorio, que costuma ser versionado.
nao_vazamento="$(
  # shellcheck disable=SC1090
  . "$perfil_src" >/dev/null 2>&1
  printf '%s' "${PERFIL_NAO_VAZAMENTO:-0}"
)"
if [ "$nao_vazamento" = "1" ]; then
  if [ -n "$(git -C "$destino" config --get core.hooksPath 2>/dev/null)" ]; then
    echo "instalar: o repositorio aponta core.hooksPath; o gancho de nao-vazamento nao foi instalado." >&2
    echo "instalar: encadeie harness/hooks/pre-commit-nao-vazamento.sh no pre-commit de la." >&2
    exit 1
  fi
  hooks_dir="$(git -C "$destino" rev-parse --git-path hooks 2>/dev/null || echo "$destino/.git/hooks")"
  case "$hooks_dir" in
    /*|?:*) ;;
    *) hooks_dir="$destino/$hooks_dir" ;;
  esac
  mkdir -p "$hooks_dir"
  if [ -f "$hooks_dir/pre-commit" ] && ! grep -q 'guarda de nao-vazamento' "$hooks_dir/pre-commit"; then
    echo "instalar: ja existe um gancho de pre-commit que nao e do harness — nao foi sobrescrito." >&2
    echo "instalar: encadeie harness/hooks/pre-commit-nao-vazamento.sh nele, ou desligue a regra no perfil." >&2
    exit 1
  fi
  cp "$here/hooks/pre-commit-nao-vazamento.sh" "$hooks_dir/pre-commit"
  chmod +x "$hooks_dir/pre-commit" 2>/dev/null || true
fi

# Exclusao local: um bloco proprio no `info/exclude`, reescrito inteiro a cada instalacao.
# Reescrever, e nao so acrescentar, e o que deixa a exclusao acompanhar o que o instalador
# grava: o arquivo que ele deixou de gravar sai da exclusao em vez de ficar escondido para
# sempre. Fora do bloco, nada e tocado — e do repositorio, ou de quem o clonou.
exclude="$(git -C "$destino" rev-parse --git-path info/exclude 2>/dev/null || echo "$destino/.git/info/exclude")"
case "$exclude" in
  /*|?:*) ;;
  *) exclude="$destino/$exclude" ;;
esac
mkdir -p "$(dirname "$exclude")"
touch "$exclude"

# Linhas a mais que o perfil declara, lidas sem carregar o perfil neste processo.
while IFS= read -r linha; do
  [ -n "$linha" ] && excluir+=("$linha")
done < <(
  # shellcheck disable=SC1090
  . "$perfil_src" >/dev/null 2>&1
  for linha in "${PERFIL_EXCLUIR[@]:-}"; do printf '%s\n' "$linha"; done
)

inicio_do_bloco='# >>> harness: arquivos gravados pelo instalador (reinstalar reescreve este bloco)'
fim_do_bloco='# <<< harness'
# Versoes anteriores do instalador excluiam diretorios inteiros, soltos no arquivo. Os dois
# primeiros escondem o planejamento versionado e saem; quem os quiser de volta os declara no
# perfil, onde a decisao fica escrita.
legado='^(\.claude/|\.specify/|CLAUDE\.md|CLAUDE\.md\.anterior)$'
if grep -qE "$legado" "$exclude"; then
  echo "instalar: removidas da exclusao local as linhas de instalacao antiga:" \
    "$(grep -E "$legado" "$exclude" | tr '\n' ' ')" >&2
fi
# O padrao vai pelo ambiente, e nao por `-v`: o `-v` interpreta a barra invertida e o awk
# receberia o ponto sem escape.
restante="$(legado="$legado" awk -v ini="$inicio_do_bloco" -v fim="$fim_do_bloco" '
  BEGIN { legado = ENVIRON["legado"] }
  $0 == ini { dentro = 1; next }
  $0 == fim { dentro = 0; next }
  !dentro && $0 !~ legado { print }
' "$exclude")"
{
  [ -n "$restante" ] && printf '%s\n' "$restante"
  printf '%s\n' "$inicio_do_bloco"
  printf '%s\n' "${excluir[@]}" | awk '!visto[$0]++'
  printf '%s\n' "$fim_do_bloco"
} > "$exclude.novo" && mv "$exclude.novo" "$exclude"

echo "instalar: perfil $perfil instalado em $destino"
echo "instalar: verifique o HEAD antes da primeira rodada — $here/verificar-nao-vazamento.sh $destino"

# Dependencia de ambiente, verificada por ultimo e sem abortar.
#
# O que este script provisiona e artefato: ganchos, bibliotecas, definicoes de agente,
# perfil, contratos. Binario da maquina nao e artefato, e instala-lo aqui significaria
# rodar um gerenciador de pacote na maquina de quem instala — surpresa — atras de uma
# arvore de deteccao por sistema e por gerenciador que cresce a cada consumidor novo. O
# criterio de portabilidade e instalar sem editar `.sh`; uma arvore dessas e o oposto.
# Entao aqui se exige e se ensina, nao se instala.
#
# E avisa em vez de abortar, por duas razoes. A instalacao nao tem desfazer — a esta
# altura os ganchos ja foram copiados, o contrato ja foi montado e as exclusoes ja foram
# escritas; abortar deixaria instalacao pela metade, que e pior que instalacao completa
# com um aviso. E a pergunta que importa nao e se o binario existe nesta maquina agora,
# e sim se existe na maquina onde o portao vai rodar — que pode ser outra, e depois. Quem
# de fato cobra e o portao, a cada turno, e ele e fail-closed: sem o binario nenhum commit
# passa. Nada escapa por este aviso ser aviso.
if ! command -v gitleaks >/dev/null 2>&1; then
  echo "instalar: AVISO — gitleaks nao esta no caminho de busca desta maquina." >&2
  echo "instalar: o portao exige a varredura de segredo e e fail-closed: enquanto o binario" >&2
  echo "instalar: faltar na maquina que roda o laco, nenhum turno fecha com commit." >&2
  echo "instalar: instale-o antes da primeira rodada —" >&2
  echo "instalar:   macOS ....... brew install gitleaks" >&2
  echo "instalar:   Linux ....... pacote da distribuicao, ou o binario das releases" >&2
  echo "instalar:   Windows ..... winget install gitleaks   (ou scoop install gitleaks)" >&2
  echo "instalar:   releases .... https://github.com/gitleaks/gitleaks/releases" >&2
  echo "instalar: se este repositorio realmente nao deve exigi-lo, declare PERFIL_GITLEAKS=0" >&2
  echo "instalar: no perfil, com a razao escrita." >&2
fi
