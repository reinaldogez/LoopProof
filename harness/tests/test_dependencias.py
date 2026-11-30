"""A conferencia antes de instalar: a raiz, o Spec Kit e o que falta, com o comando do sistema."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from operacao import dependencias
from operacao.dependencias import Estado
from operacao.descoberta import Descoberta

CONSUMIDOR = Path(__file__).resolve().parents[2] / "fixture" / "consumidor" / "speckit"


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    destino = tmp_path / "repo"
    shutil.copytree(CONSUMIDOR, destino)
    subprocess.run(["git", "-C", str(destino), "init", "-q"], check=True)
    return destino


def test_raiz_de_repositorio_spec_kit_sem_harness(raiz: Path) -> None:
    conferida = dependencias.confere_a_raiz(raiz)
    assert conferida.problemas == ()
    assert not conferida.instalado and not conferida.versionado
    assert conferida.versao_instalada == ""


def test_pasta_que_nao_e_raiz_nem_spec_kit(tmp_path: Path) -> None:
    conferida = dependencias.confere_a_raiz(tmp_path)
    assert len(conferida.problemas) == 2
    assert "git" in conferida.problemas[0] and "Spec Kit" in conferida.problemas[1]


def test_a_versao_instalada_e_o_perfil_versionado_aparecem(raiz: Path) -> None:
    harness = raiz / ".claude" / "harness"
    harness.mkdir(parents=True)
    (harness / "perfil.sh").write_text("", encoding="utf-8")
    (harness / "versao.json").write_text(json.dumps({"versao": "2.0.0"}), "utf-8")
    (raiz / ".loopproof").mkdir()
    (raiz / ".loopproof" / "perfil.sh").write_text("", encoding="utf-8")
    conferida = dependencias.confere_a_raiz(raiz)
    assert conferida.instalado and conferida.versionado
    assert conferida.versao_instalada == "2.0.0"


def test_o_spec_kit_do_repositorio_de_prova_esta_entre_os_testados(raiz: Path) -> None:
    conferida = dependencias.confere_speckit(raiz)
    assert conferida.estado is Estado.OK
    assert "/speckit-implement" in conferida.detalhe


def test_sem_o_implement_falta_e_diz_como_instalar(raiz: Path) -> None:
    shutil.rmtree(raiz / ".claude")
    conferida = dependencias.confere_speckit(raiz)
    assert conferida.estado is Estado.FALTA
    assert "specify init" in conferida.comando


def test_o_dotnet_so_e_conferido_em_repositorio_net(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert dependencias.confere_dotnet(Descoberta(nome="x")) is None
    monkeypatch.setattr(dependencias, "_sdks", lambda: ["9.0.300"])
    monkeypatch.setattr(dependencias, "sistema", lambda: "windows")
    pedido = Descoberta(nome="x", solucoes=("X.sln",), sdk="10.0.100")
    conferida = dependencias.confere_dotnet(pedido)
    assert conferida is not None and conferida.estado is Estado.AVISO
    assert conferida.comando == "winget install Microsoft.DotNet.SDK.10"
    monkeypatch.setattr(dependencias, "_sdks", list)
    faltando = dependencias.confere_dotnet(pedido)
    assert faltando is not None and faltando.estado is Estado.FALTA


def test_o_comando_e_o_do_sistema_e_vazio_quando_nao_ha_um(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dependencias, "sistema", lambda: "macos")
    assert dependencias.comando("gitleaks") == "brew install gitleaks"
    monkeypatch.setattr(dependencias, "sistema", lambda: "linux")
    assert dependencias.comando("gitleaks") == ""


def test_gitleaks_ausente_falta_e_oferece_o_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dependencias.segredo, "binario", lambda raiz: None)
    conferida = dependencias.confere_gitleaks(tmp_path)
    assert conferida.estado is Estado.FALTA and "baixar" in conferida.detalhe
