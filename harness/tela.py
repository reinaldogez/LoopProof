# /// script
# requires-python = ">=3.12"
# dependencies = ["PySide6>=6.8"]
# ///
"""Tela de operacao do laco: escolher, mandar rodar e acompanhar, sem decorar linha de comando.

Uso:
    uv run .claude/harness/tela.py              # dentro do repositorio consumidor
    uv run harness/tela.py <repositorio>        # a partir do repositorio do harness
    uvx --from git+https://github.com/reinaldogez/LoopProof@<versao> loopproof

Fora de um repositorio instalado, a partir do pacote ou do clone, a janela abre na aba de
instalar.

A tela so le e grava o perfil instalado e chama o `ralph.sh`: quem nao quiser a tela roda o
laco direto, e o resultado e o mesmo. O PySide6 vem declarado acima, e o `uv` o baixa uma vez
para um ambiente proprio; nada entra no Python da maquina nem no repositorio do time.
"""

from __future__ import annotations

import ctypes.util
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "hooks"))
sys.path.insert(0, str(AQUI))

from operacao.instalacao import Instalacao, acha

# No Linux o Qt 6 exige uma biblioteca do sistema que muitas distribuicoes nao trazem, e sem
# ela ele aborta com uma mensagem que nao diz o que instalar.
INSTRUCAO_XCB = """\
tela: o Qt precisa da biblioteca xcb-cursor, que nao esta nesta maquina.
tela:   Debian/Ubuntu ... sudo apt install libxcb-cursor0
tela:   Fedora .......... sudo dnf install xcb-util-cursor
tela:   Arch ............ sudo pacman -S xcb-util-cursor
tela: o laco nao depende da tela: .claude/harness/ralph.sh roda igual."""


def _falta_biblioteca_do_linux() -> bool:
    if not sys.platform.startswith("linux") or os.environ.get("QT_QPA_PLATFORM"):
        return False
    return ctypes.util.find_library("xcb-cursor") is None


def _instalacao(argv: list[str]) -> Instalacao | None:
    if argv:
        return acha(Path(argv[0]))
    return acha(Path.cwd()) or acha(AQUI)


def _pasta_inicial(argv: list[str]) -> Path | None:
    """A pasta que a janela de instalar ja mostra: a passada, ou a atual se for um repositorio."""
    if argv:
        return Path(argv[0])
    return Path.cwd() if (Path.cwd() / ".git").exists() else None


def main(argv: list[str]) -> int:
    from operacao import preparo

    instalacao = _instalacao(argv)
    # A copia instalada no repositorio nao traz o instalador; so o pacote e o clone instalam.
    if instalacao is None and preparo.instalador() is None:
        print(
            "tela: nenhum harness instalado aqui — rode de dentro do repositorio consumidor, "
            "ou passe o caminho dele.",
            file=sys.stderr,
        )
        return 1
    if _falta_biblioteca_do_linux():
        print(INSTRUCAO_XCB, file=sys.stderr)
        return 1

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMainWindow

    from operacao.janela import Janela, JanelaDeInstalacao

    icone = AQUI / "operacao" / "icone.svg"
    # Sem um id proprio o Windows agrupa a janela sob o Python e mostra o icone dele. O id so
    # entra com o icone: o Windows guarda o icone da primeira janela de cada id e nao o troca
    # depois, entao uma abertura sem icone deixaria o id com o generico para sempre.
    if sys.platform == "win32" and icone.is_file():
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "loopproof.janela"
        )
    aplicacao = QApplication(sys.argv[:1])
    if icone.is_file():
        aplicacao.setWindowIcon(QIcon(str(icone)))
    janela: QMainWindow = (
        Janela(instalacao)
        if instalacao is not None
        else JanelaDeInstalacao(_pasta_inicial(argv))
    )
    janela.show()
    return aplicacao.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
