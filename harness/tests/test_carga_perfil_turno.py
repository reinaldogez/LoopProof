"""A carga do gancho, o perfil lido pelo bash e o marcador de turno."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import turno
from carga import Carga, le
from perfil import (
    ETAPAS_PADRAO,
    REVISORES_PADRAO,
    Perfil,
    PerfilAusente,
    PerfilInvalido,
    acha,
    carrega,
    exige,
)

# ---- carga ------------------------------------------------------------------------------


def test_session_id_aninhado_antes_do_de_topo_nao_e_lido_no_lugar_dele() -> None:
    texto = '{"outro":{"session_id":"aninhado"},"session_id":"do-topo"}'
    assert le(texto).sessao == "do-topo"


def test_caminho_do_arquivo_vem_do_objeto_da_ferramenta_e_nao_de_um_homonimo() -> None:
    texto = json.dumps(
        {
            "outro": {"file_path": "/nao/e/esse.cs"},
            "tool_input": {"file_path": "/e/esse.cs"},
        }
    )
    assert le(texto).arquivo == "/e/esse.cs"


def test_caminho_do_windows_escapado_volta_como_o_caminho_real() -> None:
    texto = json.dumps({"tool_input": {"file_path": r"C:\Users\a b\Calculadora.cs"}})
    assert le(texto).arquivo == r"C:\Users\a b\Calculadora.cs"


def test_reentrada_so_e_verdadeira_com_o_booleano_verdadeiro() -> None:
    assert le('{"stop_hook_active":true}').reentrada
    assert not le('{"stop_hook_active":"true"}').reentrada
    assert not le("{}").reentrada


@pytest.mark.parametrize("texto", ["", "nao e json", "[1, 2]", '"texto"'])
def test_carga_ausente_ou_estranha_le_como_vazia(texto: str) -> None:
    assert le(texto) == Carga()


# ---- perfil -----------------------------------------------------------------------------


def _perfil(tmp_path: Path, texto: str) -> Path:
    arquivo = tmp_path / "perfil.sh"
    arquivo.write_text(texto, encoding="utf-8", newline="\n")
    return arquivo


def test_perfil_vazio_fica_com_os_padroes_da_biblioteca(tmp_path: Path) -> None:
    perfil = carrega(_perfil(tmp_path, "PERFIL_NOME=x\n"))
    assert perfil.nome == "x"
    assert perfil.tentativas_teto == 3
    assert perfil.reentrada_teto == 6
    assert perfil.gitleaks and not perfil.nao_vazamento
    assert perfil.suites == ()
    assert "*/bin/*" in perfil.ignoravel
    assert perfil.nomes_planejamento == ("CLAUDE.md", ".specify", ".claude")
    assert perfil.etapas() == ETAPAS_PADRAO
    assert perfil.revisores_da_passada() == REVISORES_PADRAO
    assert perfil.modelo_laco == "claude-opus-5-5"
    assert perfil.modelos_dos_revisores() == {
        "task-reviewer": "claude-sonnet-5-5",
        "security-reviewer": "claude-opus-5-5",
    }
    assert perfil.modelo_auditoria == "claude-opus-5-5"
    assert perfil.modelos_da_auditoria() == {
        "audit-authz": "claude-opus-5-5",
        "audit-input-flow": "claude-opus-5-5",
        "audit-secrets-iac": "claude-opus-5-5",
        "audit-consolidator": "claude-opus-5-5",
    }


def test_um_modelo_so_vale_para_todos_os_agentes_da_auditoria(tmp_path: Path) -> None:
    perfil = carrega(_perfil(tmp_path, 'PERFIL_MODELO_AUDITORIA="claude-sonnet-5-5"\n'))
    assert set(perfil.modelos_da_auditoria().values()) == {"claude-sonnet-5-5"}
    agentes = perfil.modelos_dos_agentes()
    assert agentes["audit-consolidator"] == "claude-sonnet-5-5"
    assert agentes["security-reviewer"] == "claude-opus-5-5"


def test_modelo_declarado_no_perfil_vale_sobre_o_padrao(tmp_path: Path) -> None:
    perfil = carrega(
        _perfil(
            tmp_path,
            'PERFIL_MODELO_LACO="claude-sonnet-5-5"\n'
            'PERFIL_MODELO_REVISOR_TAREFA="claude-haiku-5-5"\n',
        )
    )
    assert perfil.modelo_laco == "claude-sonnet-5-5"
    assert perfil.modelos_dos_revisores()["task-reviewer"] == "claude-haiku-5-5"
    assert perfil.modelos_dos_revisores()["security-reviewer"] == "claude-opus-5-5"


def test_listas_com_espaco_aspas_e_acrescimo_sobre_o_padrao(tmp_path: Path) -> None:
    perfil = carrega(
        _perfil(
            tmp_path,
            "PERFIL_PORTAO=('dotnet build {alvo}' \"echo 'a b'\")\n"
            "PERFIL_IGNORAVEL+=('dist/*')\n"
            "PERFIL_ENV=('A=1' 'B=x=y')\n"
            "PERFIL_SUITES=('')\n",
        )
    )
    assert perfil.portao == ("dotnet build {alvo}", "echo 'a b'")
    assert perfil.ignoravel[-1] == "dist/*" and "bin" in perfil.ignoravel
    assert perfil.ambiente() == {"A": "1", "B": "x=y"}
    assert perfil.suites == ("",)


def test_teto_que_nao_e_numero_e_perfil_invalido(tmp_path: Path) -> None:
    with pytest.raises(PerfilInvalido, match="PERFIL_TENTATIVAS_TETO"):
        carrega(_perfil(tmp_path, "PERFIL_TENTATIVAS_TETO=tres\n"))


def test_auditoria_omitida_fica_sob_demanda_sobre_o_acumulado_e_para(
    tmp_path: Path,
) -> None:
    perfil = carrega(_perfil(tmp_path, "PERFIL_NOME=x\n"))
    assert perfil.auditoria == "sob-demanda"
    assert perfil.auditoria_a_cada == 0
    assert perfil.auditoria_escopo == "acumulado"
    assert perfil.auditoria_achado == "para"


def test_auditoria_declarada_vale_sobre_o_padrao(tmp_path: Path) -> None:
    perfil = carrega(
        _perfil(
            tmp_path,
            'PERFIL_AUDITORIA="a-cada"\nPERFIL_AUDITORIA_A_CADA=5\n'
            'PERFIL_AUDITORIA_ESCOPO="repositorio"\nPERFIL_AUDITORIA_ACHADO="segue"\n',
        )
    )
    assert perfil.auditoria == "a-cada"
    assert perfil.auditoria_a_cada == 5
    assert perfil.auditoria_escopo == "repositorio"
    assert perfil.auditoria_achado == "segue"


@pytest.mark.parametrize(
    ("linha", "variavel"),
    [
        ('PERFIL_AUDITORIA="toda-hora"\n', "PERFIL_AUDITORIA="),
        ('PERFIL_AUDITORIA="a-cada"\n', "PERFIL_AUDITORIA_A_CADA"),
        ('PERFIL_AUDITORIA="a-cada"\nPERFIL_AUDITORIA_A_CADA=tres\n', "A_CADA"),
        ('PERFIL_AUDITORIA_ESCOPO="diff"\n', "PERFIL_AUDITORIA_ESCOPO"),
        ('PERFIL_AUDITORIA_ACHADO="ignora"\n', "PERFIL_AUDITORIA_ACHADO"),
    ],
)
def test_auditoria_mal_declarada_e_perfil_invalido(
    tmp_path: Path, linha: str, variavel: str
) -> None:
    with pytest.raises(PerfilInvalido, match=variavel):
        carrega(_perfil(tmp_path, linha))


def test_perfil_que_nao_carrega_no_bash_e_invalido(tmp_path: Path) -> None:
    with pytest.raises(PerfilInvalido):
        carrega(_perfil(tmp_path, "return 1\n"))


def test_o_perfil_e_achado_ao_lado_dos_ganchos_ou_um_nivel_acima(
    tmp_path: Path,
) -> None:
    ganchos = tmp_path / "hooks"
    ganchos.mkdir()
    _perfil(tmp_path, "PERFIL_NOME=acima\n")
    assert acha(ganchos) == tmp_path / "perfil.sh"
    assert exige(ganchos).nome == "acima"
    with pytest.raises(PerfilAusente):
        exige(tmp_path / "outro" / "hooks")


def test_precedentes_sao_relativos_ao_diretorio_do_harness(tmp_path: Path) -> None:
    (tmp_path / "precedentes.md").write_text("- x\n", encoding="utf-8")
    perfil = Perfil(arquivo=tmp_path / "perfil.sh", precedentes="precedentes.md")
    assert perfil.arquivo_de_precedentes() == tmp_path / "precedentes.md"
    assert Perfil(arquivo=tmp_path / "perfil.sh").arquivo_de_precedentes() is None


# ---- marcador de turno ------------------------------------------------------------------


def test_marcador_guarda_tarefa_e_sessao(tmp_path: Path) -> None:
    arquivo = tmp_path / turno.NOME
    turno.grava(arquivo, "T002", "s1")
    assert turno.le(arquivo) == turno.Turno("T002", "s1")
    assert arquivo.read_bytes() == b"T002\ns1\n"


def test_marcador_do_formato_antigo_le_como_tarefa_sem_dono(tmp_path: Path) -> None:
    arquivo = tmp_path / turno.NOME
    arquivo.write_bytes(b"T002\r\n")
    assert turno.le(arquivo) == turno.Turno("T002", "")
    assert turno.e_meu(arquivo, "qualquer")


def test_marcador_de_outra_sessao_nao_e_meu(tmp_path: Path) -> None:
    arquivo = tmp_path / turno.NOME
    turno.grava(arquivo, "T002", "s1")
    assert turno.e_meu(arquivo, "s1")
    assert not turno.e_meu(arquivo, "s2")


def test_sessao_corrente_desconhecida_reivindica(tmp_path: Path) -> None:
    arquivo = tmp_path / turno.NOME
    turno.grava(arquivo, "T002", "s1")
    assert turno.e_meu(arquivo, "")
    assert turno.e_meu(tmp_path / "ausente", "s1")


def test_linha_de_comando_grava_o_marcador(tmp_path: Path) -> None:
    arquivo = tmp_path / turno.NOME
    assert turno.main(["grava", str(arquivo), "T009", "s9"]) == 0
    assert turno.le(arquivo) == turno.Turno("T009", "s9")
    assert turno.main(["le"]) == 1


def test_regras_de_commit_vem_do_perfil(tmp_path: Path) -> None:
    perfil = carrega(
        _perfil(
            tmp_path,
            "PERFIL_COMMIT_FORMATO=conventional\nPERFIL_COMMIT_RODAPES=(tarefa sessao)\n",
        )
    )
    assert perfil.commit.formato == "conventional"
    assert perfil.commit.rodapes == ("tarefa", "sessao")
    assert perfil.commit.modelo == "{titulo}"


def test_formato_de_commit_desconhecido_e_perfil_invalido(tmp_path: Path) -> None:
    with pytest.raises(PerfilInvalido, match="PERFIL_COMMIT_FORMATO"):
        carrega(_perfil(tmp_path, "PERFIL_COMMIT_FORMATO=livre\n"))


def test_branch_e_push_vem_do_perfil_e_o_desconhecido_e_invalido(
    tmp_path: Path,
) -> None:
    perfil = carrega(
        _perfil(
            tmp_path,
            "PERFIL_COMMIT_BRANCH=feature\nPERFIL_PUSH=fim-da-rodada\n"
            "PERFIL_BRANCHES_PROTEGIDAS=(main 'release/*')\n",
        )
    )
    assert (perfil.branch, perfil.push, perfil.push_remoto) == (
        "feature",
        "fim-da-rodada",
        "origin",
    )
    assert perfil.branches_protegidas == ("main", "release/*")
    with pytest.raises(PerfilInvalido, match="PERFIL_PUSH"):
        carrega(_perfil(tmp_path, "PERFIL_PUSH=sempre\n"))
