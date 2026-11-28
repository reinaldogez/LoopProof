"""O estado do laco por tarefa, em JSON fora da fila."""

from __future__ import annotations

import json
from pathlib import Path

from estado import BLOQUEADA, EM_ANDAMENTO, Estado, caminho

RESUMO_DO_WINDOWS = (
    r"C:\Users\a b\src\Calculadora.cs(7,9): error CS0117: x=y nao existe"
)


def test_caminho_fica_dentro_do_diretorio_do_harness(tmp_path: Path) -> None:
    assert (
        caminho(tmp_path, "001-x")
        == tmp_path / ".claude" / "harness" / "estado" / "001-x.json"
    )


def test_ida_e_volta_preserva_barra_invertida_espaco_e_igual(tmp_path: Path) -> None:
    arquivo = caminho(tmp_path, "001-x")
    Estado.carrega(arquivo).grava(
        "T002", estado=BLOQUEADA, tentativas=3, bloqueio=RESUMO_DO_WINDOWS
    )

    relido = Estado.carrega(arquivo)
    assert relido.bloqueio_de("T002") == RESUMO_DO_WINDOWS
    assert relido.tentativas_de("T002") == 3
    assert (
        json.loads(arquivo.read_text(encoding="utf-8"))["tarefas"]["T002"]["tentativas"]
        == 3
    )


def test_escrita_nao_deixa_temporario_para_tras(tmp_path: Path) -> None:
    arquivo = caminho(tmp_path, "001-x")
    Estado.carrega(arquivo).grava("T001", estado=EM_ANDAMENTO)

    assert [p.name for p in arquivo.parent.iterdir()] == ["001-x.json"]


def test_tarefa_que_o_laco_nunca_tocou_tem_estado_vazio(tmp_path: Path) -> None:
    estado = Estado.carrega(caminho(tmp_path, "001-x"))

    assert estado.estado_de("T009") == ""
    assert estado.tentativas_de("T009") == 0


def test_tentativas_ate_o_teto_bloqueiam_com_o_resumo(tmp_path: Path) -> None:
    estado = Estado.carrega(caminho(tmp_path, "001-x"))

    assert estado.registra_tentativa("T002", "primeira", teto=3) is False
    assert estado.registra_tentativa("T002", "segunda", teto=3) is False
    assert estado.registra_tentativa("T002", RESUMO_DO_WINDOWS, teto=3) is True
    assert estado.estado_de("T002") == BLOQUEADA
    assert estado.bloqueio_de("T002") == RESUMO_DO_WINDOWS


def test_sair_do_bloqueio_apaga_o_motivo_junto(tmp_path: Path) -> None:
    arquivo = caminho(tmp_path, "001-x")
    estado = Estado.carrega(arquivo)
    estado.grava("T002", estado=BLOQUEADA, bloqueio="motivo velho")
    estado.grava("T002", estado=EM_ANDAMENTO, tentativas=0)

    assert Estado.carrega(arquivo).bloqueio_de("T002") == ""
