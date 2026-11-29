"""Acha comentario de codigo que cita de onde a decisao veio, em vez da razao tecnica.

O planejamento de um consumidor Spec Kit e versionado: `spec.md`, `plan.md` e `tasks.md`
entram no commit, cheios de identificadores, e nenhum deles e vazamento. O que continua
proibido e o comentario que aponta para eles — `// per FR-003`, `# ver T012`, `/* US1 */` —,
porque envelhece com o documento e nao diz por que o codigo e assim.

So o texto de comentario e lido. Identificador em codigo ou em texto literal nao e
procedencia: um teste pode ter `"T001"` como dado. Arquivo de planejamento e documentacao
(`specs/`, `.specify/`, `.claude/`, Markdown) ficam de fora, porque o que eles fazem e citar.

Uso:
    uv run --no-project procedencia.py --raiz <repo> indice   linhas acrescentadas no indice
    uv run --no-project procedencia.py --raiz <repo> arvore   todo arquivo rastreado no HEAD

Sai 1 quando acha, imprimindo `arquivo:linha: referencia — comentario` por achado.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath

REFERENCIA = re.compile(
    r"\b(?:"
    r"T\d{3,}"  # tarefa
    r"|(?:FR|NFR|SC)-\d{3,}"  # requisito e criterio de sucesso
    r"|CHK\d{3,}"  # item de checklist
    r"|US\d+"  # historia, como o tasks.md a marca
    r"|[Uu]ser [Ss]tory \d+"
    r"|(?:spec|plan|tasks|research|data-model|quickstart|constitution)\.md"
    r")\b"
)

DIRETORIOS_DE_PLANEJAMENTO = ("specs/", ".specify/", ".claude/")
EXTENSOES_DE_DOCUMENTO = frozenset({".md", ".markdown"})

ESTILO_C = frozenset(
    {".cs", ".java", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".c", ".h"}
    | {".cc", ".cpp", ".hpp", ".kt", ".kts", ".swift", ".rs", ".scala", ".dart", ".php"}
    | {".groovy", ".gradle", ".proto", ".css", ".scss", ".less", ".fs", ".fsx"}
)
ESTILO_CERQUILHA = frozenset(
    {
        ".py",
        ".sh",
        ".bash",
        ".rb",
        ".yml",
        ".yaml",
        ".toml",
        ".ps1",
        ".psm1",
        ".r",
        ".pl",
    }
    | {".tf", ".cfg", ".conf", ".ini", ".properties", ".dockerfile", ".editorconfig"}
)
ESTILO_XML = frozenset(
    {".xml", ".csproj", ".fsproj", ".vbproj", ".props", ".targets", ".config", ".resx"}
    | {".xaml", ".html", ".htm", ".cshtml", ".razor", ".vue", ".svg"}
)
ESTILO_SQL = frozenset({".sql"})
# Formatos sem comentario: um identificador ali e dado, e reter por ele bloquearia uma tarefa
# que precisa daquele dado.
SEM_COMENTARIO = frozenset({".json", ".csv", ".tsv", ".lock", ".sum", ".sln", ".slnx"})
NOMES_CERQUILHA = frozenset({"Dockerfile", "Makefile", ".gitignore", ".gitattributes"})

TRECHO_ACRESCENTADO = re.compile(
    r"^@@ -\d+(?:,\d+)? \+(?P<inicio>\d+)(?:,(?P<total>\d+))? @@"
)


@dataclass(frozen=True)
class Achado:
    arquivo: str
    linha: int
    referencia: str
    comentario: str

    def __str__(self) -> str:
        return f"{self.arquivo}:{self.linha}: {self.referencia} — {self.comentario}"


def e_planejamento(caminho: str) -> bool:
    """Arquivo cujo papel e citar o planejamento, e que portanto nunca e lido aqui."""
    if caminho.startswith(DIRETORIOS_DE_PLANEJAMENTO):
        return True
    return PurePosixPath(caminho).suffix.lower() in EXTENSOES_DE_DOCUMENTO


def comentarios(texto: str, caminho: str) -> Iterator[tuple[int, str]]:
    """O texto de comentario de cada linha, numerada a partir de 1, pelo estilo do arquivo.

    Extensao desconhecida devolve a linha inteira: sem saber onde o comentario comeca, o lado
    seguro e ler tudo, e o achado diz o arquivo para quem precisar declarar o estilo.
    """
    nome = PurePosixPath(caminho).name
    extensao = PurePosixPath(caminho).suffix.lower()
    if extensao in SEM_COMENTARIO:
        return iter(())
    if extensao in ESTILO_C:
        return _comentarios_delimitados(texto, linha="//", bloco=("/*", "*/"))
    if extensao in ESTILO_SQL:
        return _comentarios_delimitados(texto, linha="--", bloco=("/*", "*/"))
    if extensao in ESTILO_XML:
        # Sem aspas: em XML e HTML o apostrofo do texto corrido nao abre literal nenhum.
        return _comentarios_delimitados(
            texto, linha=None, bloco=("<!--", "-->"), aspas=""
        )
    if extensao in ESTILO_CERQUILHA or nome in NOMES_CERQUILHA:
        return _comentarios_delimitados(texto, linha="#", bloco=None)
    return enumerate(texto.splitlines(), start=1)


def _comentarios_delimitados(
    texto: str, linha: str | None, bloco: tuple[str, str] | None, aspas: str = "\"'`"
) -> Iterator[tuple[int, str]]:
    """Percorre o arquivo inteiro guardando o estado de bloco aberto e de texto literal.

    O arquivo inteiro, e nao so a linha acrescentada, porque um bloco de comentario aberto
    numa linha antiga faz da linha nova um comentario.
    """
    dentro_do_bloco = False
    for numero, conteudo in enumerate(texto.splitlines(), start=1):
        trecho, dentro_do_bloco = _comentario_da_linha(
            conteudo, linha, bloco, aspas, dentro_do_bloco
        )
        if trecho.strip():
            yield numero, trecho.strip()


def _comentario_da_linha(
    conteudo: str,
    linha: str | None,
    bloco: tuple[str, str] | None,
    aspas: str,
    dentro_do_bloco: bool,
) -> tuple[str, bool]:
    partes: list[str] = []
    aspa: str | None = None
    i = 0
    while i < len(conteudo):
        if dentro_do_bloco:
            assert bloco is not None
            fim = conteudo.find(bloco[1], i)
            if fim < 0:
                partes.append(conteudo[i:])
                return " ".join(partes), True
            partes.append(conteudo[i:fim])
            i = fim + len(bloco[1])
            dentro_do_bloco = False
            continue
        caractere = conteudo[i]
        if aspa is not None:
            if caractere == "\\":
                i += 2
                continue
            if caractere == aspa:
                aspa = None
            i += 1
            continue
        if caractere in aspas:
            aspa = caractere
            i += 1
            continue
        if linha is not None and conteudo.startswith(linha, i):
            partes.append(conteudo[i + len(linha) :])
            return " ".join(partes), False
        if bloco is not None and conteudo.startswith(bloco[0], i):
            dentro_do_bloco = True
            i += len(bloco[0])
            continue
        i += 1
    return " ".join(partes), dentro_do_bloco


def achados_no_texto(
    texto: str, caminho: str, linhas: set[int] | None = None
) -> list[Achado]:
    """Referencias de planejamento nos comentarios; so nas linhas pedidas, quando houver."""
    if e_planejamento(caminho):
        return []
    achados = []
    for numero, comentario in comentarios(texto, caminho):
        if linhas is not None and numero not in linhas:
            continue
        for referencia in REFERENCIA.finditer(comentario):
            achados.append(Achado(caminho, numero, referencia.group(0), comentario))
    return achados


def linhas_acrescentadas(diff: str) -> dict[str, set[int]]:
    """Por arquivo, os numeros das linhas que um diff com `--unified=0` acrescenta."""
    linhas: dict[str, set[int]] = {}
    atual: str | None = None
    for linha in diff.splitlines():
        if linha.startswith("+++ "):
            destino = linha[4:]
            atual = destino[2:] if destino.startswith("b/") else None
        elif atual is not None and (trecho := TRECHO_ACRESCENTADO.match(linha)):
            inicio = int(trecho.group("inicio"))
            total = int(trecho.group("total") or "1")
            linhas.setdefault(atual, set()).update(range(inicio, inicio + total))
    return linhas


def no_indice(raiz: str) -> list[Achado]:
    diff = _git(raiz, "diff", "--cached", "--unified=0", "--no-color", "--no-renames")
    achados = []
    for caminho, linhas in sorted(linhas_acrescentadas(diff).items()):
        if e_planejamento(caminho):
            continue
        achados += achados_no_texto(_git(raiz, "show", f":{caminho}"), caminho, linhas)
    return achados


def na_arvore(raiz: str) -> list[Achado]:
    achados = []
    for caminho in _git(raiz, "ls-files").splitlines():
        if e_planejamento(caminho):
            continue
        achados += achados_no_texto(_git(raiz, "show", f"HEAD:{caminho}"), caminho)
    return achados


def _git(raiz: str, *argumentos: str) -> str:
    resultado = subprocess.run(
        ["git", "-C", raiz, *argumentos],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return resultado.stdout


def main(argv: list[str]) -> int:
    leitor = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    leitor.add_argument("--raiz", default=".")
    leitor.add_argument("onde", choices=("indice", "arvore"))
    argumentos = leitor.parse_args(argv)
    achados = (no_indice if argumentos.onde == "indice" else na_arvore)(argumentos.raiz)
    for achado in achados:
        print(achado)
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
