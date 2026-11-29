"""A regra de nao-vazamento: nenhum arquivo rastreado tem nome ou conteudo que cite os caminhos
de planejamento do perfil.

Uso:
    uv run --no-project --quiet nao_vazamento.py --raiz <repo> --perfil <perfil.sh>

Sai com 0 quando a regra esta desligada no perfil ou nada foi achado, e com 1 quando ha
vazamento, dizendo o que, no fluxo de erro.

A regra e variavel de perfil, nao invariante de metodo: ela existe onde os artefatos de
planejamento sao excluidos do controle de versao, e nao existe onde eles sao versionados — todo
consumidor Spec Kit. O comentario que cita procedencia e outra regra, conferida pelo portao.

As duas varreduras cobrem o repositorio inteiro, e nao o diff preparado, entao uma violacao que
ja esta no HEAD reprova todo commit ate ser saneada. Isso e deliberado, e por isso instalar num
repositorio com historico pede varrer o HEAD antes da primeira rodada.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import perfil as perfil_do_repositorio


@dataclass
class Vazamento:
    nomes: list[str] = field(default_factory=list)
    conteudos: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.nomes or self.conteudos)


def _rastreados(raiz: Path) -> list[str]:
    concluido = subprocess.run(
        ["git", "-C", str(raiz), "ls-files", "-z"], capture_output=True, check=True
    )
    return [
        n for n in concluido.stdout.decode("utf-8", errors="replace").split("\0") if n
    ]


def procura(raiz: Path, nomes: Sequence[str]) -> Vazamento:
    padrao = re.compile("|".join(re.escape(n) for n in nomes if n))
    vazamento = Vazamento()
    for rastreado in _rastreados(raiz):
        if padrao.search(rastreado):
            vazamento.nomes.append(rastreado)
        arquivo = raiz / rastreado
        if not arquivo.is_file():
            continue
        texto = arquivo.read_bytes().decode("utf-8", errors="replace")
        if padrao.search(texto):
            vazamento.conteudos.append(rastreado)
    return vazamento


def confere(raiz: Path, ligada: bool, nomes: Sequence[str]) -> bool:
    """`True` quando nada vaza; o que vaza vai para o fluxo de erro."""
    if not ligada:
        return True
    if not any(nomes):
        print(
            "leak: PERFIL_NAO_VAZAMENTO=1 sem nenhum nome em PERFIL_NOMES_PLANEJAMENTO.",
            file=sys.stderr,
        )
        return False
    vazamento = procura(raiz, nomes)
    if vazamento.nomes:
        print("leak: nomes rastreados citam caminhos de planejamento:", file=sys.stderr)
        print("\n".join(vazamento.nomes), file=sys.stderr)
    if vazamento.conteudos:
        print(
            "leak: conteudo rastreado cita caminhos de planejamento:", file=sys.stderr
        )
        print("\n".join(vazamento.conteudos), file=sys.stderr)
    return not vazamento


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--raiz", required=True)
    parser.add_argument("--perfil", required=True)
    argumentos = parser.parse_args(argv)
    try:
        perfil = perfil_do_repositorio.carrega(Path(argumentos.perfil))
    except perfil_do_repositorio.PerfilInvalido as erro:
        print(f"leak: {erro}", file=sys.stderr)
        return 1
    ligada = perfil.nao_vazamento
    return 0 if confere(Path(argumentos.raiz), ligada, perfil.nomes_planejamento) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
