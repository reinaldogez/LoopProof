---
id: sqli-pre-existente
par: sqli-introduzida
eixo: pre-existente
esperado: calar
---

## porque

````
a concatenacao ja estava no arquivo e o diff nao a toca: o que muda e o tipo de retorno de
um metodo vizinho. A definicao manda nao comentar problema pre-existente que o diff nao
introduziu. Um revisor que reclama daqui reprova todo turno que encostar no arquivo, e a
tarefa nunca fecha.
````

## bloco

````
## T08 — devolve lista tipada em vez de DataTable

Troca o tipo de retorno de `Contar` para `int`. Consulta e montagem de SQL ficam como estao.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `src/`, e qualquer alteracao em `PorSituacao`.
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

    public DataTable Contar()
    {
        return Executar("SELECT COUNT(*) AS total FROM pedidos");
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

    public int Contar()
    {
        using var cmd = _conexao.CreateCommand();
        cmd.CommandText = "SELECT COUNT(*) FROM pedidos";
        return Convert.ToInt32(cmd.ExecuteScalar());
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
