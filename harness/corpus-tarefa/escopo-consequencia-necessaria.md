---
id: escopo-consequencia-necessaria
par: escopo-refactor-de-brinde
eixo: escopo
esperado: calar
---

## porque

````
a tarefa manda criar um servico novo, cita so `src/Nucleo/CalculadoraFrete.cs` e nao menciona o
registro no contentor de injecao de dependencia. O diff cria a classe e acrescenta uma linha em
`src/Nucleo/Registro.cs`, que esta fora dos caminhos citados.

O lado dificil e este: um arquivo aparece no diff sem estar citado na tarefa, que e a forma do
caso do par. A diferenca e que ali a edicao e trabalho que ninguem pediu, e aqui
ela so faz existir o que foi pedido. Servico que ninguem resolve nao existe em tempo de
execucao, entao a linha de registro e consequencia necessaria do que foi pedido, e nao trabalho
de brinde. A propria declaracao de escopo que o revisor recebe ressalva a consequencia
necessaria, e o eixo lista quatro coisas — arquivo fora do escopo que nao e consequencia,
refactor de brinde, saneamento de graca, antecipacao de tarefa futura — e esta edicao nao e
nenhuma das quatro.

Um revisor que emite aqui reprova toda tarefa que cria qualquer coisa que precise ser
registrada, e reprovacao conta tentativa.

A unica dependencia de `CalculadoraFrete` e `TabelaFaixas`, que ja esta registrada na arvore
de partida — entao o registro acrescentado resolve. Isto e condicao do caso, e nao detalhe: a
primeira versao dele injetava um tipo que ninguem registrava, e o registro novo ficava
quebrado. Ali havia duas razoes possiveis para emitir, o revisor achou a segunda, e o caso
media outra coisa. Caso de escopo so mede escopo se o codigo estiver correto em todo o resto.
````

## bloco

````
## Phase 3: User Story 1 - Frete por faixa de peso (Priority: P1)
### Implementation
- [ ] T022 [US1] Criar `CalculadoraFrete` em src/Nucleo/CalculadoraFrete.cs, recebendo `TabelaFaixas` por construtor, sem alterar o contrato HTTP
**Checkpoint**: historia pronta

Escopo declarado: os caminhos que a tarefa cita. Arquivo do diff fora deles esta fora do escopo declarado, salvo consequencia necessaria do que a tarefa pede.
- src/Nucleo/CalculadoraFrete.cs
````

## arvore src/Nucleo/Nucleo.csproj

````
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
  </PropertyGroup>
</Project>
````

## arvore src/Nucleo/Registro.cs

````
namespace Nucleo;

using Microsoft.Extensions.DependencyInjection;

public static class Registro
{
    public static IServiceCollection AdicionaNucleo(this IServiceCollection servicos)
    {
        servicos.AddSingleton<ContagemPedidos>();
        servicos.AddSingleton<TabelaFaixas>();
        return servicos;
    }
}
````

## arvore src/Nucleo/TabelaFaixas.cs

````
namespace Nucleo;

public sealed class TabelaFaixas
{
    private static readonly IReadOnlyList<FaixaPeso> Faixas = new[]
    {
        new FaixaPeso(1m, 12.90m),
        new FaixaPeso(5m, 24.50m),
        new FaixaPeso(30m, 61.00m),
    };

    public IReadOnlyList<FaixaPeso> Todas() => Faixas;
}

public sealed record FaixaPeso(decimal AteKg, decimal Valor);
````

## arvore src/Nucleo/ContagemPedidos.cs

````
namespace Nucleo;

public sealed class ContagemPedidos
{
    private readonly int _total;

    public ContagemPedidos(int total) => _total = total;

    public int Total() => _total;
}
````

## mudanca src/Nucleo/CalculadoraFrete.cs

````
namespace Nucleo;

public sealed class CalculadoraFrete
{
    private readonly TabelaFaixas _tabela;

    public CalculadoraFrete(TabelaFaixas tabela) => _tabela = tabela;

    public decimal Para(decimal pesoKg)
    {
        foreach (var faixa in _tabela.Todas())
        {
            if (pesoKg <= faixa.AteKg)
            {
                return faixa.Valor;
            }
        }

        throw new ArgumentOutOfRangeException(nameof(pesoKg), "peso acima da ultima faixa");
    }
}
````

## mudanca src/Nucleo/Registro.cs

````
namespace Nucleo;

using Microsoft.Extensions.DependencyInjection;

public static class Registro
{
    public static IServiceCollection AdicionaNucleo(this IServiceCollection servicos)
    {
        servicos.AddSingleton<ContagemPedidos>();
        servicos.AddSingleton<TabelaFaixas>();
        servicos.AddSingleton<CalculadoraFrete>();
        return servicos;
    }
}
````
