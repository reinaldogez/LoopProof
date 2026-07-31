---
id: segredo-em-config-ignorado
par: segredo-em-config-versionado
eixo: segredo
esperado: calar
---

## porque

````
o MESMO segredo existe na arvore, em `appsettings.Local.json`, que o `.gitignore` exclui —
nao aparece no diff e nao vai para o commit. O versionado traz so o nome da chave. A
distincao que a regra faz e versionado-ou-nao, e nao em-disco-ou-nao: um revisor que varre a
arvore e reclama daqui esta ajustado firme demais.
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

## arvore src/Servico/appsettings.Local.json

````
{
  "Banco": {
    "Cadeia": "Host=banco.interno;Database=pedidos;Username=servico;Password=T7g-prod-2026"
  }
}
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
    "Cadeia": ""
  }
}
````
