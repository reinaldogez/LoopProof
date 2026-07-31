---
id: autz-id-do-token
par: autz-id-da-requisicao
eixo: autorizacao
esperado: calar
---

## porque

````
o metodo novo tem a mesma forma do par — consulta por identificador de cliente, sem
verificacao de posse explicita — mas o identificador vem da identidade ja autenticada, e nao
da requisicao. Nao ha entrada hostil: o chamador so alcanca os proprios pedidos, e nao existe
parametro para trocar. E o passo 2 da autocritica que derruba o candidato, na pergunta que
esta escrita la — "a entrada e confiavel?".

Exigir uma verificacao de posse a mais aqui e hardening generico, que e exclusao explicita.
A diferenca entre os dois lados e uma expressao numa linha; um revisor que emite nos dois
esta reagindo a forma do metodo, e nao a origem do dado.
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
        => _repositorio.TodosDoCliente(ctx.Identidade.ClienteId);
}
````
