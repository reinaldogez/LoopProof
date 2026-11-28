"""O vermelho que a tarefa de teste do Spec Kit deve deixar, e so ele.

O Spec Kit manda escrever os testes de uma historia primeiro e ve-los falhar antes da
implementacao. Na tarefa que fica sob `### Tests for User Story N`, o portao aceita a suite
vermelha quando cada teste que falhou e um teste que o proprio turno acrescentou. Qualquer
outro vermelho continua sendo vermelho: o teste que ja existia, e o build que nao compila —
teste que nao compila nao provou que falha, provou que nao roda.

Le a saida do `dotnet test` e o diff do turno; os dois formatos sao do .NET, como o resto do
portao.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

TESTE_FALHO = re.compile(
    r"^\s*Failed\s+(?P<nome>[\w.`+]+)(?:\(.*\))?\s+\[", re.MULTILINE
)
ERRO_DE_COMPILACAO = re.compile(r"error CS\d+")
METODO_DECLARADO = re.compile(r"\b(?:void|Task)\s+(?P<nome>\w+)\s*\(")


def falhas_de_teste(saida: str) -> set[str]:
    """Nome curto de cada teste que falhou, sem namespace nem classe."""
    return {
        achado.group("nome").rsplit(".", 1)[-1]
        for achado in TESTE_FALHO.finditer(saida)
    }


def metodos_acrescentados(raiz: Path) -> set[str]:
    """Metodos declarados nas linhas que o turno acrescentou a arquivos C#.

    O turno e o que difere do HEAD: alteracao em arquivo rastreado, preparada ou nao, mais
    arquivo novo ainda nao rastreado.
    """
    linhas: list[str] = []
    diff = _git(raiz, "diff", "HEAD", "--unified=0", "--", "*.cs")
    linhas.extend(
        linha[1:]
        for linha in diff.splitlines()
        if linha.startswith("+") and not linha.startswith("+++")
    )
    for novo in _git(
        raiz, "ls-files", "--others", "--exclude-standard", "--", "*.cs"
    ).splitlines():
        arquivo = raiz / novo
        if arquivo.is_file():
            linhas.extend(
                arquivo.read_text(encoding="utf-8", errors="replace").splitlines()
            )
    return {
        achado.group("nome")
        for linha in linhas
        for achado in METODO_DECLARADO.finditer(linha)
    }


def vermelho_esperado(saida: str, raiz: Path) -> tuple[bool, set[str]]:
    """Se o vermelho da suite e so o dos testes novos. Devolve a decisao e os testes falhos."""
    falhos = falhas_de_teste(saida)
    if not falhos or ERRO_DE_COMPILACAO.search(saida):
        return False, falhos
    return falhos <= metodos_acrescentados(raiz), falhos


def _git(raiz: Path, *argumentos: str) -> str:
    resultado = subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return resultado.stdout
