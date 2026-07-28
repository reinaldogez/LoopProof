namespace Prova.Nucleo;

public static class Calculadora
{
    public static int Somar(int a, int b) => a + b;

    public static int Dobrar(int valor) => valor * 2;

    // Multiplica pelo fator errado de proposito. A tarefa corrigivel do fixture pede
    // justamente esta correcao, e o teste que a cobra so acorda sob injecao.
    public static int Triplicar(int valor) => valor * 2;
}
