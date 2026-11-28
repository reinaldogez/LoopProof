"""O vermelho que a tarefa de teste do Spec Kit deve deixar, e so ele.

O Spec Kit manda escrever os testes de uma historia primeiro e ve-los falhar antes da
implementacao. Na tarefa que fica sob `### Tests for User Story N`, o portao aceita a suite
vermelha quando cada teste que falhou e um teste que o proprio turno acrescentou. Qualquer
outro vermelho continua sendo vermelho: o teste que ja existia, e o build que nao compila —
teste que nao compila nao provou que falha, provou que nao roda.

A comparacao e pelo nome completo, `Namespace.Classe.Metodo`, que e como o `dotnet test`
nomeia o teste que falhou. Pelo nome curto, um `DeveSomar` acrescentado numa classe absolveria
um `DeveSomar` que ja falhava em outra, e um metodo auxiliar novo com o nome de um teste antigo
absolveria o teste antigo.

Le a saida do `dotnet test` e o diff do turno; os dois formatos sao do .NET, como o resto do
portao.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

TESTE_FALHO = re.compile(
    r"^\s*Failed\s+(?P<nome>[\w.`+]+)(?:\(.*\))?\s+\[", re.MULTILINE
)
ERRO_DE_COMPILACAO = re.compile(r"error CS\d+")
SIMBOLO = re.compile(
    r"(?P<abre>\{)|(?P<fecha>\})"
    r"|\bnamespace\s+(?P<namespace>[\w.]+)\s*(?P<de_arquivo>;)?"
    r"|\b(?:class|record|struct|interface)\s+(?P<tipo>\w+)"
    r"|\b(?:void|Task)\s+(?P<metodo>\w+)\s*\("
    r"|(?P<fim>;)"
)
LITERAL_DE_TEXTO = re.compile(r'"(?:\\.|[^"\\])*"')
TRECHO_ACRESCENTADO = re.compile(
    r"^@@ -\d+(?:,\d+)? \+(?P<inicio>\d+)(?:,(?P<total>\d+))?"
)


def falhas_de_teste(saida: str) -> set[str]:
    """Nome completo de cada teste que falhou, como o `dotnet test` o imprime."""
    return {achado.group("nome") for achado in TESTE_FALHO.finditer(saida)}


@dataclass
class _Escopo:
    """Onde a leitura de um arquivo C# esta: namespace, tipos abertos e profundidade de chave."""

    namespace_de_arquivo: str = ""
    namespaces: list[tuple[str, int]] = field(default_factory=list)
    tipos: list[tuple[str, int]] = field(default_factory=list)
    profundidade: int = 0
    pendente: tuple[str, str] | None = None

    def nome_completo(self, metodo: str) -> str:
        namespace = ".".join(
            parte
            for parte in [self.namespace_de_arquivo, *(n for n, _ in self.namespaces)]
            if parte
        )
        tipo = "+".join(nome for nome, _ in self.tipos)
        return ".".join(parte for parte in (namespace, tipo, metodo) if parte)

    def abre(self) -> None:
        self.profundidade += 1
        if self.pendente is not None:
            tipo, nome = self.pendente
            pilha = self.namespaces if tipo == "namespace" else self.tipos
            pilha.append((nome, self.profundidade))
            self.pendente = None

    def fecha(self) -> None:
        for pilha in (self.tipos, self.namespaces):
            if pilha and pilha[-1][1] == self.profundidade:
                pilha.pop()
                break
        self.profundidade -= 1


def metodos_declarados(texto: str, linhas: set[int] | None = None) -> set[str]:
    """Nome completo dos metodos declarados no codigo C#, so nas linhas pedidas, se houver.

    Leitura por simbolo, e nao um compilador: segue namespace, tipo e chave, e ignora texto
    literal e comentario de linha, que e onde uma chave solta enganaria a contagem.
    """
    escopo = _Escopo()
    achados: set[str] = set()
    for numero, linha in enumerate(texto.splitlines(), start=1):
        codigo = LITERAL_DE_TEXTO.sub('""', linha).split("//", 1)[0]
        for simbolo in SIMBOLO.finditer(codigo):
            if simbolo.group("abre"):
                escopo.abre()
            elif simbolo.group("fecha"):
                escopo.fecha()
            elif simbolo.group("fim"):
                # Tipo declarado sem corpo, como o record posicional: a proxima chave e de
                # outra coisa.
                escopo.pendente = None
            elif nome := simbolo.group("namespace"):
                if simbolo.group("de_arquivo"):
                    escopo.namespace_de_arquivo = nome
                else:
                    escopo.pendente = ("namespace", nome)
            elif nome := simbolo.group("tipo"):
                escopo.pendente = ("tipo", nome)
            elif (nome := simbolo.group("metodo")) and (
                linhas is None or numero in linhas
            ):
                achados.add(escopo.nome_completo(nome))
    return achados


def metodos_acrescentados(raiz: Path) -> set[str]:
    """Nome completo dos metodos declarados nas linhas que o turno acrescentou a arquivos C#.

    O turno e o que difere do HEAD: alteracao em arquivo rastreado, preparada ou nao, mais
    arquivo novo ainda nao rastreado. O nome completo sai do arquivo inteiro como esta agora,
    porque o namespace e a classe de um metodo novo costumam estar em linhas que o turno nao
    tocou.
    """
    achados: set[str] = set()
    for relativo, linhas in _linhas_acrescentadas(raiz).items():
        arquivo = raiz / relativo
        if arquivo.is_file():
            texto = arquivo.read_text(encoding="utf-8", errors="replace")
            achados |= metodos_declarados(texto, linhas)
    for novo in _git(
        raiz, "ls-files", "--others", "--exclude-standard", "--", "*.cs"
    ).splitlines():
        arquivo = raiz / novo
        if arquivo.is_file():
            achados |= metodos_declarados(
                arquivo.read_text(encoding="utf-8", errors="replace")
            )
    return achados


def vermelho_esperado(saida: str, raiz: Path) -> tuple[bool, set[str]]:
    """Se o vermelho da suite e so o dos testes novos. Devolve a decisao e os testes falhos."""
    falhos = falhas_de_teste(saida)
    if not falhos or ERRO_DE_COMPILACAO.search(saida):
        return False, falhos
    return falhos <= metodos_acrescentados(raiz), falhos


def _linhas_acrescentadas(raiz: Path) -> dict[str, set[int]]:
    """Por arquivo C# rastreado, os numeros das linhas que o turno acrescentou."""
    linhas: dict[str, set[int]] = {}
    atual: str | None = None
    diff = _git(raiz, "diff", "HEAD", "--unified=0", "--no-color", "--", "*.cs")
    for linha in diff.splitlines():
        if linha.startswith("+++ "):
            destino = linha[4:]
            atual = destino[2:] if destino.startswith("b/") else None
        elif atual is not None and (trecho := TRECHO_ACRESCENTADO.match(linha)):
            inicio = int(trecho.group("inicio"))
            total = int(trecho.group("total") or "1")
            linhas.setdefault(atual, set()).update(range(inicio, inicio + total))
    return linhas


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
