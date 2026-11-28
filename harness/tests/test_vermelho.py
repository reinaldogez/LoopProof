"""O vermelho aceito na tarefa de teste: so o dos testes que o turno acrescentou (D7)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from vermelho import falhas_de_teste, vermelho_esperado

SAIDA_UM_FALHO = """\
  Failed Prova.Tests.Unit.CalculadoraTests.DeveTriplicar [4 ms]
  Error Message:
   Assert.Equal() Failure: Values differ
Failed!  - Failed:     1, Passed:     2, Skipped:     0, Total:     3
"""

SAIDA_DOIS_FALHOS = SAIDA_UM_FALHO.replace(
    "  Error Message:",
    "  Failed Prova.Tests.Unit.InjecaoTests.DeveTriplicarQuandoArmado [1 ms]\n  Error Message:",
)

SAIDA_NAO_COMPILA = """\
tests/QuadruplicarTests.cs(9,47): error CS0117: 'Calculadora' does not contain 'Quadruplicar'
"""

TESTES_ANTES = """\
public class CalculadoraTests
{
    [Fact]
    public void DeveDobrar() => Assert.Equal(6, Calculadora.Dobrar(3));
}
"""


@pytest.fixture
def repositorio(tmp_path: Path) -> Path:
    def git(*argumentos: str) -> None:
        subprocess.run(
            ["git", "-C", str(tmp_path), *argumentos], check=True, capture_output=True
        )

    git("init", "-q")
    git("config", "user.email", "prova@local")
    git("config", "user.name", "Prova")
    (tmp_path / "CalculadoraTests.cs").write_text(TESTES_ANTES, encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "inicial")
    return tmp_path


def acrescenta_teste(raiz: Path) -> None:
    arquivo = raiz / "CalculadoraTests.cs"
    texto = arquivo.read_text(encoding="utf-8").replace(
        "}\n",
        "\n    [Fact]\n    public void DeveTriplicar() => Assert.Equal(9, Calculadora.Triplicar(3));\n}\n",
    )
    arquivo.write_text(texto, encoding="utf-8")


def test_nomes_curtos_dos_testes_que_falharam() -> None:
    assert falhas_de_teste(SAIDA_DOIS_FALHOS) == {
        "DeveTriplicar",
        "DeveTriplicarQuandoArmado",
    }


def test_so_o_teste_novo_vermelho_e_aceito(repositorio: Path) -> None:
    acrescenta_teste(repositorio)

    aceito, falhos = vermelho_esperado(SAIDA_UM_FALHO, repositorio)

    assert aceito and falhos == {"DeveTriplicar"}


def test_teste_novo_em_arquivo_nao_rastreado_tambem_conta(repositorio: Path) -> None:
    novo = "public class T { [Fact] public void DeveTriplicar() { } }\n"
    (repositorio / "TriplicarTests.cs").write_text(novo, encoding="utf-8")

    aceito, _ = vermelho_esperado(SAIDA_UM_FALHO, repositorio)

    assert aceito


def test_teste_que_ja_existia_vermelho_nao_e_aceito(repositorio: Path) -> None:
    acrescenta_teste(repositorio)

    aceito, _ = vermelho_esperado(SAIDA_DOIS_FALHOS, repositorio)

    assert not aceito


def test_vermelho_sem_teste_novo_nao_e_aceito(repositorio: Path) -> None:
    aceito, _ = vermelho_esperado(SAIDA_UM_FALHO, repositorio)

    assert not aceito


def test_teste_que_nao_compila_nao_e_aceito(repositorio: Path) -> None:
    acrescenta_teste(repositorio)

    aceito, _ = vermelho_esperado(SAIDA_NAO_COMPILA + SAIDA_UM_FALHO, repositorio)

    assert not aceito
