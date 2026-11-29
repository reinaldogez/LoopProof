"""O bloco em que a tela de operacao grava as escolhas de quem opera, no fim do perfil."""

from __future__ import annotations

from pathlib import Path

from perfil import (
    FIM_DAS_ESCOLHAS,
    INICIO_DAS_ESCOLHAS,
    carrega,
    com_escolhas,
    escolhas,
    grava_escolhas,
)

DECLARADO = 'PERFIL_NOME="time"\nPERFIL_MODELO_LACO="claude-opus-5-5"\n'


def _perfil(tmp_path: Path, texto: str = DECLARADO) -> Path:
    arquivo = tmp_path / "perfil.sh"
    arquivo.write_text(texto, encoding="utf-8", newline="\n")
    return arquivo


def test_a_escolha_gravada_vale_sobre_a_declaracao(tmp_path: Path) -> None:
    arquivo = _perfil(tmp_path)
    grava_escolhas(arquivo, {"PERFIL_MODELO_LACO": "claude-sonnet-5-5"})
    assert carrega(arquivo).modelo_laco == "claude-sonnet-5-5"
    texto = arquivo.read_text(encoding="utf-8")
    assert texto.startswith(DECLARADO)
    assert texto.endswith(
        f"{INICIO_DAS_ESCOLHAS}\nPERFIL_MODELO_LACO=claude-sonnet-5-5\n{FIM_DAS_ESCOLHAS}\n"
    )


def test_gravar_de_novo_reescreve_o_bloco_e_nao_o_duplica(tmp_path: Path) -> None:
    arquivo = _perfil(tmp_path)
    grava_escolhas(arquivo, {"PERFIL_MODELO_LACO": "a"})
    grava_escolhas(arquivo, {"PERFIL_MODELO_REVISOR_TAREFA": "b"})
    grava_escolhas(arquivo, {"PERFIL_MODELO_LACO": "c"})
    texto = arquivo.read_text(encoding="utf-8")
    assert texto.count(INICIO_DAS_ESCOLHAS) == 1
    assert escolhas(texto) == {
        "PERFIL_MODELO_LACO": "c",
        "PERFIL_MODELO_REVISOR_TAREFA": "b",
    }


def test_tirar_a_ultima_escolha_devolve_o_perfil_declarado(tmp_path: Path) -> None:
    arquivo = _perfil(tmp_path)
    grava_escolhas(arquivo, {"PERFIL_MODELO_LACO": "a"})
    grava_escolhas(arquivo, {"PERFIL_MODELO_LACO": None})
    assert arquivo.read_text(encoding="utf-8") == DECLARADO
    assert carrega(arquivo).modelo_laco == "claude-opus-5-5"


def test_valor_com_espaco_e_aspas_volta_igual_pelo_bash(tmp_path: Path) -> None:
    arquivo = _perfil(tmp_path)
    estranho = "modelo com 'aspas' e $dolar"
    grava_escolhas(arquivo, {"PERFIL_MODELO_LACO": estranho})
    assert carrega(arquivo).modelo_laco == estranho
    assert escolhas(arquivo.read_text(encoding="utf-8")) == {
        "PERFIL_MODELO_LACO": estranho
    }


def test_perfil_sem_bloco_nao_tem_escolhas() -> None:
    assert escolhas(DECLARADO) == {}
    assert com_escolhas(DECLARADO, {}) == DECLARADO
