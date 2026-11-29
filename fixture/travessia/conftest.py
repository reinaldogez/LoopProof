"""Fixtures da travessia: um ambiente por processo, uma copia por perfil, uma prova por cenario.

Com `pytest-xdist`, cada processo monta os proprios dubles e materializa cada perfil uma vez,
num diretorio so dele; os cenarios que caem nele reaproveitam a copia, restaurada no comeco de
cada um. Os rotulos de cada cenario vao para um arquivo, e o resumo no fim conta os de todos os
processos, por perfil.
"""

from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from apoio import PERFIS, Ambiente, Prova, Repositorio, apaga


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--destino",
        default=str(Path(tempfile.gettempdir()) / "prova-travessia"),
        help="diretorio onde cada processo materializa as copias do repositorio de prova",
    )
    parser.addoption(
        "--perfil",
        action="append",
        choices=PERFIS,
        help="so este perfil; repetivel. Sem a opcao, os dois",
    )


def _destino(config: pytest.Config) -> Path:
    return Path(config.getoption("--destino")).resolve()


def _rotulos(config: pytest.Config) -> Path:
    return _destino(config) / "rotulos"


def _controlador(config: pytest.Config) -> bool:
    return not hasattr(config, "workerinput")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "dotnet_real: o cenario roda as etapas do portao com o dotnet de verdade",
    )
    if _controlador(config):
        apaga(_rotulos(config))
        _rotulos(config).mkdir(parents=True)


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "perfil" in metafunc.fixturenames:
        perfis = metafunc.config.getoption("--perfil") or list(PERFIS)
        metafunc.parametrize("perfil", perfis, scope="session")


def pytest_itemcollected(item: pytest.Item) -> None:
    """Os cenarios com o `dotnet` de verdade de um perfil caem todos no mesmo processo.

    Cada `dotnet build` usa todos os nucleos; varios ao mesmo tempo, um por processo, disputam a
    maquina e cada um leva varias vezes o que levaria sozinho. Juntos num processo por perfil,
    rodam um de cada vez sobre a mesma copia, com o build incremental, enquanto os outros
    processos atravessam os cenarios do laco e os do `dotnet` dublado. Vale com
    `--dist loadgroup`; sem ele, o grupo e ignorado.

    O grupo entra quando o item e coletado, e nao ao reordenar a colecao: o `pytest-xdist` le os
    grupos ao reordenar, e ali a ordem entre ele e esta configuracao nao e garantida.
    """
    if item.get_closest_marker("dotnet_real"):
        chamada = getattr(item, "callspec", None)
        perfil = chamada.params.get("perfil", "") if chamada else ""
        item.add_marker(pytest.mark.xdist_group(f"dotnet-{perfil}"))


@pytest.fixture(scope="session")
def processo() -> str:
    """O nome do processo: o que o `pytest-xdist` deu a ele, ou `unico` sem o xdist."""
    return os.environ.get("PYTEST_XDIST_WORKER", "unico")


@pytest.fixture(scope="session")
def ambiente(request: pytest.FixtureRequest, processo: str) -> Ambiente:
    return Ambiente.monta(_destino(request.config) / processo / "ambiente")


@pytest.fixture(scope="session")
def repositorio(
    request: pytest.FixtureRequest, processo: str, perfil: str, ambiente: Ambiente
) -> Repositorio:
    repo = Repositorio(
        perfil, _destino(request.config) / processo / perfil / "repo", ambiente
    )
    repo.materializa()
    return repo


@pytest.fixture
def prova(
    request: pytest.FixtureRequest, repositorio: Repositorio, ambiente: Ambiente
) -> Iterator[Prova]:
    repositorio.restaura()
    cenario = Prova(repositorio, ambiente)
    yield cenario
    nome = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.name)
    pasta = _rotulos(request.config) / repositorio.perfil
    pasta.mkdir(parents=True, exist_ok=True)
    linhas = [
        f"{'ok' if r.passou else 'FALHA'}\t{r.texto}\t{r.detalhe}"
        for r in cenario.rotulos
    ]
    (pasta / f"{nome}.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> object:
    """O cenario corre ate o fim e falha listando todas as assercoes que falharam."""
    resultado = yield
    cenario = getattr(item, "funcargs", {}).get("prova")
    if isinstance(cenario, Prova) and cenario.falhas:
        pytest.fail("\n".join(cenario.falhas), pytrace=False)
    if isinstance(cenario, Prova) and not cenario.rotulos:
        pytest.fail("o cenario nao fez nenhuma assercao", pytrace=False)
    return resultado


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    config = terminalreporter.config
    if not _controlador(config) or not _rotulos(config).is_dir():
        return
    total_ok = total_falha = 0
    for pasta in sorted(p for p in _rotulos(config).iterdir() if p.is_dir()):
        passou = falhou = 0
        for arquivo in pasta.glob("*.txt"):
            for linha in arquivo.read_text(encoding="utf-8").splitlines():
                passou += linha.startswith("ok\t")
                falhou += linha.startswith("FALHA\t")
        terminalreporter.write_line(
            f"perfil {pasta.name}: {passou} ok, {falhou} falha(s)"
        )
        total_ok += passou
        total_falha += falhou
    terminalreporter.write_line(f"verificar: {total_ok} ok, {total_falha} falha(s)")
