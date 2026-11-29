"""A tela de operacao: a logica sem janela, e a aba de modelos com o Qt fora da tela."""

from __future__ import annotations

import os
from pathlib import Path

import perfil
import pytest

from operacao import modelos
from operacao.instalacao import Instalacao, acha

RAIZ = Path(__file__).resolve().parents[2]
PERFIL_DO_FIXTURE = RAIZ / "fixture" / "perfis" / "speckit.perfil.sh"


@pytest.fixture
def instalacao(tmp_path: Path) -> Instalacao:
    harness = tmp_path / "consumidor" / ".claude" / "harness"
    harness.mkdir(parents=True)
    texto = PERFIL_DO_FIXTURE.read_text(encoding="utf-8")
    (harness / "perfil.sh").write_text(texto, encoding="utf-8", newline="\n")
    return Instalacao(tmp_path / "consumidor")


def test_a_instalacao_e_achada_de_qualquer_ponto_dentro_do_repositorio(
    instalacao: Instalacao,
) -> None:
    dentro = instalacao.repositorio / "src" / "Prova.Nucleo"
    dentro.mkdir(parents=True)
    assert acha(dentro) == Instalacao(instalacao.repositorio.resolve())
    assert acha(instalacao.harness) == Instalacao(instalacao.repositorio.resolve())


def test_fora_de_um_repositorio_instalado_nao_ha_instalacao(tmp_path: Path) -> None:
    assert acha(tmp_path) is None


def test_as_tres_ferramentas_mostram_o_modelo_do_perfil(instalacao: Instalacao) -> None:
    atuais = modelos.ferramentas(instalacao.perfil())
    assert [(f.variavel, f.modelo) for f in atuais] == [
        ("PERFIL_MODELO_LACO", "claude-opus-5-5"),
        ("PERFIL_MODELO_REVISOR_SEGURANCA", "claude-opus-5-5"),
        ("PERFIL_MODELO_REVISOR_TAREFA", "claude-sonnet-5-5"),
    ]


def test_so_o_que_mudou_e_gravado(instalacao: Instalacao) -> None:
    atuais = modelos.ferramentas(instalacao.perfil())
    escolhidos = {
        "PERFIL_MODELO_LACO": "claude-opus-5-5",
        "PERFIL_MODELO_REVISOR_SEGURANCA": "  ",
        "PERFIL_MODELO_REVISOR_TAREFA": " claude-haiku-5-5 ",
    }
    assert modelos.mudancas(atuais, escolhidos) == {
        "PERFIL_MODELO_REVISOR_TAREFA": "claude-haiku-5-5"
    }


def test_gravar_pela_instalacao_muda_o_que_o_laco_vai_ler(
    instalacao: Instalacao,
) -> None:
    instalacao.grava({"PERFIL_MODELO_LACO": "claude-sonnet-5-5"})
    assert instalacao.perfil().modelo_laco == "claude-sonnet-5-5"
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert texto.startswith(PERFIL_DO_FIXTURE.read_text(encoding="utf-8").rstrip("\n"))
    assert perfil.escolhas(texto) == {"PERFIL_MODELO_LACO": "claude-sonnet-5-5"}


def test_a_aba_de_modelos_grava_a_escolha_no_perfil(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_modelos import AbaModelos

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaModelos(instalacao)
    assert aba.campos["PERFIL_MODELO_REVISOR_TAREFA"].currentText() == (
        "claude-sonnet-5-5"
    )
    aba.campos["PERFIL_MODELO_REVISOR_TAREFA"].setCurrentText("claude-haiku-5-5")
    aba.grava()
    assert instalacao.perfil().modelo_revisor_tarefa == "claude-haiku-5-5"
    assert "PERFIL_MODELO_REVISOR_TAREFA = claude-haiku-5-5" in aba.situacao.text()
    aba.grava()
    assert aba.situacao.text() == "Nada mudou."
