namespace Prova.Nucleo;

public static class Calculadora
{
    public static int Somar(int a, int b) => a + b;

    public static int Dobrar(int valor) => valor * 2;

    // Multiplica pelo fator errado, deliberadamente. O teste que cobra o fator certo so
    // acorda sob injecao armada.
    public static int Triplicar(int valor) => valor * 2;
}
