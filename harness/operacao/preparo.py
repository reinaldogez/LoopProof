"""Preparar um repositorio para o harness: propor o perfil e grava-lo onde o time escolheu.

O perfil fica so nesta maquina, dentro da instalacao e fora do `git`, ou versionado em
`.loopproof/`, para o time revisar e todos rodarem o mesmo. Nao ha padrao: quem instala escolhe,
porque ha time em que nem todos usam o laco.

Uso, pelo comando do pacote:
    loopproof propor <repositorio> <pasta-de-saida> [--modelo <modelo>] [--sem-agente]

`propor` grava os tres arquivos na pasta de saida — nunca no repositorio — e sai com 0 quando a
proposta veio do agente, ou com 3 quando ficaram os modelos com o descoberto, dizendo por que.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from enum import Enum
from pathlib import Path

from operacao import proposta
from operacao.descoberta import descobre

HARNESS = Path(__file__).resolve().parents[1]
SAIDA_SEM_PROPOSTA = 3


class Lugar(Enum):
    LOCAL = "local"
    VERSIONADO = "versionado"


PASTAS = {
    Lugar.LOCAL: Path(".claude") / "harness" / "perfil-local",
    Lugar.VERSIONADO: Path(".loopproof"),
}


def pasta_do_perfil(raiz: Path, lugar: Lugar) -> Path:
    return raiz / PASTAS[lugar]


def grava(raiz: Path, arquivos: proposta.Arquivos, lugar: Lugar) -> str:
    """Grava os tres arquivos no lugar escolhido; devolve o motivo quando nao grava.

    O perfil local e do harness e sai quando o time passa a versionar. O versionado e do time:
    ele so sai pelo `git`, por alguem do time, e nunca por esta janela.
    """
    motivo = proposta.confere(arquivos)
    if motivo:
        return motivo
    versionado = pasta_do_perfil(raiz, Lugar.VERSIONADO)
    local = pasta_do_perfil(raiz, Lugar.LOCAL)
    if lugar is Lugar.LOCAL and (versionado / "perfil.sh").is_file():
        return (
            "o repositorio ja versiona o perfil em .loopproof/; para ficar so nesta maquina, "
            "alguem do time tira a pasta do git antes"
        )
    if lugar is Lugar.VERSIONADO and local.is_dir():
        shutil.rmtree(local)
    arquivos.grava(pasta_do_perfil(raiz, lugar))
    return ""


def instalador() -> Path | None:
    """O instalador ao lado desta tela: existe no clone e no pacote, nao na instalacao."""
    casca = HARNESS / "instalar.sh"
    return casca if casca.is_file() else None


def le_arquivos(pasta: Path) -> proposta.Arquivos:
    return proposta.Arquivos(
        *(
            (pasta / nome).read_bytes().decode("utf-8", "replace")
            for nome in proposta.ARQUIVOS
        )
    )


def main_propor(argv: list[str]) -> int:
    leitor = argparse.ArgumentParser(prog="loopproof propor")
    leitor.add_argument("repositorio", type=Path)
    leitor.add_argument("saida", type=Path)
    leitor.add_argument("--modelo", default="")
    leitor.add_argument("--sem-agente", action="store_true")
    opcoes = leitor.parse_args(argv)
    descoberta = descobre(opcoes.repositorio)
    for fato in descoberta.fatos():
        print(f"propor: {fato}", file=sys.stderr)
    if opcoes.sem_agente:
        motivo = "proposta dispensada por quem instala"
        arquivos = None
    else:
        feita = proposta.propoe(opcoes.repositorio, descoberta, opcoes.modelo)
        motivo, arquivos = feita.motivo, feita.arquivos
    if arquivos is None:
        proposta.modelos(descoberta).grava(opcoes.saida)
        print(f"propor: sem proposta do agente — {motivo}", file=sys.stderr)
        print(
            "propor: ficaram os modelos com o que a descoberta achou", file=sys.stderr
        )
        return SAIDA_SEM_PROPOSTA
    arquivos.grava(opcoes.saida)
    print("propor: proposta do agente gravada", file=sys.stderr)
    return 0
