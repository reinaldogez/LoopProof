"""A regra de arquivo de planejamento no commit, que so vale com o perfil a ligando."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from nao_vazamento import confere, main, procura

NOMES = ("CLAUDE.md", ".specify", ".claude")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    raiz.mkdir()
    subprocess.run(["git", "-C", str(raiz), "init", "-q"], check=True)
    (raiz / "a.cs").write_text("class A { }\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(raiz), "add", "-A"], check=True)
    return raiz


def _rastreia(raiz: Path, caminho: str, texto: str) -> None:
    arquivo = raiz / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")
    subprocess.run(["git", "-C", str(raiz), "add", caminho], check=True)


def test_desligada_no_perfil_nao_varre_nada(repo: Path) -> None:
    _rastreia(repo, "CLAUDE.md", "contrato")
    assert confere(repo, False, NOMES)


def test_nome_rastreado_de_planejamento_vaza(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _rastreia(repo, ".specify/memory/constitution.md", "x")
    assert not confere(repo, True, NOMES)
    assert (
        "leak: nomes rastreados citam caminhos de planejamento"
        in capsys.readouterr().err
    )


def test_conteudo_que_cita_o_planejamento_vaza(repo: Path) -> None:
    _rastreia(repo, "src/b.cs", "// ver CLAUDE.md\n")
    vazamento = procura(repo, NOMES)
    assert vazamento.conteudos == ["src/b.cs"]
    assert vazamento.nomes == []


def test_ponto_do_nome_e_literal(repo: Path) -> None:
    _rastreia(repo, "src/c.cs", "// CLAUDExmd nao e o arquivo\n")
    assert not procura(repo, NOMES)


def test_regra_ligada_sem_nome_nenhum_falha_alto(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not confere(repo, True, ())
    assert "sem nenhum nome em PERFIL_NOMES_PLANEJAMENTO" in capsys.readouterr().err


def test_os_nomes_vem_do_perfil(repo: Path, tmp_path: Path) -> None:
    _rastreia(repo, "CLAUDE.md", "contrato")
    perfil = tmp_path / "perfil.sh"
    perfil.write_text(
        "PERFIL_NAO_VAZAMENTO=1\nPERFIL_NOMES_PLANEJAMENTO=('nome-que-nao-aparece')\n",
        encoding="utf-8",
    )
    assert main(["--raiz", str(repo), "--perfil", str(perfil)]) == 0
    perfil.write_text("PERFIL_NAO_VAZAMENTO=1\n", encoding="utf-8")
    assert main(["--raiz", str(repo), "--perfil", str(perfil)]) == 1
