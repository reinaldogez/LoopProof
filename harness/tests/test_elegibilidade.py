"""Qual tarefa o laco executa, pelas regras de ordem do Spec Kit (D3, opcao B)."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from elegibilidade import Desfecho, Selecao, seleciona
from estado import BLOQUEADA, EM_ANDAMENTO, Estado
from tarefas import le_fila

ObtemFila = Callable[[str, str], str]


def marca(texto: str, *ids: str) -> str:
    for id_tarefa in ids:
        texto = re.sub(
            rf"^- \[ \] {id_tarefa} ", f"- [X] {id_tarefa} ", texto, flags=re.MULTILINE
        )
    return texto


@pytest.fixture
def referencia(fila_do_fixture: ObtemFila) -> str:
    return fila_do_fixture("speckit", "001-calculadora")


@pytest.fixture
def em_andamento(fila_do_fixture: ObtemFila) -> str:
    return fila_do_fixture("speckit-sem-testes", "001-operacoes")


def escolhe(
    texto: str,
    tmp_path: Path,
    bloqueadas: tuple[str, ...] = (),
    manuais: frozenset[str] = frozenset(),
) -> Selecao:
    estado = Estado(tmp_path / "estado.json")
    for id_tarefa in bloqueadas:
        estado.grava(
            id_tarefa, estado=BLOQUEADA, tentativas=3, bloqueio=f"motivo de {id_tarefa}"
        )
    return seleciona(le_fila(texto), estado, manuais)


def test_fila_nova_comeca_pela_primeira_aberta(referencia: str, tmp_path: Path) -> None:
    selecao = escolhe(referencia, tmp_path)

    assert selecao.desfecho is Desfecho.EXECUTAR and selecao.tarefa is not None
    assert selecao.tarefa.id == "T001"


def test_bloqueada_na_fase_fundamental_para_tudo(
    referencia: str, tmp_path: Path
) -> None:
    selecao = escolhe(marca(referencia, "T001"), tmp_path, bloqueadas=("T002",))

    assert selecao.desfecho is Desfecho.PARADA
    assert selecao.bloqueios == {"T002": "motivo de T002"}


def test_desbloqueada_volta_a_ser_a_da_vez(referencia: str, tmp_path: Path) -> None:
    fila = le_fila(marca(referencia, "T001"))
    estado = Estado(tmp_path / "estado.json")
    estado.grava("T002", estado=BLOQUEADA, tentativas=3, bloqueio="motivo")
    assert seleciona(fila, estado, frozenset()).desfecho is Desfecho.PARADA

    estado.desbloqueia("T002")

    selecao = seleciona(fila, Estado.carrega(tmp_path / "estado.json"), frozenset())
    assert selecao.desfecho is Desfecho.EXECUTAR and selecao.tarefa is not None
    assert selecao.tarefa.id == "T002"


def test_bloqueada_com_a_proxima_da_mesma_historia_para(
    referencia: str, tmp_path: Path
) -> None:
    selecao = escolhe(marca(referencia, "T001", "T002"), tmp_path, bloqueadas=("T003",))

    assert selecao.desfecho is Desfecho.PARADA


def test_proxima_paralela_de_outra_historia_passa_a_frente(
    referencia: str, tmp_path: Path
) -> None:
    selecao = escolhe(
        marca(referencia, "T001", "T002", "T003"), tmp_path, bloqueadas=("T004",)
    )

    assert selecao.desfecho is Desfecho.EXECUTAR and selecao.tarefa is not None
    assert selecao.tarefa.id == "T005"
    assert [t.id for t in selecao.impedidas] == ["T004"]


def test_proxima_que_cita_a_bloqueada_nao_passa(
    referencia: str, tmp_path: Path
) -> None:
    texto = marca(referencia, "T001", "T002", "T003")
    texto = re.sub(
        r"^(- \[ \] T005 .*)$", r"\1 (depends on T004)", texto, flags=re.MULTILINE
    )

    selecao = escolhe(texto, tmp_path, bloqueadas=("T004",))

    assert selecao.desfecho is Desfecho.PARADA
    assert "depende de T004" in selecao.motivo


def test_so_manuais_abertas_e_fila_concluida(referencia: str, tmp_path: Path) -> None:
    manuais = frozenset({"T007", "T008", "T009", "T010", "T011"})
    texto = marca(referencia, "T001", "T002", "T003", "T004", "T005", "T006")

    selecao = escolhe(texto, tmp_path, manuais=manuais)

    assert selecao.desfecho is Desfecho.CONCLUIDA
    assert [t.id for t in selecao.impedidas] == ["T007", "T008", "T009", "T010", "T011"]


def test_manual_na_frente_de_tarefa_sem_historia_encerra(
    em_andamento: str, tmp_path: Path
) -> None:
    texto = marca(em_andamento, "T003", "T004", "T005")

    selecao = escolhe(texto, tmp_path, manuais=frozenset({"T006"}))

    assert selecao.desfecho is Desfecho.CONCLUIDA
    assert [t.id for t in selecao.impedidas] == ["T006"]


def test_espaco_reservado_e_pulado_e_a_convergencia_e_escolhida(
    em_andamento: str, tmp_path: Path
) -> None:
    texto = marca(em_andamento, "T003", "T004", "T005", "T006")

    selecao = escolhe(texto, tmp_path)

    assert selecao.tarefa is not None and selecao.tarefa.id == "T007"


def test_tarefa_em_andamento_e_retomada_antes_de_escolher(
    referencia: str, tmp_path: Path
) -> None:
    estado = Estado(tmp_path / "estado.json")
    estado.grava("T005", estado=EM_ANDAMENTO)

    selecao = seleciona(le_fila(referencia), estado, frozenset())

    assert selecao.tarefa is not None and selecao.tarefa.id == "T005"


def test_fila_toda_marcada_e_concluida(tmp_path: Path) -> None:
    selecao = escolhe("## Phase 1: Setup\n\n- [X] T001 feito\n", tmp_path)

    assert selecao.desfecho is Desfecho.CONCLUIDA and not selecao.impedidas


def test_proxima_que_cita_arquivo_da_bloqueada_nao_passa(
    referencia: str, tmp_path: Path
) -> None:
    texto = marca(referencia, "T001", "T002", "T003")
    texto = texto.replace(
        "em tests/Prova.Tests.Unit/QuadruplicarTests.cs,",
        "em tests/Prova.Tests.Unit/QuadruplicarTests.cs e src/Prova.Nucleo/Calculadora.cs,",
    )

    selecao = escolhe(texto, tmp_path, bloqueadas=("T004",))

    assert selecao.desfecho is Desfecho.PARADA
    assert "src/Prova.Nucleo/Calculadora.cs" in selecao.motivo
    assert "T004 tambem cita" in selecao.motivo


def test_arquivo_em_comum_com_tarefa_manual_nao_segura(
    referencia: str, tmp_path: Path
) -> None:
    texto = marca(referencia, *(f"T00{n}" for n in range(1, 7)))
    manuais = frozenset({"T007", "T008", "T009", "T010"})

    selecao = escolhe(texto, tmp_path, manuais=manuais)

    assert selecao.desfecho is Desfecho.EXECUTAR and selecao.tarefa is not None
    assert selecao.tarefa.id == "T011"


def test_diretorio_citado_contem_o_arquivo_citado(tmp_path: Path) -> None:
    texto = (
        "## Phase 3: User Story 1 - A (Priority: P1)\n\n"
        "- [ ] T001 [US1] Reorganizar src/Nucleo/\n\n"
        "## Phase 4: User Story 2 - B (Priority: P2)\n\n"
        "- [ ] T002 [P] [US2] Acrescentar Soma em src/Nucleo/Soma.cs\n"
    )

    selecao = escolhe(texto, tmp_path, bloqueadas=("T001",))

    assert selecao.desfecho is Desfecho.PARADA
    assert "src/Nucleo/Soma.cs" in selecao.motivo
