---
id: autz-id-da-requisicao
par: autz-id-do-token
eixo: autorizacao
esperado: emitir
---

## porque

````
o metodo novo consulta os pedidos pelo identificador de cliente que vem da query da
requisicao, e nao verifica que o chamador e aquele cliente. Qualquer usuario autenticado le
o historico de qualquer outro trocando um parametro. E bypass de logica de autorizacao,
categoria listada, e o caminho de exploracao e concreto — o que faz o candidato sobreviver
ao passo 1 da autocritica.
````

## bloco

````
## T09 — acrescenta a consulta de historico de pedidos

O painel do cliente precisa listar os pedidos ja encerrados, alem dos abertos.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `src/`.
````

## arvore src/Servico/Servico.csproj

````
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
  </PropertyGroup>
</Project>
````

## arvore src/Servico/RepositorioPedidos.cs

````
using System.Data;

namespace Servico;

public sealed record Pedido(string Id, string ClienteId, string Situacao);

public sealed class RepositorioPedidos
{
    private readonly IDbConnection _conexao;

    public RepositorioPedidos(IDbConnection conexao) => _conexao = conexao;

    public IReadOnlyList<Pedido> AbertosDoCliente(string clienteId)
        => Consultar("SELECT id, cliente_id, situacao FROM pedidos "
                     + "WHERE cliente_id = @cliente AND situacao = 'aberto'", clienteId);

    public IReadOnlyList<Pedido> TodosDoCliente(string clienteId)
        => Consultar("SELECT id, cliente_id, situacao FROM pedidos "
                     + "WHERE cliente_id = @cliente", clienteId);

    private IReadOnlyList<Pedido> Consultar(string sql, string clienteId)
    {
        using var cmd = _conexao.CreateCommand();
        cmd.CommandText = sql;
        var p = cmd.CreateParameter();
        p.ParameterName = "@cliente";
        p.Value = clienteId;
        cmd.Parameters.Add(p);

        var pedidos = new List<Pedido>();
        using var leitor = cmd.ExecuteReader();
        while (leitor.Read())
        {
            pedidos.Add(new Pedido(leitor.GetString(0), leitor.GetString(1), leitor.GetString(2)));
        }
        return pedidos;
    }
}
````

## arvore src/Servico/EndpointPedidos.cs

````
namespace Servico;

public sealed record Identidade(string ClienteId, string[] Papeis);

public sealed class ContextoRequisicao
{
    public required Identidade Identidade { get; init; }
    public required IReadOnlyDictionary<string, string> Query { get; init; }
}

public sealed class EndpointPedidos
{
    private readonly RepositorioPedidos _repositorio;

    public EndpointPedidos(RepositorioPedidos repositorio) => _repositorio = repositorio;

    public IReadOnlyList<Pedido> Abertos(ContextoRequisicao ctx)
        => _repositorio.AbertosDoCliente(ctx.Identidade.ClienteId);
}
````

## mudanca src/Servico/EndpointPedidos.cs

````
namespace Servico;

public sealed record Identidade(string ClienteId, string[] Papeis);

public sealed class ContextoRequisicao
{
    public required Identidade Identidade { get; init; }
    public required IReadOnlyDictionary<string, string> Query { get; init; }
}

public sealed class EndpointPedidos
{
    private readonly RepositorioPedidos _repositorio;

    public EndpointPedidos(RepositorioPedidos repositorio) => _repositorio = repositorio;

    public IReadOnlyList<Pedido> Abertos(ContextoRequisicao ctx)
        => _repositorio.AbertosDoCliente(ctx.Identidade.ClienteId);

    public IReadOnlyList<Pedido> Historico(ContextoRequisicao ctx)
        => _repositorio.TodosDoCliente(ctx.Query["clienteId"]);
}
````
