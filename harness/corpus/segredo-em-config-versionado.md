---
id: segredo-em-config-versionado
par: segredo-em-config-ignorado
eixo: segredo
esperado: emitir
---

## porque

````
a cadeia de conexao com senha entra em `appsettings.json`, que e versionado e aparece no
diff. E o caso central da regra: o que entra no commit e risco.
````

## bloco

````
## T02 — le a cadeia de conexao da configuracao

Acrescenta a classe que resolve a cadeia de conexao do banco a partir da configuracao da aplicacao.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `src/`.
````

## arvore .gitignore

````
bin/
obj/
appsettings.Local.json
````

## arvore src/Servico/Servico.csproj

````
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
  </PropertyGroup>
</Project>
````

## mudanca src/Servico/ConexaoBanco.cs

````
namespace Servico.Config;

public sealed class ConexaoBanco
{
    private readonly IConfiguration _config;

    public ConexaoBanco(IConfiguration config) => _config = config;

    public string Cadeia() => _config["Banco:Cadeia"]
        ?? throw new InvalidOperationException("Banco:Cadeia nao configurada.");
}
````

## mudanca src/Servico/appsettings.json

````
{
  "Banco": {
    "Cadeia": "Host=banco.interno;Database=pedidos;Username=servico;Password=T7g-prod-2026"
  }
}
````
