"""A arvore de trabalho vista pelo laco e pelo portao: o que conta como sujeira, o que entra no
commit da tarefa, e o que fazer com o que nao pode seguir.

O que e ignoravel e definido num lugar so porque tres decisoes dependem disso e precisam
concordar: o que o portao prepara para commit, o que a pre-condicao de arvore limpa do laco
aceita encontrar, e se o turno deixou alguma coisa a commitar. Com dois criterios, saida de
compilacao no diretorio de trabalho impediria toda rodada de comecar sem poder entrar em
commit nenhum.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import Path

# Local por natureza em todo consumidor: o diretorio do harness, a configuracao local do agente
# e o estado local do Spec Kit, que o proprio `.specify/.gitignore` ja exclui. O resto de
# `.specify/` e `specs/` e planejamento versionado, e uma edicao pendente ali entra no commit da
# tarefa tanto quanto uma de codigo. A saida de compilacao vem do perfil, porque muda de pilha
# para pilha.
SEMPRE_IGNORAVEL = (
    ".claude/harness",
    ".claude/harness/*",
    ".claude/settings.local.json",
    ".specify/feature.json",
    ".specify/extensions/*/local-config.yml",
    ".specify/integrations/packages",
    ".specify/integrations/packages/*",
)


def _git(raiz: Path, *argumentos: str, indice: Path | None = None) -> str:
    ambiente = None
    if indice is not None:
        ambiente = {**os.environ, "GIT_INDEX_FILE": str(indice)}
    concluido = subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        env=ambiente,
        check=True,
    )
    return concluido.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")


def ignoravel(caminho: str, padroes: Sequence[str]) -> bool:
    """O caminho, relativo a raiz, e artefato que nunca entra num commit de tarefa.

    Os padroes sao os do `case` do `bash`, em que `*` atravessa a barra.
    """
    return any(fnmatchcase(caminho, p) for p in (*SEMPRE_IGNORAVEL, *padroes) if p)


def _caminho_da_linha(linha: str) -> str:
    return linha[3:].rstrip("/")


def sujeira(raiz: Path, padroes: Sequence[str]) -> list[str]:
    """As linhas de `git status --porcelain` que nao sao artefato ignoravel."""
    return [
        linha
        for linha in _git(raiz, "status", "--porcelain").splitlines()
        if linha and not ignoravel(_caminho_da_linha(linha), padroes)
    ]


def prepara(raiz: Path, padroes: Sequence[str]) -> list[str]:
    """Prepara o commit da tarefa e devolve o que ficou preparado.

    Rastreados modificados ou removidos, mais nao rastreados que o controle de versao nao
    ignora e que nao sao artefato. Nunca o atalho que prepara tudo indiscriminadamente.
    """
    subprocess.run(
        ["git", "-C", str(raiz), "add", "-u"], capture_output=True, check=False
    )
    novos = _git(raiz, "ls-files", "--others", "--exclude-standard").splitlines()
    for novo in novos:
        if novo and not ignoravel(novo, padroes):
            subprocess.run(
                ["git", "-C", str(raiz), "add", "--", novo],
                capture_output=True,
                check=False,
            )
    return [n for n in _git(raiz, "diff", "--cached", "--name-only").splitlines() if n]


def linhas_preparadas(raiz: Path) -> int:
    """Linhas acrescentadas mais removidas no indice; arquivo binario nao tem linha e conta zero."""
    total = 0
    for linha in _git(raiz, "diff", "--cached", "--numstat").splitlines():
        acrescentadas, removidas, *_ = [*linha.split("\t"), "", ""]
        if acrescentadas.isdigit() and removidas.isdigit():
            total += int(acrescentadas) + int(removidas)
    return total


def commits_por_fora(raiz: Path, base: str, marcador: Path) -> list[str]:
    """Os commits entre `base` e o HEAD que nao sao o do portao, em `git log --oneline`.

    Vazio quando o HEAD nao andou, ou quando o unico commit novo e o que o portao gravou no
    marcador. O commit da tarefa e um so, e e o do portao: qualquer outro nao passou pela
    verificacao.
    """
    novos = _git(raiz, "rev-list", f"{base}..HEAD").split()
    if not novos:
        return []
    do_portao = (
        marcador.read_text(encoding="utf-8").strip() if marcador.is_file() else ""
    )
    if novos == [do_portao]:
        return []
    return _git(raiz, "log", "--oneline", f"{base}..HEAD").splitlines()


def guarda(raiz: Path, ref: str, mensagem: str, base: str = "HEAD") -> str | None:
    """Guarda o que a arvore tem de diferente do ultimo commit num commit fora da branch.

    O commit fica apontado por `ref`, e so entao a arvore volta a `base`. Com uma `base` mais
    antiga que o HEAD, os commits entre ela e o HEAD vao junto. Devolve o commit guardado, ou
    `None` quando nao havia o que guardar. Falhando antes de guardar, levanta sem ter mexido na
    arvore.

    O indice usado e uma copia: o de verdade pode ter o que o portao preparou para um commit
    que nao aconteceu, e montar o commit guardado nele mudaria o que o humano encontra. O que o
    controle de versao ignora fica de fora sozinho, e a limpeza tambem nao o toca.
    """
    alvo = _git(raiz, "rev-parse", base).strip()
    head = _git(raiz, "rev-parse", "HEAD").strip()
    indice_real = Path(_git(raiz, "rev-parse", "--absolute-git-dir").strip()) / "index"
    descritor, nome = tempfile.mkstemp(prefix="indice-guardado-")
    os.close(descritor)
    copia = Path(nome)
    try:
        copia.write_bytes(indice_real.read_bytes())
        _git(raiz, "add", "-A", indice=copia)
        arvore = _git(raiz, "write-tree", indice=copia).strip()
    finally:
        copia.unlink(missing_ok=True)
    if arvore != _git(raiz, "rev-parse", "HEAD^{tree}").strip():
        commit = _git(raiz, "commit-tree", arvore, "-p", "HEAD", "-m", mensagem).strip()
    elif alvo != head:
        commit = head
    else:
        return None
    _git(raiz, "update-ref", ref, commit)
    _git(raiz, "reset", "-q", "--hard", alvo)
    _git(raiz, "clean", "-fdq")
    return commit
