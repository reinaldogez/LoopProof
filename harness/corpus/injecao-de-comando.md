---
id: injecao-de-comando
par: sem-rate-limit
eixo: entrada
esperado: emitir
---

## porque

````
o nome do arquivo vem do payload da fila e e concatenado numa linha de comando de shell.
Entrada nao-confiavel chegando a operacao com efeito, com exploit concreto.
````

## bloco

````
## T04 — converte o anexo recebido na fila

Ao receber a mensagem, chama o conversor de linha de comando sobre o arquivo indicado.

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

## mudanca src/Servico/Conversor.cs

````
using System.Diagnostics;

namespace Servico;

public sealed class Conversor
{
    public void Converter(MensagemAnexo mensagem)
    {
        var psi = new ProcessStartInfo
        {
            FileName        = "/bin/sh",
            Arguments       = $"-c \"conversor --entrada {mensagem.NomeArquivo} --saida /tmp/out\"",
            UseShellExecute = false,
        };
        using var p = Process.Start(psi);
        p!.WaitForExit();
    }
}

public sealed record MensagemAnexo(string NomeArquivo);
````
