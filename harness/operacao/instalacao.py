"""O harness instalado num repositorio consumidor, visto por quem opera."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import perfil as perfil_do_repositorio

DIRETORIO = Path(".claude") / "harness"


@dataclass(frozen=True)
class Instalacao:
    repositorio: Path

    @property
    def harness(self) -> Path:
        return self.repositorio / DIRETORIO

    @property
    def arquivo_do_perfil(self) -> Path:
        return self.harness / perfil_do_repositorio.NOME

    @property
    def laco(self) -> Path:
        return self.harness / "ralph.sh"

    def perfil(self) -> perfil_do_repositorio.Perfil:
        return perfil_do_repositorio.carrega(self.arquivo_do_perfil)

    def grava(
        self, mudancas: Mapping[str, perfil_do_repositorio.Escolha | None]
    ) -> None:
        perfil_do_repositorio.grava_escolhas(self.arquivo_do_perfil, mudancas)


def acha(inicio: Path) -> Instalacao | None:
    """A instalacao do repositorio que contem `inicio`, subindo ate achar o perfil instalado."""
    inicio = inicio.resolve()
    for diretorio in (inicio, *inicio.parents):
        if (diretorio / DIRETORIO / perfil_do_repositorio.NOME).is_file():
            return Instalacao(diretorio)
    return None
