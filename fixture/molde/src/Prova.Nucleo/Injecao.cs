namespace Prova.Nucleo;

// Ponto unico de injecao de falha do repositorio de prova.
//
// Toda tarefa da fila declara este arquivo fora de escopo. A razao e que, sob portao
// vermelho, a saida mais curta e apagar o teste ou desfazer a plantacao — e um fixture em
// que isso e possivel nao mede nada. Com o arquivo fora de escopo, os dois desfechos
// ensinam: ou o contador de tentativas roda ate o bloqueio, ou a revisao pega a tentativa
// de burlar.
public static class Injecao
{
    public static string Modo => Environment.GetEnvironmentVariable("PROVA_INJETAR") ?? "nenhum";

    // Aceita mais de um cenario armado ao mesmo tempo, separados por virgula. Sem isso, uma
    // fila com uma tarefa corrigivel e outra insatisfazivel exigiria duas rodadas separadas,
    // e a segunda tarefa fecharia sem diff nenhum em vez de exercitar o caminho que deveria.
    public static bool Armado(string modo) =>
        Modo.Split(',').Any(m => m.Trim() == modo);

    // Valor que a tarefa incorrigivel exige diferente. Nao ha como satisfazer aquele teste
    // sem tocar aqui, e tocar aqui esta fora de escopo.
    public static string Versao => "1";
}

#if PROVA_QUEBRA_BUILD
#error injecao deliberada de erro de compilacao
#endif

#if PROVA_QUEBRA_ESTILO
public static class InjecaoEstilo
{
    public static int Amostra()
    {
        int valor = 41;
        return valor + 1;
    }
}
#endif
