"""Se o portao instalado vai verificar alguma coisa, e o que a aba Rodar faz quando nao vai."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from operacao import prontidao
from operacao.instalacao import Instalacao
from perfil import Perfil

RAIZ = Path(__file__).resolve().parents[2]
PERFIL_DO_FIXTURE = RAIZ / "fixture" / "perfis" / "speckit.perfil.sh"
SUITE = "tests/Unit/Unit.csproj"


def _arquivo(raiz: Path, relativo: str) -> None:
    caminho = raiz / relativo
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("<Project />\n", encoding="utf-8")


@pytest.fixture
def dotnet(tmp_path: Path) -> Path:
    _arquivo(tmp_path, "Prova.slnx")
    _arquivo(tmp_path, SUITE)
    return tmp_path


def test_solution_e_suite_no_disco_deixam_o_portao_pronto(dotnet: Path) -> None:
    assert prontidao.confere(dotnet, Perfil(suites=(SUITE,))).pronta


def test_sem_solution_o_portao_nao_verifica_nada(tmp_path: Path) -> None:
    _arquivo(tmp_path, "package.json")
    conferida = prontidao.confere(
        tmp_path, Perfil(portao=("npm run build",), suites_modo="nenhuma")
    )
    assert conferida.motivos == (prontidao.SEM_ALVO,)
    assert conferida.aviso().startswith("O portão não vai verificar nada:")


def test_o_projeto_isolado_basta_como_alvo(tmp_path: Path) -> None:
    _arquivo(tmp_path, "src/App/App.csproj")
    assert prontidao.confere(tmp_path, Perfil(suites_modo="nenhuma")).pronta


def test_projeto_dentro_da_instalacao_nao_conta_como_alvo(tmp_path: Path) -> None:
    _arquivo(tmp_path, ".claude/harness/corpus/Caso.csproj")
    conferida = prontidao.confere(tmp_path, Perfil(suites_modo="nenhuma"))
    assert conferida.motivos == (prontidao.SEM_ALVO,)


def test_sem_suite_declarada_o_portao_retem_todo_turno(dotnet: Path) -> None:
    assert prontidao.confere(dotnet, Perfil()).motivos == (prontidao.SEM_SUITE,)


def test_ausencia_de_suite_declarada_e_escolha_e_nao_falta(dotnet: Path) -> None:
    assert prontidao.confere(dotnet, Perfil(suites_modo="nenhuma")).pronta


def test_suite_que_nao_existe_no_disco_e_dita_pelo_nome(dotnet: Path) -> None:
    conferida = prontidao.confere(
        dotnet, Perfil(suites=(SUITE, "tests/Api/Api.csproj"))
    )
    assert len(conferida.motivos) == 1
    assert "tests/Api/Api.csproj" in conferida.motivos[0]
    assert SUITE not in conferida.motivos[0]


def test_os_dois_motivos_aparecem_juntos(tmp_path: Path) -> None:
    assert prontidao.confere(tmp_path, Perfil()).motivos == (
        prontidao.SEM_ALVO,
        prontidao.SEM_SUITE,
    )


def test_no_modo_so_o_laco_o_portao_nao_roda_por_escolha(tmp_path: Path) -> None:
    assert prontidao.confere(tmp_path, Perfil(so_laco=True)).pronta


# ---- commit direto na branch principal ----------------------------------------------------


def _git(raiz: Path, *argumentos: str) -> None:
    subprocess.run(
        ["git", "-C", str(raiz), *argumentos], capture_output=True, check=True
    )


def _repo_na(raiz: Path, branch: str) -> Path:
    raiz.mkdir(parents=True, exist_ok=True)
    _git(raiz, "init", "-q", "-b", branch)
    return raiz


@pytest.mark.parametrize("branch", ["main", "master"])
def test_na_principal_no_modo_atual_avisa(tmp_path: Path, branch: str) -> None:
    raiz = _repo_na(tmp_path, branch)
    aviso = prontidao.commita_na_principal(raiz, Perfil())
    assert f"direto na {branch}" in aviso
    assert "Regras de commit" in aviso


def test_a_principal_do_remoto_tambem_avisa(tmp_path: Path) -> None:
    raiz = _repo_na(tmp_path, "trunk")
    _git(raiz, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    assert "direto na trunk" in prontidao.commita_na_principal(raiz, Perfil())


def test_outra_branch_nao_avisa(tmp_path: Path) -> None:
    raiz = _repo_na(tmp_path, "001-catalogo")
    assert prontidao.commita_na_principal(raiz, Perfil()) == ""


def test_branch_propria_do_laco_nao_avisa(tmp_path: Path) -> None:
    raiz = _repo_na(tmp_path, "main")
    assert prontidao.commita_na_principal(raiz, Perfil(branch="feature")) == ""


def test_principal_protegida_nao_avisa_porque_a_rodada_nem_comeca(
    tmp_path: Path,
) -> None:
    raiz = _repo_na(tmp_path, "main")
    perfil = Perfil(branches_protegidas=("main",))
    assert prontidao.commita_na_principal(raiz, perfil) == ""


def test_fora_de_um_repositorio_nao_avisa(tmp_path: Path) -> None:
    assert prontidao.commita_na_principal(tmp_path, Perfil()) == ""


# ---- a aba Rodar --------------------------------------------------------------------------


@pytest.fixture
def instalacao(tmp_path: Path) -> Instalacao:
    harness = tmp_path / "consumidor" / ".claude" / "harness"
    harness.mkdir(parents=True)
    texto = PERFIL_DO_FIXTURE.read_text(encoding="utf-8")
    (harness / "perfil.sh").write_text(texto, encoding="utf-8", newline="\n")
    (harness / "ralph.sh").write_text(
        "#!/usr/bin/env bash\necho rodou\n", encoding="utf-8", newline="\n"
    )
    return Instalacao(tmp_path / "consumidor")


@pytest.fixture
def aplicacao(monkeypatch: pytest.MonkeyPatch) -> object:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_a_aba_rodar_avisa_e_nao_inicia_sem_confirmacao(
    instalacao: Instalacao, aplicacao: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    from operacao.aba_rodar import AbaRodar

    aba = AbaRodar(instalacao)
    assert not aba.sem_portao.isHidden()
    assert prontidao.SEM_ALVO in aba.sem_portao.text()
    pedidos: list[prontidao.Prontidao] = []

    def recusa(conferida: prontidao.Prontidao) -> bool:
        pedidos.append(conferida)
        return False

    monkeypatch.setattr(aba, "confirma_sem_portao", recusa)
    aba.inicia()
    assert len(pedidos) == 1
    assert aba.iniciar.isEnabled()
    assert aba.processo.state() == aba.processo.ProcessState.NotRunning


def test_a_aba_rodar_pronta_nao_avisa_nem_pergunta(
    instalacao: Instalacao, aplicacao: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    from operacao.aba_rodar import AbaRodar

    raiz = instalacao.repositorio
    _arquivo(raiz, "Prova.slnx")
    _arquivo(raiz, "tests/Prova.Tests.Unit/Prova.Tests.Unit.csproj")
    _arquivo(raiz, "tests/Prova.Tests.Api/Prova.Tests.Api.csproj")
    aba = AbaRodar(instalacao)
    assert aba.sem_portao.isHidden()

    def nao_devia_perguntar(_conferida: prontidao.Prontidao) -> bool:
        raise AssertionError("a aba perguntou com o portao pronto")

    monkeypatch.setattr(aba, "confirma_sem_portao", nao_devia_perguntar)
    aba.inicia()
    assert aba.processo.waitForFinished(30000)


def test_ligar_o_so_o_laco_tira_o_aviso(
    instalacao: Instalacao, aplicacao: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtWidgets import QMessageBox

    from operacao.aba_rodar import AbaRodar

    aba = AbaRodar(instalacao)
    monkeypatch.setattr(
        QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes
    )
    aba.so_laco.setChecked(True)
    assert aba.sem_portao.isHidden()
    aba.so_laco.setChecked(False)
    assert not aba.sem_portao.isHidden()


def test_a_aba_rodar_avisa_o_commit_na_main_e_rele_ao_voltar(
    instalacao: Instalacao, aplicacao: object
) -> None:
    from operacao.aba_rodar import AbaRodar

    raiz = _repo_na(instalacao.repositorio, "main")
    aba = AbaRodar(instalacao)
    assert not aba.na_principal.isHidden()
    assert "direto na main" in aba.na_principal.text()
    _git(raiz, "switch", "-q", "-c", "001-catalogo")
    aba.show()
    assert aba.na_principal.isHidden()
    aba.close()
