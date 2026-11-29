"""O pedido de uma rodada do laco: qual feature, quantas iteracoes, e a linha que o executa."""

from __future__ import annotations

import codecs
from dataclasses import dataclass
from pathlib import Path

import casca
from feature import VARIAVEL_FEATURE, FeatureNaoApontada, resolve

from operacao.instalacao import Instalacao

TETO_PADRAO = 8

# O que cada saida do `ralph.sh` quer dizer, para quem le a tela e nao o codigo do laco.
SIGNIFICADO_DA_SAIDA = {
    0: "fila concluída ou teto de iterações atingido",
    1: "a rodada parou — tarefa bloqueada, pré-condição ou erro; o motivo está acima",
    2: "ambiente: API ou infraestrutura fora; o trabalho pode estar íntegro na árvore",
}


def features(raiz: Path) -> list[str]:
    """As features do Spec Kit que tem fila, relativas a raiz, em ordem."""
    especificacoes = raiz / "specs"
    if not especificacoes.is_dir():
        return []
    return sorted(
        f"specs/{d.name}"
        for d in especificacoes.iterdir()
        if (d / "tasks.md").is_file()
    )


def feature_apontada(raiz: Path) -> str:
    """A feature que o laco usaria sem escolha, relativa a raiz; vazio quando nenhuma."""
    try:
        diretorio = resolve(raiz, {}).diretorio
    except FeatureNaoApontada:
        return ""
    try:
        return diretorio.resolve().relative_to(raiz.resolve()).as_posix()
    except ValueError:
        return diretorio.as_posix()


def significado(saida: int) -> str:
    return SIGNIFICADO_DA_SAIDA.get(saida, "saída inesperada do laço")


@dataclass(frozen=True)
class Pedido:
    feature: str
    iteracoes: int = TETO_PADRAO

    def programa(self) -> str:
        return casca.interpretador()

    def argumentos(self, instalacao: Instalacao) -> list[str]:
        return [instalacao.laco.as_posix(), str(self.iteracoes)]

    def ambiente(self) -> dict[str, str]:
        """A feature viaja pela variavel do Spec Kit: nada e escrito no repositorio."""
        return {VARIAVEL_FEATURE: self.feature} if self.feature else {}


class Decodificador:
    """Texto da saida do laco a partir de pedacos de bytes que podem cortar um caractere."""

    def __init__(self) -> None:
        self._interno = codecs.getincrementaldecoder("utf-8")(errors="replace")

    def texto(self, pedaco: bytes) -> str:
        # O `\r` sai sozinho, e nao so o par `\r\n`: o par pode chegar partido entre dois
        # pedacos, e o laco nao usa retorno de carro para redesenhar linha.
        return self._interno.decode(pedaco).replace("\r", "")
