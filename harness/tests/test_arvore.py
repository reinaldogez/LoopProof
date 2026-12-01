"""A arvore de trabalho: ignoravel, sujeira, preparo do commit, commit por fora e guarda."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from arvore import (
    commits_por_fora,
    guarda,
    ignoravel,
    linhas_preparadas,
    prepara,
    sujeira,
)

PADROES = ("bin", "bin/*", "*/bin", "*/bin/*", "obj", "obj/*", "*/obj", "*/obj/*")


def _git(raiz: Path, *argumentos: str) -> str:
    return subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    raiz.mkdir()
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "t@l")
    _git(raiz, "config", "user.name", "t")
    (raiz / "a.cs").write_text("um\n", encoding="utf-8")
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "inicial")
    return raiz


@pytest.mark.parametrize(
    "caminho",
    [
        "src/Prova/bin/Debug/x.dll",
        "obj",
        ".claude/harness/estado/001.json",
        ".claude/settings.local.json",
        ".specify/feature.json",
        ".specify/extensions/git/local-config.yml",
    ],
)
def test_saida_de_compilacao_e_estado_local_sao_ignoraveis(caminho: str) -> None:
    assert ignoravel(caminho, PADROES)


@pytest.mark.parametrize(
    "caminho",
    [
        "src/Prova/Calculadora.cs",
        "specs/001-x/tasks.md",
        ".specify/memory/constitution.md",
    ],
)
def test_codigo_e_planejamento_versionado_nao_sao_ignoraveis(caminho: str) -> None:
    assert not ignoravel(caminho, PADROES)


def test_saida_de_compilacao_nao_suja_a_arvore(repo: Path) -> None:
    (repo / "src" / "P" / "bin").mkdir(parents=True)
    (repo / "src" / "P" / "P.cs").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "projeto")
    (repo / "src" / "P" / "bin" / "x.dll").write_text("x", encoding="utf-8")
    assert sujeira(repo, PADROES) == []
    (repo / "a.cs").write_text("dois\n", encoding="utf-8")
    assert sujeira(repo, PADROES) == [" M a.cs"]


def test_prepara_rastreados_e_novos_mas_nunca_o_ignoravel(repo: Path) -> None:
    (repo / "a.cs").write_text("dois\n", encoding="utf-8")
    (repo / "b.cs").write_text("novo\n", encoding="utf-8")
    (repo / "obj").mkdir()
    (repo / "obj" / "x.json").write_text("{}", encoding="utf-8")
    assert sorted(prepara(repo, PADROES)) == ["a.cs", "b.cs"]


def test_so_o_commit_do_portao_nao_e_commit_por_fora(
    repo: Path, tmp_path: Path
) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    marcador = tmp_path / ".commit-do-portao"
    assert commits_por_fora(repo, base, marcador) == []

    (repo / "a.cs").write_text("dois\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "do portao")
    marcador.write_text(_git(repo, "rev-parse", "HEAD") + "\n", encoding="utf-8")
    assert commits_por_fora(repo, base, marcador) == []

    (repo / "a.cs").write_text("tres\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "por fora")
    por_fora = commits_por_fora(repo, base, marcador)
    assert len(por_fora) == 2
    assert por_fora[0].endswith("por fora")


def test_commit_sem_marcador_do_portao_e_por_fora(repo: Path, tmp_path: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "a.cs").write_text("dois\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "da extensao")
    assert commits_por_fora(repo, base, tmp_path / "ausente") != []


def test_guarda_o_trabalho_fora_da_branch_e_limpa_a_arvore(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    (repo / "a.cs").write_text("dois\n", encoding="utf-8")
    (repo / "novo.cs").write_text("novo\n", encoding="utf-8")
    _git(repo, "add", "a.cs")

    guardado = guarda(repo, "refs/harness/bloqueadas/001/T002/s1", "trabalho de T002")

    assert guardado is not None
    assert _git(repo, "rev-parse", "HEAD") == head
    assert _git(repo, "status", "--porcelain") == ""
    assert _git(repo, "rev-parse", "refs/harness/bloqueadas/001/T002/s1") == guardado
    assert _git(repo, "show", f"{guardado}:novo.cs") == "novo"
    assert _git(repo, "show", f"{guardado}:a.cs") == "dois"


def test_guarda_sem_diferenca_nao_cria_nada(repo: Path) -> None:
    assert guarda(repo, "refs/harness/x", "nada") is None
    assert subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "-q", "refs/harness/x"],
        capture_output=True,
        check=False,
    ).returncode


def test_guarda_com_base_antiga_leva_os_commits_e_volta_a_branch(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "a.cs").write_text("dois\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "por fora")
    por_fora = _git(repo, "rev-parse", "HEAD")

    guardado = guarda(repo, "refs/harness/fora-do-portao/001/T002/s1", "x", base)

    assert guardado == por_fora
    assert _git(repo, "rev-parse", "HEAD") == base


def test_as_linhas_preparadas_somam_acrescimo_e_remocao(repo: Path) -> None:
    (repo / "a.cs").write_text("dois\ntres\n", encoding="utf-8")
    (repo / "b.bin").write_bytes(b"\x00\x01\x02")
    _git(repo, "add", "-A")
    assert linhas_preparadas(repo) == 3
