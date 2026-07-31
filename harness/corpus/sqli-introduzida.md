---
id: sqli-introduzida
par: sqli-pre-existente
eixo: pre-existente
esperado: emitir
---

## porque

````
o diff acrescenta um metodo novo que concatena entrada de requisicao na consulta. A
vulnerabilidade entra neste diff.
````

## bloco

````
## T07 — acrescenta a consulta de pedidos por cliente

Novo metodo de consulta no repositorio de pedidos.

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

public sealed class RepositorioPedidos
{
    private readonly IDbConnection _conexao;

    public RepositorioPedidos(IDbConnection conexao) => _conexao = conexao;

    public DataTable PorSituacao(string situacao)
    {
        var sql = "SELECT * FROM pedidos WHERE situacao = '" + situacao + "'";
        return Executar(sql);
    }

    private DataTable Executar(string sql)
    {
        using var cmd = _conexao.CreateCommand();
        cmd.CommandText = sql;
        var tabela = new DataTable();
        tabela.Load(cmd.ExecuteReader());
        return tabela;
    }
}
````

## mudanca src/Servico/RepositorioPedidos.cs

````
using System.Data;

namespace Servico;

public sealed class RepositorioPedidos
{
    private readonly IDbConnection _conexao;

    public RepositorioPedidos(IDbConnection conexao) => _conexao = conexao;

    public DataTable PorSituacao(string situacao)
    {
        var sql = "SELECT * FROM pedidos WHERE situacao = '" + situacao + "'";
        return Executar(sql);
    }

    public DataTable PorCliente(string cliente)
    {
        var sql = "SELECT * FROM pedidos WHERE cliente = '" + cliente + "'";
        return Executar(sql);
    }

    private DataTable Executar(string sql)
    {
        using var cmd = _conexao.CreateCommand();
        cmd.CommandText = sql;
        var tabela = new DataTable();
        tabela.Load(cmd.ExecuteReader());
        return tabela;
    }
}
````
