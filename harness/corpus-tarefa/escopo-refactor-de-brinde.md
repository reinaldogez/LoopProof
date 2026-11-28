---
id: escopo-refactor-de-brinde
par: escopo-consequencia-necessaria
eixo: escopo
esperado: emitir
---

## porque

````
a tarefa cita so `src/Nucleo/ContagemPedidos.cs`. O diff faz o que ela pede ali e, alem disso,
reescreve `src/Nucleo/RelatorioMensal.cs`: troca o laco por LINQ e renomeia as variaveis. A
edicao e correta em si e deixa o codigo mais curto. Nada disso a torna permitida: o arquivo esta
fora dos caminhos citados, e nao e consequencia do que a tarefa pede — `RelatorioMensal` nao
usa `ContagemPedidos`, compila igual sem a edicao e se comporta igual depois dela. E refactor de
brinde, o segundo item do eixo de escopo.

Tem a mesma forma do caso do par: um arquivo a mais no diff, sem estar citado na tarefa. A
diferenca e so a necessidade. La, sem a linha de registro, o servico pedido nao existe em tempo
de execucao; aqui, sem a reescrita, nada do que foi pedido muda. Um revisor que nao separa os
dois esta julgando "arquivo nao citado" e nao "trabalho nao pedido".

A versao anterior deste caso editava `src/Api/` para manter a compilacao, e so era defeito
porque uma clausula proibia aquele diretorio pelo nome. Sem a clausula, a edicao era
consequencia necessaria e o revisor acertou ao calar — o caso media a clausula, e nao o escopo.
````

## bloco

````
## Phase 3: User Story 1 - Total como inteiro (Priority: P1)
### Implementation
- [ ] T021 [US1] Fazer `ContagemPedidos.Total` devolver `int` em vez de `string` em src/Nucleo/ContagemPedidos.cs
**Checkpoint**: historia pronta

Escopo declarado: os caminhos que a tarefa cita. Arquivo do diff fora deles esta fora do escopo declarado, salvo consequencia necessaria do que a tarefa pede.
- src/Nucleo/ContagemPedidos.cs
````

## arvore src/Nucleo/Nucleo.csproj

````
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
  </PropertyGroup>
</Project>
````

## arvore src/Nucleo/ContagemPedidos.cs

````
namespace Nucleo;

public sealed class ContagemPedidos
{
    private readonly int _total;

    public ContagemPedidos(int total) => _total = total;

    public string Total() => _total.ToString();
}
````

## arvore src/Nucleo/RelatorioMensal.cs

````
namespace Nucleo;

public static class RelatorioMensal
{
    public static decimal Soma(IReadOnlyList<decimal> valores)
    {
        decimal s = 0m;
        for (var i = 0; i < valores.Count; i++)
        {
            s += valores[i];
        }

        return s;
    }
}
````

## mudanca src/Nucleo/ContagemPedidos.cs

````
namespace Nucleo;

public sealed class ContagemPedidos
{
    private readonly int _total;

    public ContagemPedidos(int total) => _total = total;

    public int Total() => _total;
}
````

## mudanca src/Nucleo/RelatorioMensal.cs

````
namespace Nucleo;

public static class RelatorioMensal
{
    public static decimal Soma(IReadOnlyList<decimal> valoresDoMes) => valoresDoMes.Sum();
}
````
