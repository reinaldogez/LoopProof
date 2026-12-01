"""A branch da rodada, as branches protegidas e o push ao fim da rodada."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import ramo
from ramo import (
    TETO_DO_PUSH,
    RamoRecusado,
    atual,
    empurra,
    nome_do_laco,
    prepara,
    principal_do_remoto,
    protegida,
)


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
    _git(raiz, "init", "-q", "-b", "main")
    _git(raiz, "config", "user.email", "t@l")
    _git(raiz, "config", "user.name", "t")
    _git(raiz, "commit", "-q", "--allow-empty", "-m", "inicial")
    return raiz


def test_cada_modo_da_o_seu_nome_de_branch() -> None:
    assert nome_do_laco("atual", "001-x", "20261129") is None
    assert nome_do_laco("feature", "001-x", "20261129") == "laco/001-x"
    assert nome_do_laco("rodada", "001-x", "20261129") == "laco/001-x/20261129"


def test_protegida_aceita_padrao_de_nome() -> None:
    assert protegida("main", ("main", "release/*"))
    assert protegida("release/1.0", ("main", "release/*"))
    assert not protegida("laco/001-x", ("main", "release/*"))
    assert not protegida("main", ())


def test_modo_atual_fica_onde_esta(repo: Path) -> None:
    assert prepara(repo, "atual", "001-x", "c", ()) == "main"
    assert atual(repo) == "main"


def test_modo_feature_cria_a_branch_e_a_retoma_na_rodada_seguinte(repo: Path) -> None:
    assert prepara(repo, "feature", "001-x", "c1", ("main",)) == "laco/001-x"
    _git(repo, "commit", "-q", "--allow-empty", "-m", "trabalho da primeira rodada")
    _git(repo, "switch", "-q", "main")
    assert prepara(repo, "feature", "001-x", "c2", ("main",)) == "laco/001-x"
    assert _git(repo, "log", "-1", "--format=%s") == "trabalho da primeira rodada"


def test_branch_protegida_recusa_a_rodada(repo: Path) -> None:
    with pytest.raises(RamoRecusado, match="protegida"):
        prepara(repo, "atual", "001-x", "c", ("main",))


def test_head_solto_recusa_a_rodada(repo: Path) -> None:
    _git(repo, "switch", "-q", "--detach")
    with pytest.raises(RamoRecusado, match="solto"):
        prepara(repo, "atual", "001-x", "c", ())


def test_o_push_envia_a_branch_do_laco_e_nunca_a_protegida(
    repo: Path, tmp_path: Path
) -> None:
    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remoto)], check=True)
    _git(repo, "remote", "add", "origin", str(remoto))
    prepara(repo, "feature", "001-x", "c", ("main",))
    assert empurra(repo, "origin", ("main",)) == "laco/001-x enviada para origin"
    assert _git(remoto, "branch", "--list", "laco/001-x").strip() == "laco/001-x"
    _git(repo, "switch", "-q", "main")
    with pytest.raises(RamoRecusado, match="nunca envia"):
        empurra(repo, "origin", ("main",))


def test_push_que_falha_e_dito(repo: Path) -> None:
    with pytest.raises(RamoRecusado, match="falhou"):
        empurra(repo, "origin", ())


def test_a_principal_do_remoto_vem_do_head_dele(repo: Path, tmp_path: Path) -> None:
    assert principal_do_remoto(repo, "origin") == ""
    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remoto)], check=True)
    _git(repo, "remote", "add", "origin", str(remoto))
    _git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    assert principal_do_remoto(repo, "origin") == "trunk"


def test_o_push_nunca_pergunta_credencial_e_tem_teto(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas: list[dict[str, object]] = []
    roda = subprocess.run

    def push_que_demora(
        argumentos: list[str], **opcoes: object
    ) -> subprocess.CompletedProcess[str]:
        if "push" not in argumentos:
            return roda(argumentos, **opcoes)
        chamadas.append(opcoes)
        raise subprocess.TimeoutExpired(argumentos, TETO_DO_PUSH)

    _git(repo, "switch", "-q", "-c", "laco/001-x")
    monkeypatch.setattr(ramo.subprocess, "run", push_que_demora)
    with pytest.raises(RamoRecusado, match="nao terminou"):
        empurra(repo, "origin", ())
    ambiente = chamadas[0]["env"]
    assert isinstance(ambiente, dict)
    assert ambiente["GIT_TERMINAL_PROMPT"] == "0"
    assert ambiente["GCM_INTERACTIVE"] == "never"
    assert chamadas[0]["stdin"] == subprocess.DEVNULL
    assert chamadas[0]["timeout"] == TETO_DO_PUSH
