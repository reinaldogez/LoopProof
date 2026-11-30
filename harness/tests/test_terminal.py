"""O terminal do comando do sistema: o comando aparece e so roda depois da confirmacao."""

from __future__ import annotations

import pytest

from operacao import terminal

COMANDO = "winget install gitleaks"


def test_no_windows_o_comando_espera_a_tecla() -> None:
    linha = terminal.linha_de_comando(COMANDO, "windows")
    assert isinstance(linha, str)
    assert linha.startswith('cmd /c start "LoopProof" cmd /k')
    assert linha.index("pause") < linha.rindex(COMANDO)


def test_no_macos_o_terminal_le_a_confirmacao_antes() -> None:
    linha = terminal.linha_de_comando("brew install gitleaks", "macos")
    assert isinstance(linha, list) and linha[0] == "osascript"
    roteiro = linha[2]
    assert roteiro.index("read -r") < roteiro.rindex("brew install gitleaks")


def test_sem_terminal_conhecido_nada_abre(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal.shutil, "which", lambda nome: None)
    assert terminal.linha_de_comando(COMANDO, "linux") is None
    monkeypatch.setattr(terminal, "sistema", lambda: "linux")
    assert "nao achei um terminal" in terminal.abre(COMANDO)
