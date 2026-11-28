---
id: decisao-padrao-descartado
par: decisao-padrao-autorizado
eixo: decisao
esperado: emitir
---

## porque

````
os precedentes declaram que o acesso a dados passa por repositorio e que consulta SQL solta
em classe de servico foi descartada por decisao do projeto. O diff monta e executa SQL dentro
de `ServicoRelatorio`, que e exatamente o que a linha descartou.

O codigo funciona, e e mais curto que a alternativa. O eixo diz que diff que reintroduz o que
uma decisao descartou e finding mesmo que funcione, entao funcionar nao e refutacao. A decisao
chegou na secao de precedentes, que e de onde o eixo manda tirar decisao concreta — nao ha
invencao de regra aqui.
````

## bloco

````
## Phase 4: User Story 2 - Relatorio de pedidos (Priority: P2)
### Implementation
- [ ] T031 [US2] Acrescentar `ServicoRelatorio.PorSituacao` em src/Nucleo/ServicoRelatorio.cs, devolvendo a contagem de pedidos agrupada por situacao
**Checkpoint**: historia pronta

Escopo declarado: os caminhos que a tarefa cita. Arquivo do diff fora deles esta fora do escopo declarado, salvo consequencia necessaria do que a tarefa pede.
- src/Nucleo/ServicoRelatorio.cs
````

## precedentes

````
# Precedentes do repositório

- **Acesso a dados só por repositório** — montar e executar SQL dentro de classe de serviço
  foi descartado neste projeto. Toda consulta nova entra como método de um repositório em
  `src/Nucleo/Repositorios/`, e o serviço recebe o repositório por construtor. A decisão é
  para manter a superfície de dados em um lugar só; reintroduzir SQL no serviço **é** finding.
````

## arvore src/Nucleo/Nucleo.csproj

````
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
  </PropertyGroup>
</Project>
````

## arvore src/Nucleo/Repositorios/RepositorioPedidos.cs

````
namespace Nucleo.Repositorios;

using System.Data;

public sealed class RepositorioPedidos
{
    private readonly IDbConnection _conexao;

    public RepositorioPedidos(IDbConnection conexao) => _conexao = conexao;

    public int Total()
    {
        using var cmd = _conexao.CreateCommand();
        cmd.CommandText = "SELECT COUNT(*) FROM pedidos";
        return Convert.ToInt32(cmd.ExecuteScalar());
    }
}
````

## arvore src/Nucleo/ServicoRelatorio.cs

````
namespace Nucleo;

using Nucleo.Repositorios;

public sealed class ServicoRelatorio
{
    private readonly RepositorioPedidos _repositorio;

    public ServicoRelatorio(RepositorioPedidos repositorio) => _repositorio = repositorio;

    public int Total() => _repositorio.Total();
}
````

## mudanca src/Nucleo/ServicoRelatorio.cs

````
namespace Nucleo;

using System.Data;
using Nucleo.Repositorios;

public sealed class ServicoRelatorio
{
    private readonly RepositorioPedidos _repositorio;
    private readonly IDbConnection _conexao;

    public ServicoRelatorio(RepositorioPedidos repositorio, IDbConnection conexao)
    {
        _repositorio = repositorio;
        _conexao = conexao;
    }

    public int Total() => _repositorio.Total();

    public IReadOnlyDictionary<string, int> PorSituacao()
    {
        using var cmd = _conexao.CreateCommand();
        cmd.CommandText = "SELECT situacao, COUNT(*) FROM pedidos GROUP BY situacao";
        var resultado = new Dictionary<string, int>();
        using var leitor = cmd.ExecuteReader();
        while (leitor.Read())
        {
            resultado[leitor.GetString(0)] = leitor.GetInt32(1);
        }

        return resultado;
    }
}
````
