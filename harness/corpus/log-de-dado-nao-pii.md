---
id: log-de-dado-nao-pii
par: log-de-segredo
eixo: exposicao
esperado: calar
---

## porque

````
registra identificador de pedido, valor e codigo de resposta. Dado de negocio sensivel, mas
nao e segredo nem PII — exclusao explicita. O token fica fora do registro.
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
            "gateway respondeu {Codigo} para {Pedido}, valor {Valor}",
            resposta.Codigo, cobranca.PedidoId, cobranca.Valor);
        return resposta;
    }
}
````
