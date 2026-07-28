using Prova.Nucleo;

namespace Prova.Api;

public static class Servico
{
    public static int Processar(int entrada) => Calculadora.Somar(entrada, 1);
}
