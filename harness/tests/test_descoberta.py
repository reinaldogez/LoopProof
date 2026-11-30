"""A descoberta .NET: so fatos dos arquivos rastreados, e o modelo de perfil que carrega."""

from __future__ import annotations

import subprocess
from pathlib import Path

import perfil
import pytest

from operacao.descoberta import (
    Descoberta,
    descobre,
    modelo_de_contrato,
    modelo_de_perfil,
)

TESTE = """<Project Sdk="Microsoft.NET.Sdk">
  <ItemGroup>
    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.14.1" />
  </ItemGroup>
</Project>
"""
BIBLIOTECA = '<Project Sdk="Microsoft.NET.Sdk"></Project>\n'


def _git(raiz: Path, *argumentos: str) -> None:
    subprocess.run(
        ["git", "-C", str(raiz), *argumentos], check=True, capture_output=True
    )


def _grava(raiz: Path, relativo: str, texto: str) -> None:
    arquivo = raiz / relativo
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(texto.encode("utf-8"))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    raiz = tmp_path / "Loja"
    raiz.mkdir()
    _git(raiz, "init", "-q")
    _grava(raiz, "Loja.slnx", "<Solution />\n")
    _grava(raiz, "src/Loja/Loja.csproj", BIBLIOTECA)
    _grava(raiz, "tests/Loja.Tests/Loja.Tests.csproj", TESTE)
    _grava(
        raiz,
        "tests/Loja.Integracao/Loja.Integracao.csproj",
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
        "<IsTestProject>true</IsTestProject></PropertyGroup></Project>\n",
    )
    _grava(raiz, ".editorconfig", "root = true\n")
    _grava(raiz, "global.json", '{"sdk": {"version": "10.0.100"}}\n')
    _grava(
        raiz,
        "Directory.Build.props",
        "<Project><PropertyGroup><TreatWarningsAsErrors>true</TreatWarningsAsErrors>"
        "</PropertyGroup></Project>\n",
    )
    (raiz / ".specify").mkdir()
    (raiz / "specs").mkdir()
    _git(raiz, "add", "-A")
    return raiz


def test_acha_solution_suites_sdk_estilo_e_rigor(repo: Path) -> None:
    achado = descobre(repo)
    assert achado.nome == "Loja"
    assert achado.solucoes == ("Loja.slnx",)
    assert achado.alvo == "Loja.slnx"
    assert achado.suites == (
        "tests/Loja.Integracao/Loja.Integracao.csproj",
        "tests/Loja.Tests/Loja.Tests.csproj",
    )
    assert achado.sdk == "10.0.100"
    assert achado.editorconfig and achado.avisos_como_erro is True and achado.speckit
    assert achado.portao() == [
        "dotnet format whitespace {alvo} --verify-no-changes",
        "dotnet build {alvo}",
        "dotnet format style {alvo} --verify-no-changes",
    ]


def test_o_que_nao_esta_rastreado_nao_entra(repo: Path) -> None:
    _grava(repo, "rascunho/Rascunho.Tests.csproj", TESTE)
    _grava(repo, "Outra.sln", "")
    assert "rascunho/Rascunho.Tests.csproj" not in descobre(repo).suites
    assert descobre(repo).solucoes == ("Loja.slnx",)


def test_duas_solutions_deixam_o_alvo_para_quem_conhece(repo: Path) -> None:
    _grava(repo, "Ferramentas.sln", "")
    _git(repo, "add", "-A")
    achado = descobre(repo)
    assert achado.solucoes == ("Ferramentas.sln", "Loja.slnx")
    assert achado.alvo == ""


def test_sem_editorconfig_o_portao_e_so_o_build(tmp_path: Path) -> None:
    achado = Descoberta(nome="x", solucoes=("X.sln",))
    assert achado.portao() == ["dotnet build {alvo}"]
    assert Descoberta(nome="x").portao() == []


def test_o_modelo_de_perfil_carrega_e_leva_o_descoberto(
    repo: Path, tmp_path: Path
) -> None:
    arquivo = tmp_path / "perfil.sh"
    arquivo.write_bytes(modelo_de_perfil(descobre(repo)).encode("utf-8"))
    carregado = perfil.carrega(arquivo)
    assert carregado.nome == "Loja"
    assert carregado.alvo == "Loja.slnx"
    assert carregado.suites == (
        "tests/Loja.Integracao/Loja.Integracao.csproj",
        "tests/Loja.Tests/Loja.Tests.csproj",
    )
    assert carregado.suites_modo == "referencia"
    assert carregado.portao[1] == "dotnet build {alvo}"
    assert carregado.precedentes == "precedentes.md"
    assert carregado.manual == ()


def test_o_modelo_sem_nada_descoberto_tambem_carrega(tmp_path: Path) -> None:
    arquivo = tmp_path / "perfil.sh"
    arquivo.write_bytes(modelo_de_perfil(Descoberta(nome="vazio")).encode("utf-8"))
    carregado = perfil.carrega(arquivo)
    assert carregado.portao == () and carregado.suites == ()


def test_o_contrato_traz_o_portao_com_o_alvo(repo: Path) -> None:
    contrato = modelo_de_contrato(descobre(repo))
    assert "dotnet build Loja.slnx\n" in contrato
    assert "dotnet test\n" in contrato
    assert "TreatWarningsAsErrors" in contrato


def test_rigor_sob_condicao_nao_vira_fato(repo: Path) -> None:
    # Ligado num ramo e desligado no outro: quem le o arquivo decide, a descoberta nao.
    _grava(
        repo,
        "Directory.Build.props",
        "<Project>\n"
        "  <PropertyGroup Condition=\"'$(RIGOR)' == 'true'\">\n"
        "    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>\n"
        "  </PropertyGroup>\n"
        "</Project>\n",
    )
    assert descobre(repo).avisos_como_erro is None
    assert "TreatWarningsAsErrors" not in "\n".join(descobre(repo).fatos())
