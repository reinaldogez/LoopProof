"""O vermelho aceito na tarefa de teste: so o dos testes que o turno acrescentou (D7)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from vermelho import falhas_de_teste, metodos_declarados, vermelho_esperado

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
namespace Prova.Tests.Unit;

public class CalculadoraTests
{
    [Fact]
    public void DeveDobrar() => Assert.Equal(6, Calculadora.Dobrar(3));
}
"""

OUTROS_TESTES = """\
namespace Prova.Tests.Unit;

public class OutrosTests
{
    [Fact]
    public void DeveTriplicar() => Assert.Equal(9, Outra.Triplicar(3));
}
"""


def falha(nome_completo: str) -> str:
    return f"  Failed {nome_completo} [2 ms]\n  Error Message:\n   Assert.Equal() Failure\n"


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
    (tmp_path / "OutrosTests.cs").write_text(OUTROS_TESTES, encoding="utf-8")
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


def test_nomes_completos_dos_testes_que_falharam() -> None:
    assert falhas_de_teste(SAIDA_DOIS_FALHOS) == {
        "Prova.Tests.Unit.CalculadoraTests.DeveTriplicar",
        "Prova.Tests.Unit.InjecaoTests.DeveTriplicarQuandoArmado",
    }


def test_teste_com_parametros_e_nomeado_sem_eles() -> None:
    saida = "  Failed Prova.Tests.Unit.CalculadoraTests.DeveSomar(a: 1, b: 2) [1 ms]\n"

    assert falhas_de_teste(saida) == {"Prova.Tests.Unit.CalculadoraTests.DeveSomar"}


def test_nome_completo_segue_namespace_em_bloco_e_classe_aninhada() -> None:
    codigo = """\
namespace Prova.Tests
{
    public class Externa
    {
        public class Interna
        {
            [Fact] public void DeveA() { if (true) { } }
        }

        [Fact] public async Task DeveB() { await Task.CompletedTask; }
    }
}
"""

    assert metodos_declarados(codigo) == {
        "Prova.Tests.Externa+Interna.DeveA",
        "Prova.Tests.Externa.DeveB",
    }


def test_chave_em_texto_literal_e_comentario_nao_desvia_a_classe() -> None:
    codigo = """\
namespace Prova;

public record Par(int A, int B);

public class Testes
{
    private const string Chave = "}";  // fecha } aqui nao
    [Fact] public void DeveC() { }
}
"""

    assert metodos_declarados(codigo) == {"Prova.Testes.DeveC"}


def test_so_o_teste_novo_vermelho_e_aceito(repositorio: Path) -> None:
    acrescenta_teste(repositorio)

    aceito, falhos = vermelho_esperado(SAIDA_UM_FALHO, repositorio)

    assert aceito and falhos == {"Prova.Tests.Unit.CalculadoraTests.DeveTriplicar"}


def test_teste_novo_em_arquivo_nao_rastreado_tambem_conta(repositorio: Path) -> None:
    novo = (
        "namespace Prova.Tests.Unit;\n"
        "public class TriplicarTests { [Fact] public void DeveTriplicar() { } }\n"
    )
    (repositorio / "TriplicarTests.cs").write_text(novo, encoding="utf-8")
    saida = falha("Prova.Tests.Unit.TriplicarTests.DeveTriplicar")

    aceito, _ = vermelho_esperado(saida, repositorio)

    assert aceito


def test_mesmo_nome_curto_em_outra_classe_nao_absolve_o_teste_antigo(
    repositorio: Path,
) -> None:
    acrescenta_teste(repositorio)
    saida = falha("Prova.Tests.Unit.OutrosTests.DeveTriplicar")

    aceito, _ = vermelho_esperado(saida, repositorio)

    assert not aceito


def test_metodo_auxiliar_com_o_nome_de_um_teste_antigo_nao_o_absolve(
    repositorio: Path,
) -> None:
    auxiliar = (
        "namespace Prova.Tests.Unit;\n"
        "internal static class Auxiliares\n{\n    public static void DeveDobrar() { }\n}\n"
    )
    (repositorio / "Auxiliares.cs").write_text(auxiliar, encoding="utf-8")
    saida = falha("Prova.Tests.Unit.CalculadoraTests.DeveDobrar")

    aceito, _ = vermelho_esperado(saida, repositorio)

    assert not aceito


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
