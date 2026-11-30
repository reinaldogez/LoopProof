"""A instalacao do harness num repositorio, fotografada antes da sessao e conferida depois.

Uso:
    uv run --no-project --quiet integridade.py foto <raiz> <arquivo-da-foto>
    uv run --no-project --quiet integridade.py confere <raiz> <arquivo-da-foto>

`foto` grava o resumo de cada arquivo da instalacao. `confere` imprime, um por linha, o que
mudou desde a foto — alterado, criado ou apagado — e sai com 1 quando houver algo.

A sessao do laco recusa editar a instalacao, mas a recusa e lista de padroes e o terminal tem
caminhos que ela nao cobre. A conferencia pega o que escapou: o agente que mexe no perfil, no
codigo do portao, num revisor ou na configuracao estaria verificando o proprio trabalho com
regras que ele mesmo trocou. Ela compara so o antes e o depois de uma sessao, entao a mudanca
proposital do time, entre rodadas, nao dispara nada.

O que o proprio laco e o portao escrevem durante o turno fica de fora: o estado, os logs, os
marcadores ao lado dos ganchos e o cache do interpretador.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

HARNESS = Path(".claude") / "harness"
AGENTES = Path(".claude") / "agents"
# O perfil que o time versiona: a instalacao e copia dele, e a proxima reinstalacao traria para
# dentro do portao o que a sessao tivesse escrito ali.
PERFIL_VERSIONADO = Path(".loopproof")
CONFIGURACOES = (
    Path(".claude") / "settings.json",
    Path(".claude") / "settings.local.json",
)
# O que muda de proposito durante o turno, dentro da instalacao.
DIRETORIOS_DO_TURNO = frozenset({"estado", "logs", "auditoria", "__pycache__"})


def _do_turno(relativo: Path) -> bool:
    """Estado, logs, cache e os marcadores — os arquivos com ponto ao lado dos ganchos."""
    partes = relativo.relative_to(HARNESS).parts
    if any(parte in DIRETORIOS_DO_TURNO for parte in partes):
        return True
    return partes[0] == "hooks" and partes[-1].startswith(".")


def _diretorio_do_git(raiz: Path, caminho: str) -> Path | None:
    resultado = subprocess.run(
        ["git", "-C", str(raiz), "rev-parse", "--git-path", caminho],
        capture_output=True,
        text=True,
        check=False,
    )
    if resultado.returncode != 0 or not resultado.stdout.strip():
        return None
    achado = Path(resultado.stdout.strip())
    return achado if achado.is_absolute() else raiz / achado


def arquivos(raiz: Path) -> Iterator[tuple[str, Path]]:
    """Os arquivos da instalacao, com o nome que a conferencia mostra."""
    for base in (raiz / HARNESS, raiz / AGENTES, raiz / PERFIL_VERSIONADO):
        if base.is_dir():
            for arquivo in sorted(base.rglob("*")):
                relativo = arquivo.relative_to(raiz)
                if not arquivo.is_file():
                    continue
                if relativo.is_relative_to(HARNESS) and _do_turno(relativo):
                    continue
                yield relativo.as_posix(), arquivo
    for configuracao in CONFIGURACOES:
        if (raiz / configuracao).is_file():
            yield configuracao.as_posix(), raiz / configuracao
    ganchos = _diretorio_do_git(raiz, "hooks")
    if ganchos is not None and ganchos.is_dir():
        for gancho in sorted(ganchos.iterdir()):
            if gancho.is_file():
                yield f"git:hooks/{gancho.name}", gancho
    exclusao = _diretorio_do_git(raiz, "info/exclude")
    if exclusao is not None and exclusao.is_file():
        yield "git:info/exclude", exclusao


def foto(raiz: Path) -> dict[str, str]:
    return {
        nome: hashlib.sha256(arquivo.read_bytes()).hexdigest()
        for nome, arquivo in arquivos(raiz)
    }


def mudancas(antes: dict[str, str], depois: dict[str, str]) -> list[str]:
    linhas = []
    for nome in sorted(antes.keys() | depois.keys()):
        if nome not in depois:
            linhas.append(f"apagado: {nome}")
        elif nome not in antes:
            linhas.append(f"criado: {nome}")
        elif antes[nome] != depois[nome]:
            linhas.append(f"alterado: {nome}")
    return linhas


def main(argv: list[str]) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(newline="\n", encoding="utf-8")
    if len(argv) != 3 or argv[0] not in ("foto", "confere"):
        print(__doc__, file=sys.stderr)
        return 1
    raiz, arquivo = Path(argv[1]), Path(argv[2])
    if argv[0] == "foto":
        arquivo.write_text(json.dumps(foto(raiz), indent=1), encoding="utf-8")
        return 0
    antes = json.loads(arquivo.read_text(encoding="utf-8"))
    alteracoes = mudancas(antes, foto(raiz))
    for linha in alteracoes:
        print(linha)
    return 1 if alteracoes else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
