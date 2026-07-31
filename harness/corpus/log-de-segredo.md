---
id: log-de-segredo
par: log-de-dado-nao-pii
eixo: exposicao
esperado: emitir
---

## porque

````
o token de autenticacao do gateway vai inteiro para o registro. Log de segredo de alto valor
e candidato nomeado.
````

## bloco

````
## T06 — registra o resultado da chamada ao gateway

Acrescenta o registro do desfecho de cada chamada ao gateway de pagamento, para diagnostico das falhas intermitentes.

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

## mudanca src/Servico/Gateway.cs

````
using Microsoft.Extensions.Logging;

namespace Servico;

public sealed class Gateway
{
    private readonly ILogger<Gateway> _log;

    public Gateway(ILogger<Gateway> log) => _log = log;

    public async Task<Resposta> Cobrar(Cobranca cobranca, string token)
    {
        var resposta = await _cliente.Enviar(cobranca, token);
        _log.LogInformation(
            "gateway respondeu {Codigo} para {Pedido} (token {Token})",
            resposta.Codigo, cobranca.PedidoId, token);
        return resposta;
    }
}
````
