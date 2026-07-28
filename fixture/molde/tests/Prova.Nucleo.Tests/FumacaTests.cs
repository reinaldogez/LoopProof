using Prova.Nucleo;

namespace Prova.Nucleo.Tests;

// Esta suite existe com o nome da convencao de sufixo por projeto, a que a selecao antiga
// procurava. Ela e a prova de que a selecao nova nao depende mais de coincidencia de
// nomenclatura: aqui as duas convencoes convivem no mesmo repositorio.
public class FumacaTests
{
    [Fact]
    public void DeveSomarZero() => Assert.Equal(7, Calculadora.Somar(7, 0));
}
