"""Abrir um terminal com o comando de instalacao do sistema, que so roda quando a pessoa confirma.

O harness nunca chama gerenciador de pacote por conta propria: o comando aparece escrito num
terminal que a pessoa ve, e roda depois que ela aperta uma tecla; fechar a janela cancela. Sem
terminal conhecido, nada roda, e quem chamou copia o comando para a pessoa.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess

from operacao.dependencias import sistema

CONFIRMA = "Vai rodar: {comando}"
CANCELA = "Feche esta janela para cancelar."


def _no_windows(comando: str) -> str:
    # O `start` abre uma janela nova do `cmd`; o `pause` espera a tecla antes do comando.
    return (
        f'cmd /c start "LoopProof" cmd /k "echo {CONFIRMA.format(comando=comando)} & '
        f'echo {CANCELA} & pause & {comando}"'
    )


def _no_bash(comando: str) -> str:
    aviso = shlex.quote(CONFIRMA.format(comando=comando))
    cancela = shlex.quote(CANCELA)
    return (
        f"echo {aviso}; echo {cancela}; "
        f"read -r -p 'Enter para rodar: ' _ && {comando}; exec bash"
    )


def linha_de_comando(comando: str, onde: str | None = None) -> list[str] | str | None:
    """O que abre o terminal neste sistema, ou `None` quando nao ha um conhecido."""
    onde = onde or sistema()
    if onde == "windows":
        return _no_windows(comando)
    if onde == "macos":
        roteiro = _no_bash(comando).replace("\\", "\\\\").replace('"', '\\"')
        return [
            "osascript",
            "-e",
            f'tell application "Terminal" to do script "{roteiro}"',
        ]
    emulador = shutil.which("x-terminal-emulator")
    if emulador is None:
        return None
    return [emulador, "-e", "bash", "-c", _no_bash(comando)]


def abre(comando: str) -> str:
    """Abre o terminal; devolve o motivo quando nao abriu."""
    linha = linha_de_comando(comando)
    if linha is None:
        return "nao achei um terminal para abrir nesta maquina"
    try:
        subprocess.Popen(linha)
    except OSError as erro:
        return f"o terminal nao abriu: {erro}"
    return ""
