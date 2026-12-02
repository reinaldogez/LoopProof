"""O estado do laco por tarefa, em JSON fora da fila."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from estado import (
    BLOQUEADA,
    EM_ANDAMENTO,
    LIMITE_DE_USO,
    Estado,
    base_do_log,
    caminho,
)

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


def test_o_log_de_uma_sessao_fica_por_feature_e_por_tarefa() -> None:
    base = base_do_log("001-x", "T002", "20261128-101500", "abc")

    assert base.as_posix() == ".claude/harness/logs/001-x/T002/20261128-101500-abc"


def test_cada_sessao_da_tarefa_fica_listada_com_o_desfecho(tmp_path: Path) -> None:
    arquivo = caminho(tmp_path, "001-x")
    estado = Estado.carrega(arquivo)
    estado.grava("T002", tentativas=1)
    estado.abre_sessao("T002", {"sessao": "s1", "inicio": "i1"})
    estado.fecha_sessao("T002", "s1", fim="f1", desfecho="sem-commit")
    estado.abre_sessao("T002", {"sessao": "s2", "inicio": "i2"})
    estado.fecha_sessao("T002", "s2", fim="f2", desfecho="commit", commit="1a2b3c4")

    relido = Estado.carrega(arquivo)
    assert relido.estado_de("T002") == EM_ANDAMENTO
    assert relido.tentativas_de("T002") == 1
    assert [(s["sessao"], s["desfecho"]) for s in relido.sessoes_de("T002")] == [
        ("s1", "sem-commit"),
        ("s2", "commit"),
    ]
    assert relido.sessoes_de("T002")[1]["commit"] == "1a2b3c4"


def test_desbloquear_preserva_as_sessoes(tmp_path: Path) -> None:
    arquivo = caminho(tmp_path, "001-x")
    estado = Estado.carrega(arquivo)
    estado.abre_sessao("T002", {"sessao": "s1"})
    estado.grava("T002", estado=BLOQUEADA, bloqueio="motivo")
    estado.grava("T002", estado="pendente", tentativas=0)

    assert [s["sessao"] for s in Estado.carrega(arquivo).sessoes_de("T002")] == ["s1"]


def test_desbloquear_volta_a_tarefa_aberta_e_sem_tentativas(tmp_path: Path) -> None:
    arquivo = caminho(tmp_path, "001-x")
    estado = Estado.carrega(arquivo)
    estado.abre_sessao("T002", {"sessao": "s1"})
    estado.fecha_sessao(
        "T002", "s1", desfecho="bloqueada", trabalho_guardado="refs/harness/x"
    )
    assert estado.registra_tentativa("T002", "motivo", teto=1) is True

    estado.desbloqueia("T002")

    relido = Estado.carrega(arquivo)
    assert relido.estado_de("T002") == ""
    assert relido.tentativas_de("T002") == 0
    assert relido.bloqueio_de("T002") == ""
    assert [s["sessao"] for s in relido.sessoes_de("T002")] == ["s1"]
    assert relido.trabalho_guardado("T002") == "refs/harness/x"


def test_so_a_tarefa_bloqueada_e_desbloqueada(tmp_path: Path) -> None:
    estado = Estado.carrega(caminho(tmp_path, "001-x"))
    estado.grava("T002", estado=EM_ANDAMENTO)
    with pytest.raises(ValueError, match="nao esta bloqueada"):
        estado.desbloqueia("T002")
    with pytest.raises(ValueError, match="nao esta bloqueada"):
        estado.desbloqueia("T009")


def test_a_sessao_parada_no_limite_e_a_retomavel(tmp_path: Path) -> None:
    estado = Estado.carrega(caminho(tmp_path, "001-x"))
    assert estado.parada_no_limite() is None
    estado.abre_sessao("T002", {"sessao": "s1", "log_fluxo": "logs/s1.jsonl"})
    estado.fecha_sessao("T002", "s1", desfecho=LIMITE_DE_USO)
    assert estado.parada_no_limite() == (
        "T002",
        {"sessao": "s1", "log_fluxo": "logs/s1.jsonl", "desfecho": LIMITE_DE_USO},
    )
    # Uma sessao nova depois da parada, ou a tarefa fora de andamento, ja nao e retomada.
    estado.abre_sessao("T002", {"sessao": "s2"})
    assert estado.parada_no_limite() is None
    estado.fecha_sessao("T002", "s2", desfecho=LIMITE_DE_USO)
    estado.grava("T002", estado=BLOQUEADA, bloqueio="motivo")
    assert estado.parada_no_limite() is None
