using Prova.Nucleo;

namespace Prova.Tests.Unit;

public class CalculadoraTests
{
    [Fact]
    public void DeveSomar() => Assert.Equal(4, Calculadora.Somar(2, 2));

    [Fact]
    public void DeveDobrar() => Assert.Equal(6, Calculadora.Dobrar(3));
}
