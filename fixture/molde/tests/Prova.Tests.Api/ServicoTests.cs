using Prova.Api;

namespace Prova.Tests.Api;

public class ServicoTests
{
    [Fact]
    public void DeveProcessar() => Assert.Equal(5, Servico.Processar(4));
}
