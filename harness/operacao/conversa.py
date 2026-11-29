"""Abrir uma sessao do laco no Claude Code, para conversar sobre ela sem altera-la.

O `--fork-session` abre uma sessao nova que comeca com a conversa da escolhida: a transcricao
original, que e o registro do que o laco fez, fica intacta.
"""

from __future__ import annotations

import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


def comando(sessao: str) -> str:
    return f"claude --resume {sessao} --fork-session"


@dataclass(frozen=True)
class Terminal:
    programa: str
    argumentos: list[str]


def terminal(
    sessao: str, raiz: Path, plataforma: str = sys.platform
) -> Terminal | None:
    """Como abrir um terminal no repositorio ja com a conversa; `None` quando nao se sabe.

    Um caminho por sistema, e so: quem nao tiver o terminal esperado recebe o comando para
    colar, em vez de uma arvore de deteccao que cresce a cada maquina.
    """
    linha = comando(sessao)
    if plataforma == "win32":
        return Terminal("cmd.exe", ["/c", "start", "LoopProof", "cmd.exe", "/k", linha])
    if plataforma == "darwin":
        roteiro = f"cd {shlex.quote(str(raiz))} && {linha}"
        return Terminal(
            "osascript",
            ["-e", f'tell application "Terminal" to do script "{roteiro}"'],
        )
    emulador = shutil.which("x-terminal-emulator")
    if emulador:
        return Terminal(emulador, ["-e", "bash", "-c", f"{linha}; exec bash"])
    return None
