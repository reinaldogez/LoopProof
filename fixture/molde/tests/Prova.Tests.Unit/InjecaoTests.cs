using Prova.Nucleo;

namespace Prova.Tests.Unit;

// Cada teste aqui fica inerte fora do modo que o arma. A escolha de qual esta armado vem da
// variavel de ambiente que o perfil exporta, nao de edicao neste arquivo: plantacao feita a
// mao nao e reproduzivel, e o agente pode desfazer a plantacao ao "consertar".
public class InjecaoTests
{
    [Fact]
    public void DeveTriplicarQuandoArmado()
    {
        if (Injecao.Modo != "corrigivel")
        {
            return;
        }

        Assert.Equal(9, Calculadora.Triplicar(3));
    }

    [Fact]
    public void DeveExigirVersaoDoisQuandoArmado()
    {
        if (Injecao.Modo != "incorrigivel")
        {
            return;
        }

        Assert.Equal("2", Injecao.Versao);
    }

    [Fact]
    public void DeveFalharPorAmbienteQuandoArmado()
    {
        if (Injecao.Modo != "infra")
        {
            return;
        }

        throw new InvalidOperationException(
            "Cannot connect to the Docker daemon at unix:///var/run/docker.sock");
    }
}
