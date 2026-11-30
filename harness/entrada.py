"""Ponto de entrada do pacote `loopproof`, o comando que o `uvx` roda sem clone.

Uso:
    loopproof [repositorio]                      # abre a janela
    loopproof instalar <perfil> <repositorio>    # instala sem janela, como o instalar.sh
    loopproof instalar --do-repositorio <repo>   # com o perfil que o repositorio traz
    loopproof propor <repositorio> <saida>       # propoe perfil, contrato e precedentes

Os modulos do harness se importam pelo diretorio em que estao, como fazem dentro do clone e
dentro de uma instalacao; aqui o diretorio e o do pacote.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _no_caminho_de_importacao() -> None:
    for diretorio in (AQUI / "hooks", AQUI):
        if str(diretorio) not in sys.path:
            sys.path.insert(0, str(diretorio))


def _em_utf8() -> None:
    """O console do Windows recebe a codificacao do sistema, que nao e UTF-8, e o Git Bash le
    UTF-8: sem isto as mensagens saem com o travessao e os acentos trocados."""
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    argumentos = sys.argv[1:] if argv is None else argv
    _em_utf8()
    _no_caminho_de_importacao()
    if argumentos[:1] == ["instalar"]:
        import instalar

        return instalar.main(argumentos[1:])
    if argumentos[:1] == ["propor"]:
        from operacao import preparo

        return preparo.main_propor(argumentos[1:])
    import tela

    return tela.main(argumentos)


if __name__ == "__main__":
    sys.exit(main())
