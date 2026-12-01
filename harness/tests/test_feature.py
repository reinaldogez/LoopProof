"""A feature apontada como o Spec Kit aponta, e a versao do Spec Kit do repositorio."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from feature import FeatureNaoApontada, aviso_de_versao, resolve


def repositorio(tmp_path: Path, *features: str, ponteiro: str | None = None) -> Path:
    for nome in features:
        diretorio = tmp_path / "specs" / nome
        diretorio.mkdir(parents=True)
        (diretorio / "tasks.md").write_text(
            "## Phase 1: Setup\n\n- [ ] T001 a\n", encoding="utf-8"
        )
    (tmp_path / ".specify").mkdir(exist_ok=True)
    if ponteiro is not None:
        conteudo = json.dumps({"feature_directory": ponteiro})
        (tmp_path / ".specify" / "feature.json").write_text(conteudo, encoding="utf-8")
    return tmp_path


def test_ponteiro_do_spec_kit_aponta_a_feature(tmp_path: Path) -> None:
    raiz = repositorio(tmp_path, "001-a", "002-b", ponteiro="specs/001-a")

    assert resolve(raiz, {}).nome == "001-a"


def test_variavel_do_spec_kit_vence_o_ponteiro(tmp_path: Path) -> None:
    raiz = repositorio(tmp_path, "001-a", "002-b", ponteiro="specs/001-a")

    assert resolve(raiz, {"SPECIFY_FEATURE_DIRECTORY": "specs/002-b"}).nome == "002-b"


def test_sem_variavel_nem_ponteiro_diz_os_dois(tmp_path: Path) -> None:
    raiz = repositorio(tmp_path, "001-a")

    with pytest.raises(FeatureNaoApontada) as erro:
        resolve(raiz, {})
    assert "SPECIFY_FEATURE_DIRECTORY" in str(erro.value)
    assert "feature.json" in str(erro.value)


def test_feature_apontada_sem_tasks_md_e_recusada(tmp_path: Path) -> None:
    raiz = repositorio(tmp_path, ponteiro="specs/009-inexistente")

    with pytest.raises(FeatureNaoApontada, match="nao tem tasks.md"):
        resolve(raiz, {})


@pytest.mark.parametrize("versao", ["0.9.5", "1.0.4", "1.4.6", "1.4.6.dev0"])
def test_versao_testada_nao_avisa(tmp_path: Path, versao: str) -> None:
    (tmp_path / ".specify").mkdir()
    opcoes = json.dumps({"speckit_version": versao})
    (tmp_path / ".specify" / "init-options.json").write_text(opcoes, encoding="utf-8")

    assert aviso_de_versao(tmp_path) is None


def test_versao_fora_das_testadas_avisa_com_a_versao(tmp_path: Path) -> None:
    (tmp_path / ".specify").mkdir()
    opcoes = json.dumps({"speckit_version": "0.1.0"})
    (tmp_path / ".specify" / "init-options.json").write_text(opcoes, encoding="utf-8")

    aviso = aviso_de_versao(tmp_path)
    assert aviso is not None and "0.1.0" in aviso and "testadas" in aviso


def test_sem_init_options_avisa(tmp_path: Path) -> None:
    assert aviso_de_versao(tmp_path) is not None
