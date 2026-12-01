"""A classificacao do fim de uma sessao que nao commitou."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from desfecho import Detalhe, Fim, classifica, detalhe, eventos, main

INICIO = '{"type":"system","subtype":"init","session_id":"s","model":"claude-opus-5-5"}'
NOVA_TENTATIVA = '{"type":"system","subtype":"api_retry","attempt":6,"max_retries":6}'
ASSISTENTE = (
    '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Edit",'
    '"input":{"file_path":"src/Prova.Nucleo/Calculadora.cs"}}]}}'
)
FIM_CORTADO = (
    '{"type":"result","subtype":"success","is_error":true,"terminal_reason":"api_error",'
    '"api_error_status":429,"error":"rate_limit","result":"limite de gasto atingido"}'
)
FIM_LIMPO = (
    '{"type":"result","subtype":"success","is_error":false,'
    '"terminal_reason":"completed","result":"feito"}'
)


def _fluxo(*linhas: str) -> list[dict[str, object]]:
    return eventos("\n".join(linhas))


def test_sessao_sem_evento_de_assistente_nunca_comecou() -> None:
    assert classifica(_fluxo(INICIO, NOVA_TENTATIVA, NOVA_TENTATIVA)) is Fim.SEM_INICIO


def test_fim_que_se_declara_erro_e_sessao_cortada_mesmo_com_subtype_success() -> None:
    assert classifica(_fluxo(INICIO, ASSISTENTE, FIM_CORTADO)) is Fim.CORTADA


def test_fim_limpo_sem_commit_continua_indistinto() -> None:
    assert classifica(_fluxo(INICIO, ASSISTENTE, FIM_LIMPO)) is Fim.INDISTINTO


def test_fim_sem_motivo_declarado_tambem_e_limpo() -> None:
    antigo = '{"type":"result","subtype":"success","is_error":false,"result":"feito"}'
    assert classifica(_fluxo(INICIO, ASSISTENTE, antigo)) is Fim.INDISTINTO


def test_motivo_de_fim_que_ninguem_conhece_cai_do_lado_do_ambiente() -> None:
    inventado = (
        '{"type":"result","subtype":"success","terminal_reason":"motivo-de-2030"}'
    )
    assert classifica(_fluxo(INICIO, ASSISTENTE, inventado)) is Fim.CORTADA


def test_detalhe_transcreve_os_campos_do_fim_sem_interpretar() -> None:
    assert detalhe(_fluxo(INICIO, ASSISTENTE, FIM_CORTADO)) == Detalhe(
        "429", "rate_limit", "api_error", "limite de gasto atingido"
    )


def test_detalhe_sem_evento_de_fim_e_todo_tracejado() -> None:
    assert detalhe(_fluxo(INICIO)).linha() == "-\t-\t-\t-"


def test_texto_do_fim_vira_uma_linha_curta() -> None:
    fim = json.dumps(
        {"type": "result", "is_error": True, "result": "a\tb\n" + "x" * 500}
    )
    texto = detalhe(_fluxo(ASSISTENTE, fim)).texto
    assert "\n" not in texto and "\t" not in texto
    assert len(texto) == 200


def test_linha_que_nao_e_json_e_descartada() -> None:
    assert classifica(_fluxo("nao e json", INICIO, "{", ASSISTENTE, FIM_LIMPO)) is (
        Fim.INDISTINTO
    )


def test_linha_de_comando_imprime_a_classe_e_o_detalhe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arquivo = tmp_path / "sessao.jsonl"
    arquivo.write_text(f"{INICIO}\n{ASSISTENTE}\n{FIM_CORTADO}", encoding="utf-8")
    assert main([str(arquivo)]) == 0
    classe, linha = capsys.readouterr().out.splitlines()
    assert classe == "cortada"
    assert linha == "429\trate_limit\tapi_error\tlimite de gasto atingido"


def test_fluxo_ausente_e_sessao_que_nao_comecou(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(tmp_path / "nao-existe.jsonl")]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "sem-inicio"
