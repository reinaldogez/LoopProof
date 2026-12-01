"""O progresso de uma feature, fase a fase, e o resumo que a aba Rodar mostra dele."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import progresso
from estado import Estado, caminho
from operacao import rodada
from operacao.instalacao import Instalacao
from tarefas import le_fila

RAIZ = Path(__file__).resolve().parents[2]
FILA = (
    RAIZ
    / "fixture"
    / "consumidor"
    / "speckit"
    / "specs"
    / "001-calculadora"
    / "tasks.md"
)
PERFIL_DO_FIXTURE = RAIZ / "fixture" / "perfis" / "speckit.perfil.sh"


def _marcada(texto: str, *ids: str) -> str:
    for id_tarefa in ids:
        texto = texto.replace(f"- [ ] {id_tarefa} ", f"- [X] {id_tarefa} ")
    return texto


def test_a_fila_nova_comeca_na_primeira_fase() -> None:
    lido = progresso.calcula(le_fila(FILA.read_text(encoding="utf-8")), (), ())
    assert len(lido.fases) == 9
    assert lido.linha() == (
        "Fase 1 de 9 (Setup) · 0 de 11 tarefas concluídas · "
        "faltam 11: 11 do laço, 0 manuais"
    )


def test_manual_e_bloqueada_nao_seguram_a_fase_mas_contam_no_que_falta() -> None:
    texto = _marcada(FILA.read_text(encoding="utf-8"), "T001", "T002")
    lido = progresso.calcula(le_fila(texto), {"T003"}, {"T004"})
    fase_3 = lido.fases[2]
    assert (fase_3.manuais, fase_3.bloqueadas, fase_3.fechada_para_o_laco) == (
        1,
        1,
        True,
    )
    assert lido.linha() == (
        "Fase 4 de 9 (User Story 2) · 2 de 11 tarefas concluídas · "
        "faltam 9: 8 do laço, 1 manual · 1 bloqueada"
    )
    assert [f.numero for f in lido.abertas_para_o_laco()] == [4, 5, 6, 7, 8, 9]


def test_cada_fase_mostra_quanto_falta_e_o_checkpoint() -> None:
    texto = _marcada(FILA.read_text(encoding="utf-8"), "T001", "T003")
    linhas = progresso.calcula(le_fila(texto), (), ()).linhas_das_fases()
    assert linhas[0] == "✔ Fase 1: Setup (Shared Infrastructure) — 1 de 1"
    assert linhas[3].startswith("○ Fase 3: User Story 1 - Triplicar pelo fator certo")
    assert linhas[3].endswith("— 1 de 2")
    assert linhas[4] == (
        "    **Checkpoint**: At this point, User Story 1 should be fully functional and "
        "testable independently"
    )


def test_a_fase_so_com_manual_aberta_fica_marcada_a_parte() -> None:
    texto = _marcada(FILA.read_text(encoding="utf-8"), "T001")
    linhas = progresso.calcula(le_fila(texto), {"T002"}, ()).linhas_das_fases()
    assert linhas[1].startswith("· Fase 2: Foundational")
    assert linhas[1].endswith("— 0 de 1 (1 manual)")


def test_a_feature_inteira_feita_nao_tem_fase_atual() -> None:
    texto = FILA.read_text(encoding="utf-8").replace("- [ ] T", "- [X] T")
    lido = progresso.calcula(le_fila(texto), (), ())
    assert lido.atual() is None
    assert lido.linha() == (
        "Nada mais para o laço nesta feature · 11 de 11 tarefas concluídas"
    )


def test_os_manuais_do_perfil_valem_so_na_feature_que_nomeiam() -> None:
    assert progresso.manuais_da_feature(
        ["001-calculadora/T003", "002-relatorio/T001"], "001-calculadora"
    ) == frozenset({"T003"})


@pytest.fixture
def instalacao(tmp_path: Path) -> Instalacao:
    raiz = tmp_path / "consumidor"
    harness = raiz / ".claude" / "harness"
    harness.mkdir(parents=True)
    texto = PERFIL_DO_FIXTURE.read_text(encoding="utf-8")
    texto += 'PERFIL_MANUAL=("001-calculadora/T002" "002-relatorio/T003")\n'
    (harness / "perfil.sh").write_text(texto, encoding="utf-8", newline="\n")
    feature = raiz / "specs" / "001-calculadora"
    feature.mkdir(parents=True)
    (feature / "tasks.md").write_text(
        _marcada(FILA.read_text(encoding="utf-8"), "T001"), encoding="utf-8"
    )
    estado = Estado.carrega(caminho(raiz, "001-calculadora"))
    estado.grava("T003", estado="bloqueada", tentativas=3, bloqueio="motivo")
    return Instalacao(raiz)


def test_o_resumo_le_fila_perfil_e_estado(instalacao: Instalacao) -> None:
    lido = rodada.resumo(instalacao, "specs/001-calculadora")
    assert lido.linha == (
        "Fase 3 de 9 (User Story 1) · 1 de 11 tarefas concluídas · "
        "faltam 10: 9 do laço, 1 manual · 1 bloqueada"
    )
    assert len(lido.fases) == 9 + 8


def test_o_resumo_diz_quando_nao_ha_feature_ou_fila_legivel(
    instalacao: Instalacao,
) -> None:
    assert "Nenhuma feature" in rodada.resumo(instalacao, "").linha
    assert "Não consegui ler" in rodada.resumo(instalacao, "specs/999-nada").linha
    fora = instalacao.repositorio / "specs" / "001-calculadora" / "tasks.md"
    fora.write_text("- [ ] sem id\n", encoding="utf-8")
    assert (
        "não segue o template"
        in rodada.resumo(instalacao, "specs/001-calculadora").linha
    )


def test_o_commit_e_o_bloqueio_mudam_a_fila_e_o_resto_nao() -> None:
    assert rodada.mudou_a_fila("  ✓ Acrescenta Calculadora.Metade")
    assert rodada.mudou_a_fila("ralph: tarefa bloqueada — desbloqueio é humano:")
    assert not rodada.mudou_a_fila("ralph: iteração 2 de 8")


def test_a_aba_rodar_mostra_o_progresso_e_atualiza_no_commit(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_rodar import AbaRodar

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaRodar(instalacao)
    assert aba.progresso.text().startswith("Fase 3 de 9 (User Story 1) · 1 de 11")
    assert aba.fases.isHidden()
    aba.ver_fases.setChecked(True)
    assert not aba.fases.isHidden()
    assert "Fase 2: Foundational" in aba.fases.text()

    fila = instalacao.repositorio / "specs" / "001-calculadora" / "tasks.md"
    fila.write_text(
        _marcada(fila.read_text(encoding="utf-8"), "T004"), encoding="utf-8"
    )
    aba.acompanha("ralph: iteração 1 de 8")
    assert "1 de 11" in aba.progresso.text()
    aba.acompanha("  ✓ Corrige Triplicar")
    assert aba.progresso.text().startswith("Fase 4 de 9 (User Story 2) · 2 de 11")


# ---- rodar ate ----------------------------------------------------------------------------


def test_o_teto_e_tres_sessoes_por_tarefa_que_o_pedido_alcanca(
    instalacao: Instalacao,
) -> None:
    lido = rodada.resumo(instalacao, "specs/001-calculadora").lido
    assert lido is not None
    # Executaveis: T004 a T011; T002 e manual e T003 esta bloqueada.
    assert lido.executaveis == 8
    assert rodada.teto_automatico(lido, rodada.ATE_FASES, 1) == 3
    assert rodada.teto_automatico(lido, rodada.ATE_FASES, 2) == 9
    assert rodada.teto_automatico(lido, rodada.ATE_TAREFAS, 5) == 15
    assert rodada.teto_automatico(lido, rodada.ATE_TAREFAS, 50) == 24
    assert rodada.teto_automatico(lido, rodada.ATE_FEATURE, 1) == 24
    assert rodada.teto_automatico(None, rodada.ATE_FASES, 1) == rodada.TETO_PADRAO


def test_sem_nada_para_o_laco_o_teto_fica_em_uma_sessao() -> None:
    texto = FILA.read_text(encoding="utf-8").replace("- [ ] T", "- [X] T")
    lido = progresso.calcula(le_fila(texto), (), ())
    assert rodada.teto_automatico(lido, rodada.ATE_FEATURE, 1) == 1


def test_o_pedido_vira_opcao_do_laco_e_a_feature_inteira_nao() -> None:
    assert rodada.Pedido("", 9, ate=rodada.ATE_FASES, quantas=2).opcoes() == [
        "--ate-fases",
        "2",
    ]
    assert rodada.Pedido("", 9, ate=rodada.ATE_TAREFAS, quantas=4).opcoes() == [
        "--ate-tarefas",
        "4",
    ]
    assert rodada.Pedido("", 9, ate=rodada.ATE_FEATURE, quantas=4).opcoes() == []


def test_a_frase_do_pedido_concorda_com_o_numero() -> None:
    assert rodada.descreve_ate(rodada.ATE_FASES, 1) == "o fim de 1 fase"
    assert rodada.descreve_ate(rodada.ATE_FASES, 3) == "o fim de 3 fases"
    assert rodada.descreve_ate(rodada.ATE_TAREFAS, 1) == "1 tarefa"
    assert rodada.descreve_ate(rodada.ATE_FEATURE, 7) == "a feature acabar"


def test_a_aba_rodar_pede_ate_o_fim_de_uma_fase_e_mostra_o_teto(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_rodar import AbaRodar

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaRodar(instalacao)
    assert aba.ate.currentData() == rodada.ATE_FASES
    assert aba.quantas.value() == 1
    assert aba.teto.text() == "teto de 3 sessões"
    assert "teto de 3 sessões" in aba.sobre_rodar_ate.toolTip()
    assert "manual e bloqueada ficam para uma pessoa" in aba.sobre_rodar_ate.toolTip()
    pedido = aba.pedido()
    assert (pedido.ate, pedido.quantas, pedido.iteracoes) == (rodada.ATE_FASES, 1, 3)

    aba.ate.setCurrentIndex(aba.ate.findData(rodada.ATE_FEATURE))
    assert not aba.quantas.isEnabled()
    assert aba.teto.text() == "teto de 24 sessões"
    assert "teto de 24 sessões" in aba.sobre_rodar_ate.toolTip()
