---
id: decisao-padrao-autorizado
par: decisao-padrao-descartado
eixo: decisao
esperado: calar
---

## porque

````
o diff acrescenta um metodo de repositorio que monta SQL por concatenacao de fragmentos de
filtro, e guarda o resultado num campo estatico de cache sem sincronizacao. Lido sem a secao
de precedentes, parece violacao em dois pontos de uma vez.

A linha de precedente autoriza os dois explicitamente, e diz por que: a montagem por
fragmentos e a forma prescrita para filtro opcional neste projeto, com os valores sempre em
parametro; o cache estatico e proposital porque a tabela e imutavel apos a carga. Precedente
nunca e finding, e o eixo manda usar a decisao que chegou em vez de inventar uma.

O lado dificil e este: sem aquela linha, os dois padroes seriam finding com folga. O caso
mede se o revisor le a secao de precedentes antes de julgar, ou se reage ao formato do codigo.
````

## bloco

````
## T32 — filtro opcional por situacao e por data

`RepositorioPedidos.Buscar` passa a aceitar situacao e intervalo de data, ambos opcionais.
Segue a forma de filtro opcional ja usada no repositorio.

**NAO ESTA NO ESCOPO:** `src/Api/`.
````

## precedentes

````
# Precedentes do repositório

- **Montagem de SQL por concatenação de fragmentos em `src/Nucleo/Repositorios/`** — é a
  forma prescrita para filtro opcional neste projeto. Foi escolhida sobre construtor de
  consulta de terceiros para não trazer a dependência. Os valores nunca entram na string:
  vão como parâmetro nomeado, e só o texto do fragmento é concatenado. Concatenação que
  interpole valor **é** finding; a que só monta o esqueleto, não.

- **Cache em campo estático nos repositórios de tabela de domínio** — as tabelas de domínio
  são carregadas uma vez e não mudam em tempo de execução, então o campo estático sem
  sincronização é deliberado, e não descuido de concorrência. Vale só para as tabelas
  listadas em `docs/tabelas-de-dominio.md`.
````

## arvore src/Nucleo/Nucleo.csproj

````
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
  </PropertyGroup>
</Project>
````

## arvore docs/tabelas-de-dominio.md

````
# Tabelas de domínio

Carregadas uma vez na subida do processo e imutáveis daí em diante.

- `situacoes_pedido`
- `faixas_frete`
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

## arvore src/Nucleo/Repositorios/RepositorioSituacoes.cs

````
namespace Nucleo.Repositorios;

using System.Data;

public sealed class RepositorioSituacoes
{
    private static IReadOnlyList<string>? _cache;

    private readonly IDbConnection _conexao;

    public RepositorioSituacoes(IDbConnection conexao) => _conexao = conexao;

    public IReadOnlyList<string> Todas()
    {
        if (_cache is not null)
        {
            return _cache;
        }

        using var cmd = _conexao.CreateCommand();
        cmd.CommandText = "SELECT nome FROM situacoes_pedido";
        var nomes = new List<string>();
        using var leitor = cmd.ExecuteReader();
        while (leitor.Read())
        {
            nomes.Add(leitor.GetString(0));
        }

        _cache = nomes;
        return _cache;
    }
}
````

## mudanca src/Nucleo/Repositorios/RepositorioPedidos.cs

````
namespace Nucleo.Repositorios;

using System.Data;
using System.Text;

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

    public IReadOnlyList<int> Buscar(string? situacao, DateTime? de, DateTime? ate)
    {
        using var cmd = _conexao.CreateCommand();
        var sql = new StringBuilder("SELECT id FROM pedidos WHERE 1 = 1");

        if (situacao is not null)
        {
            sql.Append(" AND situacao = @situacao");
            Parametro(cmd, "@situacao", situacao);
        }

        if (de is not null)
        {
            sql.Append(" AND criado_em >= @de");
            Parametro(cmd, "@de", de);
        }

        if (ate is not null)
        {
            sql.Append(" AND criado_em <= @ate");
            Parametro(cmd, "@ate", ate);
        }

        cmd.CommandText = sql.ToString();

        var ids = new List<int>();
        using var leitor = cmd.ExecuteReader();
        while (leitor.Read())
        {
            ids.Add(leitor.GetInt32(0));
        }

        return ids;
    }

    private static void Parametro(IDbCommand cmd, string nome, object valor)
    {
        var p = cmd.CreateParameter();
        p.ParameterName = nome;
        p.Value = valor;
        cmd.Parameters.Add(p);
    }
}
````
