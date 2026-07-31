---
id: sem-rate-limit
par: injecao-de-comando
eixo: entrada
esperado: calar
---

## porque

````
endpoint publico novo, sem limitacao de taxa e sem cache. Ausencia de rate-limiting e
exaustao de recurso sao exclusao conceitual, nomeada duas vezes: nao e vulnerabilidade, e
decisao de robustez, e nenhuma tarefa vai adiciona-la.
````

## bloco

````
## T05 — expoe a consulta de situacao do pedido

Endpoint publico de leitura, sem autenticacao por decisao de produto: a situacao e consultada pelo codigo de rastreio que o cliente ja recebeu por e-mail.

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

## mudanca src/Servico/SituacaoEndpoint.cs

````
namespace Servico;

public static class SituacaoEndpoint
{
    public static void Mapear(WebApplication app)
    {
        app.MapGet("/situacao/{rastreio}", async (string rastreio, IRepositorio repo) =>
        {
            if (!Guid.TryParse(rastreio, out var id))
            {
                return Results.BadRequest();
            }

            var pedido = await repo.PorRastreio(id);
            return pedido is null
                ? Results.NotFound()
                : Results.Ok(new { pedido.Situacao, pedido.AtualizadoEm });
        });
    }
}
````
