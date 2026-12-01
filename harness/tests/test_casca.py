"""Qual `bash` roda os comandos, em especial no Windows aberto fora do Git Bash."""

from __future__ import annotations

from pathlib import Path

import pytest

import casca


@pytest.fixture
def git_for_windows(tmp_path: Path) -> Path:
    raiz = tmp_path / "Git"
    for relativo in ("cmd/git.exe", "usr/bin/bash.exe", "bin/bash.exe"):
        (raiz / relativo).parent.mkdir(parents=True, exist_ok=True)
        (raiz / relativo).write_bytes(b"")
    return raiz


def _caminho_de_busca(
    monkeypatch: pytest.MonkeyPatch, achados: dict[str, str | None]
) -> None:
    monkeypatch.setattr(casca, "BASH", None)
    monkeypatch.setattr(casca.os, "name", "nt")
    monkeypatch.setattr(casca.shutil, "which", lambda nome: achados.get(nome))


@pytest.mark.parametrize(
    "lancador",
    [
        r"C:\WINDOWS\system32\bash.EXE",
        r"C:\Users\A\AppData\Local\Microsoft\WindowsApps\bash.exe",
    ],
)
def test_o_lancador_do_wsl_cede_ao_bash_do_git(
    monkeypatch: pytest.MonkeyPatch, git_for_windows: Path, lancador: str
) -> None:
    _caminho_de_busca(
        monkeypatch, {"bash": lancador, "git": str(git_for_windows / "cmd" / "git.exe")}
    )
    assert casca.interpretador() == str(git_for_windows / "bin" / "bash.exe")


def test_sem_bash_no_caminho_vale_o_do_git_tambem_pelo_mingw(
    monkeypatch: pytest.MonkeyPatch, git_for_windows: Path
) -> None:
    git = git_for_windows / "mingw64" / "bin" / "git.exe"
    git.parent.mkdir(parents=True)
    git.write_bytes(b"")
    _caminho_de_busca(monkeypatch, {"bash": None, "git": str(git)})
    assert casca.interpretador() == str(git_for_windows / "bin" / "bash.exe")


def test_o_bash_do_caminho_de_busca_vale_quando_e_um_bash(
    monkeypatch: pytest.MonkeyPatch, git_for_windows: Path
) -> None:
    proprio = r"C:\msys64\usr\bin\bash.exe"
    _caminho_de_busca(
        monkeypatch, {"bash": proprio, "git": str(git_for_windows / "cmd" / "git.exe")}
    )
    assert casca.interpretador() == proprio


def test_o_declarado_vale_antes_de_tudo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(casca, "BASH", "/opt/bash")
    assert casca.interpretador() == "/opt/bash"


def test_o_lancador_achado_na_pasta_atual_tambem_cede(
    monkeypatch: pytest.MonkeyPatch, git_for_windows: Path, tmp_path: Path
) -> None:
    # Sem a variavel que desliga a busca na pasta atual, o Windows devolve `.\bash.EXE` quem
    # roda de `system32`; o caminho relativo nao pode esconder o lancador.
    sistema = tmp_path / "WINDOWS" / "system32"
    sistema.mkdir(parents=True)
    monkeypatch.chdir(sistema)
    _caminho_de_busca(
        monkeypatch,
        {"bash": "bash.EXE", "git": str(git_for_windows / "cmd" / "git.exe")},
    )
    assert casca.interpretador() == str(git_for_windows / "bin" / "bash.exe")


def test_a_busca_na_pasta_atual_fica_desligada_no_windows() -> None:
    if casca.os.name != "nt":
        pytest.skip("so o Windows procura executavel na pasta atual")
    assert casca.os.environ.get("NoDefaultCurrentDirectoryInExePath") == "1"
