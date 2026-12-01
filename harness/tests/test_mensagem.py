"""A mensagem do commit de uma tarefa, pelas regras do perfil."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from mensagem import (
    Regras,
    argumentos_do_commit,
    confere_assinatura,
    confere_com_o_gancho,
    de_valores,
    paragrafos,
    tipo,
    titulo,
)
from tarefas import Tarefa, le_fila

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
FEATURE = "001-calculadora"


def _tarefa(id_tarefa: str) -> Tarefa:
    tarefa = le_fila(FILA.read_text(encoding="utf-8")).tarefa(id_tarefa)
    assert tarefa is not None
    return tarefa


def test_o_padrao_e_a_descricao_da_tarefa_sem_rodape() -> None:
    t002 = _tarefa("T002")
    assert paragrafos(t002, Regras(), FEATURE) == [t002.descricao]


def test_o_id_entra_na_frente_quando_pedido() -> None:
    t002 = _tarefa("T002")
    assert titulo(t002, Regras(com_id=True), FEATURE) == f"T002 {t002.descricao}"


@pytest.mark.parametrize(
    ("id_tarefa", "esperado"),
    [("T001", "chore"), ("T003", "test"), ("T002", "feat"), ("T004", "feat")],
)
def test_o_tipo_vem_da_secao_ou_da_fase(id_tarefa: str, esperado: str) -> None:
    assert tipo(_tarefa(id_tarefa), Regras().tipos) == esperado


def test_conventional_poe_o_tipo_e_respeita_o_id() -> None:
    t003 = _tarefa("T003")
    regras = Regras(formato="conventional", com_id=True)
    assert titulo(t003, regras, FEATURE) == f"test: T003 {t003.descricao}"


def test_a_tabela_do_perfil_vale_na_ordem_dela() -> None:
    regras = Regras(formato="conventional", tipos=("Foundational=build", "*=feat"))
    assert titulo(_tarefa("T002"), regras, FEATURE).startswith("build: ")
    assert titulo(_tarefa("T003"), regras, FEATURE).startswith("feat: ")


def test_o_modelo_livre_preenche_os_campos_e_deixa_o_desconhecido() -> None:
    regras = Regras(
        formato="modelo", modelo="[{feature}/{historia}] {id}: {titulo} {nada}"
    )
    t003 = _tarefa("T003")
    assert titulo(t003, regras, FEATURE) == (
        f"[{FEATURE}/US1] T003: {t003.descricao} {{nada}}"
    )


def test_os_rodapes_vao_num_paragrafo_proprio() -> None:
    regras = Regras(rodapes=("tarefa", "sessao"))
    assert paragrafos(_tarefa("T002"), regras, FEATURE, "abc")[1:] == [
        "Tarefa: T002\nSessao: abc"
    ]
    assert paragrafos(_tarefa("T002"), regras, FEATURE, "abc", sem_portao=True)[1] == (
        "Tarefa: T002\nSessao: abc\nPortao: desligado"
    )


def test_sem_portao_o_rodape_entra_mesmo_sem_ser_pedido() -> None:
    assert paragrafos(_tarefa("T002"), Regras(), FEATURE, sem_portao=True)[1:] == [
        "Portao: desligado"
    ]


def test_formato_ou_rodape_desconhecido_e_erro_de_quem_declarou() -> None:
    with pytest.raises(ValueError, match="PERFIL_COMMIT_FORMATO"):
        de_valores({"PERFIL_COMMIT_FORMATO": "livre"}, {})
    with pytest.raises(ValueError, match="autor"):
        de_valores({}, {"PERFIL_COMMIT_RODAPES": ("autor",)})


# ---- autor e assinatura -----------------------------------------------------------------


def _repositorio(raiz: Path) -> Path:
    raiz.mkdir()
    for argumentos in (
        ["init", "-q"],
        ["config", "user.email", "t@l"],
        ["config", "user.name", "t"],
        ["commit", "-q", "--allow-empty", "-m", "inicial"],
    ):
        subprocess.run(["git", "-C", str(raiz), *argumentos], check=True)
    return raiz


def _assinatura_quebrada(raiz: Path, ligada: bool) -> None:
    subprocess.run(
        ["git", "-C", str(raiz), "config", "gpg.program", "false"], check=True
    )
    if ligada:
        subprocess.run(
            ["git", "-C", str(raiz), "config", "commit.gpgsign", "true"], check=True
        )


def test_a_linha_do_commit_leva_identidade_e_assinatura_pedidas() -> None:
    regras = Regras(autor_nome="Laço", autor_email="laco@local", assinatura="nunca")
    assert argumentos_do_commit(regras, ["titulo", "Tarefa: T002"]) == [
        "-c",
        "user.name=Laço",
        "-c",
        "user.email=laco@local",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-m",
        "titulo",
        "-m",
        "Tarefa: T002",
    ]
    assert argumentos_do_commit(Regras(assinatura="exigir"), ["t"]) == [
        "commit",
        "-S",
        "-m",
        "t",
    ]


def test_autor_pela_metade_ou_assinatura_desconhecida_e_erro() -> None:
    with pytest.raises(ValueError, match="vao juntos"):
        de_valores({"PERFIL_COMMIT_AUTOR_NOME": "Laço"}, {})
    with pytest.raises(ValueError, match="PERFIL_COMMIT_ASSINATURA"):
        de_valores({"PERFIL_COMMIT_ASSINATURA": "talvez"}, {})


def test_exigir_assinatura_que_nao_funciona_e_dito_antes_da_rodada(
    tmp_path: Path,
) -> None:
    raiz = _repositorio(tmp_path / "repo")
    _assinatura_quebrada(raiz, ligada=False)
    motivo = confere_assinatura(Regras(assinatura="exigir"), raiz)
    assert motivo is not None and "assinatura do commit falhou" in motivo
    assert confere_assinatura(Regras(), raiz) is None


def test_a_assinatura_herdada_do_git_config_tambem_e_conferida(tmp_path: Path) -> None:
    raiz = _repositorio(tmp_path / "repo")
    _assinatura_quebrada(raiz, ligada=True)
    assert confere_assinatura(Regras(), raiz) is not None
    assert confere_assinatura(Regras(assinatura="nunca"), raiz) is None


# ---- o gancho commit-msg do time --------------------------------------------------------

SO_CONVENTIONAL = (
    "#!/bin/sh\n"
    "grep -qE '^(feat|fix|chore|test)(\\(.+\\))?: ' \"$1\" && exit 0\n"
    "echo 'mensagem fora do Conventional Commits' >&2\n"
    "exit 1\n"
)


def _gancho(raiz: Path, texto: str) -> None:
    gancho = raiz / ".git" / "hooks" / "commit-msg"
    gancho.parent.mkdir(parents=True, exist_ok=True)
    gancho.write_text(texto, encoding="utf-8", newline="\n")
    gancho.chmod(0o755)


def test_sem_gancho_commit_msg_nao_ha_o_que_conferir(tmp_path: Path) -> None:
    raiz = _repositorio(tmp_path / "repo")
    assert confere_com_o_gancho(Regras(), raiz, _tarefa("T002"), FEATURE) is None


def test_o_gancho_do_time_recusa_a_mensagem_fora_do_formato_dele(
    tmp_path: Path,
) -> None:
    raiz = _repositorio(tmp_path / "repo")
    _gancho(raiz, SO_CONVENTIONAL)
    motivo = confere_com_o_gancho(Regras(), raiz, _tarefa("T002"), FEATURE)
    assert motivo is not None
    assert "fora do Conventional Commits" in motivo
    assert "Acrescentar `Calculadora.Metade`" in motivo
    conventional = Regras(formato="conventional")
    assert confere_com_o_gancho(conventional, raiz, _tarefa("T002"), FEATURE) is None


def test_o_gancho_mora_onde_o_core_hooks_path_aponta(tmp_path: Path) -> None:
    raiz = _repositorio(tmp_path / "repo")
    ganchos = raiz / ".husky"
    ganchos.mkdir()
    (ganchos / "commit-msg").write_text(SO_CONVENTIONAL, encoding="utf-8", newline="\n")
    subprocess.run(
        ["git", "-C", str(raiz), "config", "core.hooksPath", ".husky"], check=True
    )
    assert confere_com_o_gancho(Regras(), raiz, _tarefa("T002"), FEATURE) is not None


# ---- assinatura com chave de verdade ----------------------------------------------------


def test_a_assinatura_com_chave_de_verdade_passa_na_conferencia(
    tmp_path: Path, assinatura_ssh: Callable[[Path], None]
) -> None:
    raiz = _repositorio(tmp_path / "repo")
    assinatura_ssh(raiz)
    assert confere_assinatura(Regras(), raiz) is None
    assert confere_assinatura(Regras(assinatura="exigir"), raiz) is None
