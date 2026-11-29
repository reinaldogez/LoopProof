"""O marcador de turno: qual tarefa o turno executa e qual sessao o abriu.

Uso:
    uv run --no-project --quiet turno.py grava <arquivo> <tarefa> [sessao]

O formato e de uma linha por campo, na ordem: o id da tarefa e o id da sessao que gravou o
marcador, que pode faltar. Ele e conhecido so aqui; o laco grava por esta linha de comando, e o
portao e a revisao leem por este modulo.

O marcador e arquivo do repositorio, e o turno e de uma sessao. Qualquer conversa aberta no
mesmo diretorio herdaria a tarefa como se o turno fosse dela se o marcador nao dissesse de onde
veio. Marcador sem sessao registrada nao pertence a ninguem: e o que uma instalacao nova
encontra quando a anterior o deixou no meio de um turno, e ele le como tarefa sem dono.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

NOME = ".turn-task"


@dataclass(frozen=True)
class Turno:
    tarefa: str
    sessao: str = ""


def le(arquivo: Path) -> Turno | None:
    if not arquivo.is_file():
        return None
    linhas = arquivo.read_text(encoding="utf-8", errors="replace").splitlines()
    campos = [linha.strip("\r") for linha in linhas] + ["", ""]
    return Turno(tarefa=campos[0], sessao=campos[1])


def grava(arquivo: Path, tarefa: str, sessao: str = "") -> None:
    arquivo.write_text(f"{tarefa}\n{sessao}\n", encoding="utf-8", newline="\n")


def e_meu(arquivo: Path, atual: str) -> bool:
    """O turno corrente pode reivindicar o marcador.

    Os dois casos de id ausente reivindicam, por razoes distintas que dao no mesmo lugar.
    Marcador sem dono nao tem de quem ser reivindicado, e recusa-lo o deixaria orfao para
    sempre. Sessao corrente desconhecida acontece onde o gancho e dirigido sem carga de entrada,
    e ali tratar tudo como alheio faria o portao deixar de exercer a autoridade que tem. As duas
    frouxidoes erram para o mesmo lado: o custo de reivindicar um marcador alheio e um turno a
    mais de portao, e o de recusar um proprio e uma tarefa que nunca fecha.
    """
    turno = le(arquivo)
    if turno is None or not turno.sessao or not atual:
        return True
    return turno.sessao == atual


def main(argv: list[str]) -> int:
    if len(argv) in (3, 4) and argv[0] == "grava":
        grava(Path(argv[1]), argv[2], argv[3] if len(argv) == 4 else "")
        return 0
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
