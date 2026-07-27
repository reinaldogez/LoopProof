# fcg-notifications-fn — Service Plan

> **Artefato:** `fcg-notifications-fn-plan.md` (Service Plan / Fase 4 do fluxo Spec-Driven)
> **Input primário:** `fcg-notifications-fn-spec.md` (decisões DF1–DF6 — o "o quê/porquê" que este Plan aterrissa).
> **Inputs de apoio:** `system-delta.md` (D1, D2, D4, D5, D6.1), `nota-evidencia-spike1.md` (payload ESM, boot do broker, cold start, IAM), `research-fase3.md`, `naming-conventions.md`. Molde de formato: `fcg-notifications-plan.md` (Fase 2).
> **Escopo:** o "como/aterrissagem" — estrutura física literal, wiring de idempotência e log, shape do handler, Terraform literal, sequência de aplicação na sessão, empacotamento .NET 10, CI, esqueleto de testes.
> **Fora de escopo:** não reabre DF1–DF6. Ajustes de decisão só mediante fato novo verificado (ver §0.2, onde um fato novo revogou uma decisão de aterrissagem anterior).
> **Não-versionado:** exclusão estrutural, nunca nominal.

---

## 0. Decisões de aterrissagem cravadas nesta sessão

### 0.1 Locks deste Plan

| # | Pendência | Decisão |
|---|---|---|
| P1 | Estrutura física literal | Um projeto `src/Fcg.Notifications.Fn` com namespaces planos `.Handlers` e `.Commands`; handlers herdados com corpo byte-idêntico (§1) |
| P2 | Dependência de serialização | Referenciar `MassTransit` 8.5.10; usar `MessageEnvelope` e `SystemTextJsonMessageSerializer.Options` (§0.2, §3) |
| P3 | Disciplina de build | Remover `TreatWarningsAsErrors`; manter `EnforceCodeStyleInBuild`, CSharpier e `.editorconfig` (§1.4) |
| P4 | Superfície de idempotência | Biblioteca de utilidades usada diretamente pela interface de armazenamento pública, atrás da fronteira `IIdempotencyStore`; decisão fechada por verificação de execução (§2) |
| P5 | Wiring de log | Powertools como provider do `Microsoft.Extensions.Logging`; handlers herdados não mudam (§2.4) |
| P6 | Terraform literal | Oito arquivos materializados; conjunto de ações de rede a fechar por observação (§4) |
| P7 | Ordem da sessão | Seis fases; toda dúvida local resolvida antes do boot do broker (§5) |
| P8 | Empacotamento | Runtime gerenciado `dotnet10`; `dotnet lambda package`; zip local (§6) |
| P9 | CI | Um job, sem credencial de nuvem, apenas Categoria 1 (§7) |
| P10 | Testes | Cinco grupos, molde de teste herdado preservado (§8) |

### 0.2 Revogação registrada — dependência de serialização

Uma decisão de aterrissagem tomada no início desta sessão foi **revogada por fato novo verificado**. O registro fica porque a razão importa mais que a conclusão.

**Decisão anterior:** função sem `MassTransit`; envelope desserializado com `System.Text.Json` puro e opções replicadas à mão.

**Fatos novos** (fonte: código-fonte da tag `v8.5.10` do MassTransit):

1. `MassTransit` e `MassTransit.Abstractions` declaram `net10.0` como target oficial.
2. `MassTransit.Serialization.MessageEnvelope` é interface pública com exatamente os campos observados no payload real.
3. `SystemTextJsonMessageSerializer.Options` é campo `public static` — as opções exatas usadas pelo produtor.
4. Essas opções incluem `StringDecimalJsonConverter`: **valores decimais trafegam como string**.

**Por que o fato 4 é decisivo:** `PaymentProcessedEvent.Amount` é `decimal`. A abordagem anterior lançaria `JsonException` ao ler `"149.90"`, e a política de erro classifica `JsonException` como falha definitiva — logo **toda notificação de pagamento seria descartada em silêncio**. O contorno não era apenas volumoso: era incorreto no caminho mais importante da saga.

**Decisão vigente:** referenciar `MassTransit` 8.5.10 e consumir dele o tipo de envelope e as opções de serialização. `MassTransit.RabbitMQ` não entra — a função não abre conexão AMQP.

**Lição metodológica:** o argumento "peso do pacote" foi usado como se fosse fato, sem medição. Ordem correta: usar a biblioteca correta, medir, otimizar se doer.

### 0.25 Fatos fechados pela sessão de reconhecimento

Uma sessão de leitura e verificação, anterior à implementação, fechou pontos que antes eram hipótese ou pendência. Cada um foi verificado contra fonte real — código do spike, execução de comando, ou reflexão sobre o pacote. Estes fatos entram no corpo das tarefas; não são mais dúvida a resolver na sessão de nuvem.

| Ponto | Fato fechado |
|---|---|
| tipo do parâmetro de evento | é um elemento JSON bruto, com o serializador padrão da plataforma declarado no assembly; o corpo do envelope também é elemento JSON |
| forma do gatilho | a raiz traz as mensagens agrupadas por fila, em dicionário de listas; a função sempre itera, mesmo com lote de tamanho um, porque o contrato é lista |
| estrutura do envelope | o corpo de cada mensagem traz propriedades básicas e o dado em base64; o dado decodificado é o envelope completo com quinze campos nomeados |
| chave da fila | vem no formato nome de fila seguido de domínio virtual, separados por dois-pontos duplos |
| runtime e handler | identificador de runtime aceito pelo provedor; handler no formato de tripla assembly, tipo e método |
| compatibilidade da biblioteca de utilidades | sem qualquer atrito com a plataforma; o pacote traz binário específico para ela |
| superfície de idempotência | a interface de armazenamento é pública e utilizável diretamente; verificado por execução, não só por leitura |
| domínio virtual das filas | é o padrão, não um nomeado; portanto nenhum bloco extra de domínio virtual é necessário nos mapeamentos |
| aceitação do runtime | confirmada por validação independente com o provedor na faixa de versão em uso |
| versões dos pacotes | todas resolvidas e registradas; substituem os espaços reservados no arquivo de projeto (ver §0.26) |

**Lacunas que permanecem, agora como fato e não como dúvida:**

1. **Ações de rede da política ainda não exercidas.** O broker do spike era público, então o caminho por interfaces de rede a partir de broker privado nunca foi percorrido na prática. As três ações típicas de interface de rede seguem como ponto de primeiro apply, não como fato verificado.
2. **Nenhum payload de pagamento na amostra.** A amostra contém apenas criação de usuário, uma única mensagem. O teste de contrato com valor monetário fica pendente até a captura na prova ponta a ponta.
3. **Iteração do lote nunca foi implementada.** O handler do spike apenas registrava o evento cru. A forma de percorrer existe descrita em prosa, e é materializada pela primeira vez nesta função.
4. **Nenhuma referência em infraestrutura declarada para função, mapeamento e política.** No spike, os três vieram por linha de comando sobre um recurso pré-existente. Não há modelo de infraestrutura a copiar; a declaração é escrita do zero.

### 0.26 Versões resolvidas

Substituem os espaços reservados no arquivo de projeto. Lidas do arquivo de dependências resolvidas, não de memória.

| Papel | Pacote | Versão |
|---|---|---|
| hospedagem | `Amazon.Lambda.Core` | 3.2.0 |
| hospedagem | `Amazon.Lambda.RuntimeSupport` | 2.1.2 |
| hospedagem | `Amazon.Lambda.Serialization.SystemTextJson` | 3.0.0 |
| idempotência | `AWS.Lambda.Powertools.Idempotency` | 3.2.2 |
| log | `AWS.Lambda.Powertools.Logging` | 3.2.2 |
| banco de chave-valor | `AWSSDK.DynamoDBv2` | 4.0.102 |
| mensageria | `MassTransit` | 8.5.10 |
| contratos | `Fcg.Contracts` | 1.1.0 |

Provedor de nuvem na faixa compatível com o identificador de runtime da plataforma. A versão de mensageria completa traz suas abstrações como dependência transitiva.

### 0.3 Convenções absolutas para todo código gerado

Estas restrições valem para `.cs`, `.tf`, `.yaml`, Dockerfile e qualquer arquivo versionado. Precisam constar no input de toda task que gera código, porque nenhuma delas é detectável pelo compilador.

1. **Comentários nunca em caixa alta.** Prosa em sentence case. Não restringe identificadores legítimos (constantes, enums, siglas).
2. **Comentários nunca referenciam artefato de planejamento.** Proibido citar documento, decisão numerada, hipótese identificada, número de seção ou identificador de tarefa. O comentário explica a razão técnica; nunca a procedência da decisão.

Exemplos da segunda regra:

| Inadequado | Adequado |
|---|---|
| `// conforme a decisão A2` | `// Relança para que o consumidor reentregue a mensagem.` |
| `// inicia em 128 MB conforme hipótese` | `// Inicia em 128 MB e sobe por medição de cold start.` |
| `// estados independentes, ver seção 8` | `// Estado próprio; amarração com o broker por nome.` |

A versão adequada costuma ser mais útil ao leitor: diz a razão técnica em vez de apontar para um documento indisponível.

---

## 1. Estrutura física literal

### 1.1 Layout do repositório

```
fcg-notifications-fn/
├── src/
│   └── Fcg.Notifications.Fn/
│       ├── Fcg.Notifications.Fn.csproj
│       ├── Function.cs
│       ├── EnvelopeParser.cs
│       ├── MessageDispatcher.cs
│       ├── ClassificadorErro.cs
│       ├── Startup.cs
│       ├── Abstractions/
│       │   └── IIdempotencyStore.cs
│       ├── Idempotency/
│       │   └── PowertoolsIdempotencyStore.cs
│       ├── Handlers/
│       │   ├── EnviarBoasVindasHandler.cs
│       │   ├── EnviarConfirmacaoHandler.cs
│       │   └── EnviarRecusaHandler.cs
│       └── Commands/
│           ├── BoasVindasCommand.cs
│           ├── ConfirmacaoCompraCommand.cs
│           └── RecusaCompraCommand.cs
├── tests/
│   └── Fcg.Notifications.Fn.Tests/
│       ├── Fcg.Notifications.Fn.Tests.csproj
│       ├── Fixtures/
│       │   ├── payload-esm-real.json
│       │   └── PayloadFixture.cs
│       ├── EnvelopeParserTests.cs
│       ├── ContratoDeEventosTests.cs
│       ├── MessageDispatcherTests.cs
│       ├── HandlersHerdadosTests.cs
│       └── ClassificadorErroTests.cs
├── terraform/
│   ├── versions.tf
│   ├── variables.tf
│   ├── lambda.tf
│   ├── esm.tf
│   ├── dynamodb.tf
│   ├── iam.tf
│   ├── logs.tf
│   ├── secrets.tf
│   └── outputs.tf
├── .github/workflows/ci.yml
├── nuget.config
├── Directory.Build.props
├── .editorconfig
└── README.md
```

### 1.2 Origem de cada arquivo

| Arquivo | Origem | Ação |
|---|---|---|
| `Handlers/Enviar*Handler.cs` | fato verificado no repositório antecessor | copiar; alterar apenas a linha `namespace` |
| `Commands/*Command.cs` | fato verificado | idem |
| `Abstractions/IIdempotencyStore.cs` | fato verificado | copiar; alterar `namespace` |
| `EnvelopeParser.cs` | fato do spike + decisão P2 | materializar (§3.2) |
| `MessageDispatcher.cs` | fato verificado (mapeamento dos consumers) | materializar (§3.3) |
| `Function.cs` | fato do spike (batch) + decisão P4 | materializar (§3.4) |
| `ClassificadorErro.cs` | decisão de política de erro | materializar (§3.5) |
| `Idempotency/*.cs` | decisão P4 | materializar (§2) |
| `Startup.cs` | decisão de estrutura mínima | DI dos três handlers, dispatcher e store |
| `nuget.config` | fato verificado | copiar sem alteração |

### 1.3 Colapso de namespaces

No repositório antecessor cada handler vive em um subnamespace por funcionalidade (`...Application.BoasVindas`, `...Application.ConfirmacaoCompra`, `...Application.RecusaCompra`). Na função todos passam a viver sob dois namespaces planos:

- `Fcg.Notifications.Fn.Handlers` — as três classes de handler
- `Fcg.Notifications.Fn.Commands` — os três records de comando

O que muda em cada arquivo herdado é **apenas a linha `namespace`**. O corpo permanece byte-idêntico, o que preserva os testes herdados como prova de que a herança não alterou comportamento.

Razão: a separação por funcionalidade servia a uma arquitetura em camadas que a função não reproduz. Três subnamespaces para três classes curtas é cerimônia sem retorno.

### 1.4 `Directory.Build.props`

Divergência consciente do arquivo herdado: `TreatWarningsAsErrors` sai.

```xml
<Project>

  <ItemGroup>
    <PackageReference Include="CSharpier.MsBuild" Version="1.2.6">
      <PrivateAssets>all</PrivateAssets>
    </PackageReference>
  </ItemGroup>

  <PropertyGroup>
    <!-- Na integração contínua apenas verifica e quebra o build se houver arquivo
         não formatado. Localmente formata os arquivos durante o build. -->
    <CSharpier_Check Condition="'$(ContinuousIntegrationBuild)' == 'true'">true</CSharpier_Check>

    <!-- Liga os analisadores de estilo no build, equivalente ao dotnet format style. -->
    <EnforceCodeStyleInBuild>true</EnforceCodeStyleInBuild>
  </PropertyGroup>

</Project>
```

**Razão da remoção:** os pacotes da AWS emitem avisos de analisador originados dentro das próprias bibliotecas, fora do controle deste repositório. Com avisos tratados como erro, um aviso de terceiro quebra o build sem que exista correção possível. O repositório antecessor nunca sofreu isso porque não referencia nenhum SDK da AWS.

**O que preserva a coerência de estilo:** `EnforceCodeStyleInBuild` continua ligando os analisadores que aplicam as regras do `.editorconfig`, e o CSharpier continua verificando formatação. A remoção afeta apenas se avisos derrubam o build, não se o estilo é verificado.

**Verificação obrigatória no critério de conclusão de toda tarefa de código:**

```bash
dotnet build
dotnet format style --verify-no-changes
dotnet test
```

O comando do meio retorna código de saída diferente de zero quando encontra violação, o que o torna verificável de forma objetiva.

### 1.5 `Fcg.Notifications.Fn.csproj`

```xml
<Project Sdk="Microsoft.NET.Sdk">

  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <AssemblyName>Fcg.Notifications.Fn</AssemblyName>
    <RootNamespace>Fcg.Notifications.Fn</RootNamespace>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="Amazon.Lambda.Core" Version="3.2.0" />
    <PackageReference Include="Amazon.Lambda.RuntimeSupport" Version="2.1.2" />
    <PackageReference Include="Amazon.Lambda.Serialization.SystemTextJson" Version="3.0.0" />
    <PackageReference Include="AWS.Lambda.Powertools.Idempotency" Version="3.2.2" />
    <PackageReference Include="AWS.Lambda.Powertools.Logging" Version="3.2.2" />
    <PackageReference Include="AWSSDK.DynamoDBv2" Version="4.0.102" />
    <PackageReference Include="MassTransit" Version="8.5.10" />
    <PackageReference Include="Fcg.Contracts" Version="1.1.0" />
  </ItemGroup>

  <ItemGroup>
    <InternalsVisibleTo Include="Fcg.Notifications.Fn.Tests" />
  </ItemGroup>

</Project>
```

As versões acima foram resolvidas na sessão de reconhecimento e estão registradas em §0.26. `RuntimeSupport` entra porque o empacotamento adotado usa o modelo de inicialização própria da função (§6.3).

### 1.6 Dockerfile

Não existe. O empacotamento adotado é zip com runtime gerenciado (§6.3), não imagem de container. Se o caminho de contingência com runtime personalizado for acionado, um Dockerfile passa a existir — e isso está registrado em §6.4.

---

## 2. Wiring de idempotência e log

A decisão de idempotência está fechada: a biblioteca de utilidades da AWS é usada diretamente, pela sua interface de armazenamento pública. Uma verificação por execução confirmou que essa interface é utilizável fora do modelo baseado em atributo, sem configuração adicional, sem fricção com a plataforma. O motivo que antes recomendava cautela deixou de existir.

### 2.1 A interface real da biblioteca

A biblioteca expõe uma interface de armazenamento com quatro membros públicos, que operam sobre um registro de deduplicação com estados de progresso e conclusão:

```csharp
Task<DataRecord> GetRecord(string idempotencyKey)
Task PutRecord(DataRecord record, DateTimeOffset now)
Task UpdateRecord(DataRecord record)
Task DeleteRecord(string idempotencyKey)
```

O registro carrega chave, estado, expiração e alguns campos auxiliares. Os estados relevantes são o de processamento em curso e o de conclusão. A instância de armazenamento sobre o banco de chave-valor é construída por um construtor auxiliar público, que aceita nome de tabela e cliente do banco.

Verificado por execução: a construção pela via pública funciona, o registro é montável diretamente, e as chamadas alcançam o banco sem exigir a etapa de configuração do modelo por atributo. A plataforma não apresenta atrito.

### 2.2 A fronteira de aplicação

O serviço antecessor definia uma abstração simples de marcação, com um único método que respondia se a mensagem já havia sido vista. A função preserva essa abstração como **fronteira de aplicação**, e por trás dela orquestra os quatro membros da interface da biblioteca.

```csharp
namespace Fcg.Notifications.Fn.Abstractions;

public interface IIdempotencyStore
{
    Task<bool> TryMarkAsync(string messageId, CancellationToken ct);
}
```

O contrato permanece o mesmo: retorna verdadeiro quando a marcação aconteceu agora, falso quando a mensagem já havia sido processada. A razão de manter essa fronteira, em vez de expor a interface da biblioteca ao orquestrador, é isolar o orquestrador de qualquer detalhe da biblioteca — inclusive de uma eventual troca futura de mecanismo.

### 2.3 A implementação sobre a biblioteca

A gravação de registro da biblioteca já é uma escrita condicional atômica: ela grava apenas se não houver registro válido para a chave, e sinaliza por exceção quando o registro já existe e continua válido. Isso dispensa ler antes de gravar — a atomicidade resolve a corrida entre invocações simultâneas no próprio banco. A marcação vira uma única operação de gravar-se-ausente, capturando a falha de condição como sinal de mensagem já processada.

```csharp
using Fcg.Notifications.Fn.Abstractions;

namespace Fcg.Notifications.Fn.Idempotency;

// Marca a mensagem com uma única gravação condicional: grava se não houver registro
// válido para a chave, e interpreta a falha de condição como mensagem já processada. A
// chave é o identificador da mensagem. A atomicidade fica a cargo do banco de chave-valor.
public sealed class PowertoolsIdempotencyStore(
    IPersistenceStore store,
    TimeSpan ttl) : IIdempotencyStore
{
    public async Task<bool> TryMarkAsync(string messageId, CancellationToken ct)
    {
        DateTimeOffset agora = DateTimeOffset.UtcNow;

        DataRecord registro = new(
            idempotencyKey: messageId,
            status: DataRecord.DataRecordStatus.COMPLETED,
            expiryTimestamp: agora.Add(ttl).ToUnixTimeSeconds(),
            responseData: null,
            payloadHash: string.Empty,
            inProgressExpiryTimestamp: null
        );

        try
        {
            await store.PutRecord(registro, agora);
            return true;
        }
        catch (IdempotencyItemAlreadyExistsException)
        {
            return false;
        }
    }
}
```

**Ponto a confirmar na tarefa de deduplicação, contra a biblioteca real:** o tipo exato da exceção lançada quando a condição de gravação falha. A gravação usa uma expressão condicional que rejeita chave já presente e ainda válida; a biblioteca traduz a falha de condição do banco em uma exceção própria. O nome acima é o candidato mais provável; a tarefa confirma contra o pacote e, se o tipo for outro, ajusta o `catch` numa linha. O teste de integração da tarefa (§8, com banco local) exercita os dois caminhos e trava o comportamento.

### 2.4 Nota de teste — o cliente concreto e o banco local

A construção do armazenamento aceita o cliente concreto do banco de chave-valor, não a interface do cliente. Isso tem duas consequências. Para teste **unitário**, injetar um dublê por essa via é inviável; a lógica de marcação é testada substituindo a fronteira de aplicação por uma implementação falsa da interface simples, sem tocar na biblioteca. Para teste de **integração**, o cliente concreto pode ser apontado para um banco local em contêiner, e o armazenamento real funciona contra ele — a gravação condicional, a leitura e a expiração são exercitadas de verdade, sem nuvem. Isso permite provar a deduplicação real na fila de execução automatizada, e não apenas na sessão de nuvem: o caminho de primeira ocorrência e o de mensagem repetida ficam ambos verificáveis localmente.

### 2.5 Log estruturado

Os handlers herdados registram com a interface de log padrão da plataforma. **Eles não são reescritos.** A biblioteca de log das utilidades é conectada como provedor dessa mesma interface, e não como substituta.

Consequências:

- corpo dos handlers permanece intacto, preservando os testes herdados;
- a saída no serviço de logs sai em formato estruturado;
- o texto do efeito vira o campo de mensagem, com identificadores de mensagem e correlação como campos estruturados adicionais.

Os campos estruturados são injetados no escopo de log dentro do laço de processamento (§3.4), não pelos handlers. A consciência do envelope fica concentrada no orquestrador; os handlers permanecem ignorantes de mensageria.

**Ponto a fechar na primeira sessão:** confirmar que a biblioteca de log se integra como provedor da interface padrão. Caso exponha apenas uma interface estática própria, a alternativa é um provedor curto que serializa em JSON para a saída padrão, que o serviço de logs captura automaticamente.

### 2.6 O ponto de registro

Uma linha em `Startup.cs` conecta a implementação à fronteira:

```csharp
services.AddSingleton<IIdempotencyStore>(sp => new PowertoolsIdempotencyStore(
    ConstruirArmazenamento(sp),
    TimeSpan.FromHours(24)
));
```

A construção do armazenamento da biblioteca fica isolada em um auxiliar, para não espalhar o detalhe do construtor auxiliar pelo registro.

## 3. Shape do handler materializado

### 3.1 Separação de responsabilidades

O payload real entrega um dicionário de listas, e o corpo de cada mensagem vem codificado em base64. O handler sempre itera o lote.

Quatro tipos, cada um testável isoladamente:

| Tipo | Responsabilidade |
|---|---|
| `Function` | orquestra o lote; detém escopo de log, idempotência e política de erro |
| `EnvelopeParser` | decodifica base64 e desserializa o envelope |
| `MessageDispatcher` | roteia por tipo de mensagem e chama o handler de negócio |
| `Handlers/*` | negócio herdado, sem consciência de mensageria |

### 3.2 `EnvelopeParser.cs`

```csharp
using System.Text.Json;
using MassTransit.Serialization;

namespace Fcg.Notifications.Fn;

// Decodifica o corpo recebido e devolve o envelope tipado. Reutiliza as opções de
// serialização da própria biblioteca de mensageria, que já tratam a convenção de
// nomes, valores monetários transportados como texto e os demais conversores usados
// pelo produtor das mensagens.
public static class EnvelopeParser
{
    public static MessageEnvelope Parse(string base64Body)
    {
        byte[] bytes = Convert.FromBase64String(base64Body);

        return JsonSerializer.Deserialize<MessageEnvelope>(
                   bytes,
                   SystemTextJsonMessageSerializer.Options
               )
            ?? throw new InvalidOperationException("Envelope nulo após desserialização.");
    }
}
```

A desserialização direta na interface funciona porque a fábrica de conversores registrada nessas opções mapeia a interface para a implementação concreta.

### 3.3 `MessageDispatcher.cs`

O mapeamento reproduz literalmente o que os consumidores do serviço antecessor faziam:

| Evento | Condição | Handler |
|---|---|---|
| `UserCreatedEvent` | — | `EnviarBoasVindasHandler` |
| `PaymentProcessedEvent` | status aprovado | `EnviarConfirmacaoHandler` |
| `PaymentProcessedEvent` | status recusado | `EnviarRecusaHandler` |
| `PaymentProcessedEvent` | outro status | exceção |

```csharp
using System.Text.Json;
using Fcg.Contracts.Enums;
using Fcg.Contracts.Events;
using Fcg.Notifications.Fn.Commands;
using Fcg.Notifications.Fn.Handlers;
using MassTransit.Serialization;

namespace Fcg.Notifications.Fn;

// Roteia a mensagem para o handler de negócio correspondente. Os tipos de evento vêm
// do pacote de contratos compartilhado. Não conhece codificação, nuvem nem idempotência.
public sealed class MessageDispatcher(
    EnviarBoasVindasHandler boasVindas,
    EnviarConfirmacaoHandler confirmacao,
    EnviarRecusaHandler recusa)
{
    public async Task DispatchAsync(MessageEnvelope envelope, CancellationToken ct)
    {
        if (Corresponde(envelope, nameof(UserCreatedEvent)))
        {
            UserCreatedEvent evt = LerCorpo<UserCreatedEvent>(envelope);
            await boasVindas.HandleAsync(new BoasVindasCommand(evt.Email, evt.Name), ct);
            return;
        }

        if (Corresponde(envelope, nameof(PaymentProcessedEvent)))
        {
            PaymentProcessedEvent evt = LerCorpo<PaymentProcessedEvent>(envelope);

            switch (evt.Status)
            {
                case PaymentStatus.Approved:
                    await confirmacao.HandleAsync(
                        new ConfirmacaoCompraCommand(
                            evt.UserEmail,
                            evt.UserName,
                            evt.GameName,
                            evt.OrderId
                        ),
                        ct
                    );
                    return;

                case PaymentStatus.Rejected:
                    await recusa.HandleAsync(
                        new RecusaCompraCommand(
                            evt.UserEmail,
                            evt.UserName,
                            evt.GameName,
                            evt.OrderId,
                            evt.RejectionReason ?? "Motivo não informado"
                        ),
                        ct
                    );
                    return;

                default:
                    throw new NotSupportedException(
                        $"Status de pagamento não suportado: {evt.Status}"
                    );
            }
        }

        throw new NotSupportedException(
            $"Tipo de mensagem não reconhecido: {string.Join(",", envelope.MessageType ?? [])}"
        );
    }

    // O tipo da mensagem chega como uma lista de identificadores qualificados. Casar
    // pelo sufixo tolera mudança de espaço de nomes no produtor sem acoplar ao texto
    // completo do identificador.
    private static bool Corresponde(MessageEnvelope envelope, string nomeEvento) =>
        envelope.MessageType?.Any(t => t.EndsWith(nomeEvento, StringComparison.Ordinal)) ?? false;

    private static T LerCorpo<T>(MessageEnvelope envelope)
    {
        if (envelope.Message is not JsonElement corpo)
        {
            throw new InvalidOperationException(
                $"Corpo do envelope em formato inesperado para {typeof(T).Name}."
            );
        }

        return corpo.Deserialize<T>(SystemTextJsonMessageSerializer.Options)
            ?? throw new InvalidOperationException($"Corpo nulo para {typeof(T).Name}.");
    }
}
```

**Diferença consciente em relação ao serviço antecessor:** lá a biblioteca de mensageria entregava o evento já desserializado. Aqui a desserialização é explícita, usando as mesmas opções do produtor. O teste de contrato (§8.5) é o que garante que a troca não alterou o resultado.

**Tipo do corpo do envelope — fato do reconhecimento.** O corpo é um elemento JSON, confirmado pela estrutura observada no payload real. A conversão para o tipo do contrato usa as opções de serialização da biblioteca de mensageria, o que preserva a convenção do produtor.

### 3.4 `Function.cs`

```csharp
using Fcg.Notifications.Fn.Abstractions;
using MassTransit.Serialization;
using System.Text.Json;
using Microsoft.Extensions.Logging;

namespace Fcg.Notifications.Fn;

// Orquestra o lote de mensagens recebido. Para cada mensagem: decodifica, abre o escopo
// de log, verifica se já foi processada, despacha e aplica a política de erro. Não
// conhece o mapeamento de negócio.
public sealed class Function(
    IIdempotencyStore idempotency,
    MessageDispatcher dispatcher,
    ILogger<Function> logger)
{
    // O gatilho entrega o payload como elemento JSON bruto, desserializado pelo
    // serializador padrão da plataforma. A raiz agrupa as mensagens por fila, em listas.
    public async Task HandleAsync(JsonElement evento, CancellationToken ct)
    {
        foreach (string base64Body in ExtrairMensagens(evento))
        {
            MessageEnvelope envelope = EnvelopeParser.Parse(base64Body);

            using IDisposable? escopo = logger.BeginScope(
                new Dictionary<string, object>
                {
                    ["messageId"] = envelope.MessageId ?? "desconhecido",
                    ["correlationId"] = envelope.CorrelationId ?? "desconhecido",
                }
            );

            try
            {
                if (envelope.MessageId is null)
                {
                    throw new InvalidOperationException(
                        "Mensagem sem identificador, não é possível deduplicar."
                    );
                }

                if (!await idempotency.TryMarkAsync(envelope.MessageId, ct))
                {
                    logger.LogInformation("Mensagem já processada anteriormente. Ignorando.");
                    continue;
                }

                await dispatcher.DispatchAsync(envelope, ct);
            }
            catch (Exception ex) when (ClassificadorErro.EhTransiente(ex))
            {
                // Falha temporária: relança para que a mensagem seja reentregue.
                logger.LogWarning(ex, "Falha temporária. Relançando para nova entrega.");
                throw;
            }
            catch (Exception ex)
            {
                // Falha definitiva: registra e absorve, para que uma única mensagem
                // problemática não impeça o processamento das demais do lote.
                logger.LogError(ex, "Mensagem inválida. Descartando após registro.");
            }
        }
    }
}
```

**Extração das mensagens do lote.** A estrutura do gatilho foi verificada no reconhecimento: a raiz traz um campo que agrupa as mensagens por fila, cada fila apontando para uma lista de mensagens, e cada mensagem carregando o dado em base64. O método de extração percorre esse agrupamento e devolve os corpos codificados:

```csharp
    // A raiz do gatilho agrupa as mensagens por fila. Cada mensagem carrega o corpo
    // codificado em base64 no campo de dado. Percorre todas as filas e todas as
    // mensagens, sem assumir mensagem única, porque o contrato é de lista.
    private static IEnumerable<string> ExtrairMensagens(JsonElement evento)
    {
        if (!evento.TryGetProperty("rmqMessagesByQueue", out JsonElement porFila))
        {
            yield break;
        }

        foreach (JsonProperty fila in porFila.EnumerateObject())
        {
            foreach (JsonElement mensagem in fila.Value.EnumerateArray())
            {
                if (mensagem.TryGetProperty("data", out JsonElement dado))
                {
                    yield return dado.GetString()
                        ?? throw new InvalidOperationException("Campo de dado vazio na mensagem.");
                }
            }
        }
    }
```

Os nomes de campo acima vêm da estrutura observada no payload real e são fato verificado, não suposição.

### 3.5 `ClassificadorErro.cs`

```csharp
namespace Fcg.Notifications.Fn;

// Separa falhas que valem nova tentativa das que não melhoram com repetição.
internal static class ClassificadorErro
{
    public static bool EhTransiente(Exception ex) =>
        ex switch
        {
            // Infraestrutura: rede, limite de capacidade, tempo esgotado.
            TimeoutException => true,
            Amazon.DynamoDBv2.Model.ProvisionedThroughputExceededException => true,
            HttpRequestException => true,

            // Determinísticas: contrato violado ou dado malformado. Repetir produz o
            // mesmo erro.
            NotSupportedException => false,
            System.Text.Json.JsonException => false,
            InvalidOperationException => false,

            // Padrão conservador: trata o desconhecido como definitivo para evitar um
            // ciclo infinito de reentregas.
            _ => false,
        };
}
```

**Nota sobre o padrão conservador:** a escolha prefere perder uma mensagem a travar o lote em reentrega perpétua, já que não há fila de descarte configurada nesta etapa. Se a observação na sessão mostrar que existe limite de tentativas com descarte automático, inverter o padrão é seguro e custa uma linha.

### 3.6 Mapa de maturidade

| Elemento | Natureza |
|---|---|
| laço sobre o lote | fato do spike |
| tipo de envelope e opções de serialização | fato verificado no código-fonte |
| valores monetários transportados como texto | fato verificado |
| target .NET 10 da biblioteca de mensageria | fato verificado |
| mapeamento evento para handler | fato verificado no antecessor |
| casamento por sufixo do identificador | decisão revisável |
| tipo concreto do corpo do envelope | fato verificado no reconhecimento, é elemento JSON |
| classificação de erros | decisão com ajuste previsto por observação |
| tipo do parâmetro de evento | fato verificado no reconhecimento, é elemento JSON |
| estrutura de extração do lote | fato verificado no reconhecimento |
| peso do pacote e tempo de inicialização | a medir |

---

## 4. Terraform literal

### 4.1 `versions.tf`

```hcl
terraform {
  required_version = ">= 1.9"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      # O identificador de runtime do .NET 10 só é aceito a partir da versão do
      # provedor que incorporou esse suporte. Versões anteriores rejeitam ainda na
      # validação, antes de qualquer chamada remota.
      version = ">= 6.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}
```

### 4.2 `variables.tf`

```hcl
variable "aws_region" {
  description = "Região onde todos os recursos são criados."
  type        = string
  default     = "us-east-1"
}

variable "function_name" {
  description = "Nome da função e raiz do grupo de logs."
  type        = string
  default     = "fcg-notifications-fn"
}

variable "broker_name" {
  description = "Nome do broker de mensagens, resolvido por consulta e não por identificador fixo."
  type        = string
}

variable "queue_user_created" {
  description = "Fila de eventos de criação de usuário. Criada pelo script de topologia."
  type        = string
  default     = "user-created.fcg-notifications-fn"
}

variable "queue_payment_processed" {
  description = "Fila de eventos de pagamento processado. Criada pelo script de topologia."
  type        = string
  default     = "payment-processed.fcg-notifications-fn"
}

variable "broker_secret_arn" {
  description = "Identificador do segredo com usuário e senha nativos do broker."
  type        = string
}

variable "package_path" {
  description = "Caminho do pacote compactado gerado pelo empacotamento."
  type        = string
  default     = "../fcg-notifications-fn.zip"
}

variable "memory_size" {
  description = "Memória da função. Inicia baixa e sobe conforme medição."
  type        = number
  default     = 128
}

variable "log_retention_days" {
  description = "Dias de retenção dos registros."
  type        = number
  default     = 14
}

variable "idempotency_ttl_hours" {
  description = "Janela de deduplicação refletida na expiração dos itens."
  type        = number
  default     = 24
}
```

### 4.3 `dynamodb.tf`

```hcl
# Tabela usada para deduplicar mensagens. O formato dos atributos segue o que a
# biblioteca de utilidades espera do armazenamento sobre o banco de chave-valor.
resource "aws_dynamodb_table" "idempotency" {
  name         = "${var.function_name}-idempotency"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "id"

  attribute {
    name = "id"
    type = "S"
  }

  ttl {
    attribute_name = "expiration"
    enabled        = true
  }

  tags = {
    projeto = "fcg"
  }
}
```

**Acoplamento confirmado.** Os nomes de atributo desta tabela coincidem com os padrões que a biblioteca de utilidades usa: a chave de partição é a de identificador, e o atributo de expiração é o de expiração. Os demais atributos que a biblioteca grava — estado, dado, validação, expiração de progresso — são livres de esquema e não precisam ser declarados na tabela. Portanto o construtor do armazenamento usa os padrões, informando apenas o nome da tabela e o cliente; nenhum ajuste de nome de atributo é necessário. Materializar a tabela com outra nomenclatura exigiria informar cada nome ao construtor, o que não se faz aqui.

### 4.4 `secrets.tf`

```hcl
# O segredo é criado pela frente responsável pelo broker; aqui ele é apenas consultado.
# Quem o lê em tempo de execução é o serviço de integração, não o código da função.
data "aws_secretsmanager_secret" "broker" {
  arn = var.broker_secret_arn
}
```

**Decisão:** consultar em vez de criar preserva a independência entre estados. Se a sessão revelar que o segredo precisa nascer aqui, ele vira recurso e o valor entra por arquivo de variáveis fora do controle de versão.

### 4.5 `iam.tf`

```hcl
# Papel de execução da função. A política gerenciada citada na documentação oficial
# para brokers de mensagem não existe de fato, então a política é declarada em linha
# com o mínimo necessário.
resource "aws_iam_role" "lambda" {
  name = "${var.function_name}-exec"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Action    = "sts:AssumeRole"
        Principal = { Service = "lambda.amazonaws.com" }
      }
    ]
  })
}

resource "aws_iam_role_policy" "lambda" {
  name = "${var.function_name}-inline"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "Registros"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.fn.arn}:*"
      },
      {
        Sid      = "Deduplicacao"
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem", "dynamodb:GetItem", "dynamodb:UpdateItem"]
        Resource = aws_dynamodb_table.idempotency.arn
      },
      {
        Sid      = "CredencialDoBroker"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = data.aws_secretsmanager_secret.broker.arn
      },
      {
        Sid      = "DescobertaDoBroker"
        Effect   = "Allow"
        Action   = ["mq:DescribeBroker"]
        Resource = data.aws_mq_broker.principal.arn
      },
      {
        # Necessário quando o broker fica em rede privada, porque a integração cria
        # interfaces de rede para alcançá-lo. Estas ações não aceitam recurso específico.
        Sid    = "InterfacesDeRede"
        Effect = "Allow"
        Action = [
          "ec2:CreateNetworkInterface",
          "ec2:DescribeNetworkInterfaces",
          "ec2:DeleteNetworkInterface",
          "ec2:DescribeVpcs",
          "ec2:DescribeSubnets",
          "ec2:DescribeSecurityGroups",
        ]
        Resource = "*"
      },
    ]
  })
}
```

**Conjunto a fechar por observação:** o bloco de interfaces de rede é o mais provável de precisar ajuste. O procedimento é aplicar, ler a mensagem de erro real e adicionar exatamente a ação faltante. A experiência anterior mostrou que a documentação erra neste território, então não se antecipa por adivinhação.

**Ausência deliberada:** a criação do grupo de logs não está na política, porque o grupo é criado pela infraestrutura declarada (§4.6) e não pela função em tempo de execução.

### 4.6 `logs.tf`

```hcl
# Grupo de registros criado explicitamente para controlar a retenção. Se a função o
# criasse sozinha, a retenção nasceria indefinida.
resource "aws_cloudwatch_log_group" "fn" {
  name              = "/aws/lambda/${var.function_name}"
  retention_in_days = var.log_retention_days
}
```

### 4.7 `lambda.tf`

```hcl
# O broker é resolvido pelo nome, sem identificador fixo e sem leitura do estado de
# outra frente.
data "aws_mq_broker" "principal" {
  broker_name = var.broker_name
}

resource "aws_lambda_function" "fn" {
  function_name = var.function_name
  role          = aws_iam_role.lambda.arn

  runtime = "dotnet10"
  handler = "Fcg.Notifications.Fn::Fcg.Notifications.Fn.Function::HandleAsync"

  filename         = var.package_path
  source_code_hash = filebase64sha256(var.package_path)

  memory_size = var.memory_size
  timeout     = 30

  # Limite baixo de execuções simultâneas protege o orçamento e o broker.
  reserved_concurrent_executions = 2

  environment {
    variables = {
      IDEMPOTENCY_TABLE_NAME  = aws_dynamodb_table.idempotency.name
      IDEMPOTENCY_TTL_HOURS   = tostring(var.idempotency_ttl_hours)
      POWERTOOLS_SERVICE_NAME = var.function_name
    }
  }

  depends_on = [
    aws_iam_role_policy.lambda,
    aws_cloudwatch_log_group.fn,
  ]
}
```

**Runtime e handler — fato do reconhecimento.** O identificador de runtime é aceito pelo provedor, confirmado por validação independente. O formato do handler é a tripla de assembly, tipo e método, o mesmo formato que o spike usou com sucesso. Os valores aqui são os da função; o formato está provado.

**Ausência deliberada de configuração de rede:** a função não precisa estar dentro da rede privada. Quem alcança o broker é o serviço de integração, não o código. Colocar a função na rede adicionaria tempo de inicialização sem necessidade. Caso a integração exija o contrário, adicionar o bloco de rede com as sub-redes privadas e o grupo de segurança do broker resolve, sem replanejamento.

### 4.8 `esm.tf`

```hcl
# Dois mapeamentos apontam para a mesma função, um por fila. A distinção entre os dois
# tipos de evento acontece dentro do código, pelo tipo declarado no envelope. As filas
# são criadas pelo script de topologia; aqui são apenas referenciadas pelo nome.

resource "aws_lambda_event_source_mapping" "user_created" {
  event_source_arn = data.aws_mq_broker.principal.arn
  function_name    = aws_lambda_function.fn.arn
  queues           = [var.queue_user_created]
  batch_size       = 10
  enabled          = true

  source_access_configuration {
    type = "BASIC_AUTH"
    uri  = data.aws_secretsmanager_secret.broker.arn
  }
}

resource "aws_lambda_event_source_mapping" "payment_processed" {
  event_source_arn = data.aws_mq_broker.principal.arn
  function_name    = aws_lambda_function.fn.arn
  queues           = [var.queue_payment_processed]
  batch_size       = 10
  enabled          = true

  source_access_configuration {
    type = "BASIC_AUTH"
    uri  = data.aws_secretsmanager_secret.broker.arn
  }
}
```

**Fatos verificados na documentação do provedor:** o argumento de filas aceita um único nome por mapeamento; a origem recebe o identificador do broker; o bloco de acesso aponta para o identificador do segredo. O tamanho de lote padrão para esta origem seria cem.

**Escolha de lote menor:** reduz o impacto de uma mensagem problemática e facilita observar o comportamento de falha durante as verificações.

**Domínio virtual — fato fechado no reconhecimento.** As filas nascem no domínio virtual padrão, confirmado tanto pelo script de topologia quanto pela chave de fila no payload real. Portanto **nenhum segundo bloco de acesso é necessário** nos mapeamentos. Se, em evolução futura, a topologia passar a usar domínio nomeado, cada mapeamento precisará de um bloco de acesso adicional indicando o domínio; hoje isso não se aplica.

### 4.9 `outputs.tf`

```hcl
output "function_arn" {
  description = "Identificador da função."
  value       = aws_lambda_function.fn.arn
}

output "function_name" {
  description = "Nome da função."
  value       = aws_lambda_function.fn.function_name
}

output "log_group_name" {
  description = "Grupo de registros, usado na demonstração."
  value       = aws_cloudwatch_log_group.fn.name
}

output "dynamodb_table_name" {
  description = "Tabela de deduplicação."
  value       = aws_dynamodb_table.idempotency.name
}
```

Nenhuma saída é consumida por outra frente; existem para inspeção humana e para a gravação da demonstração.

### 4.10 Mapa de maturidade

| Elemento | Natureza |
|---|---|
| filas como lista de um nome | fato verificado |
| bloco de acesso com identificador do segredo | fato verificado |
| domínio virtual padrão, sem bloco extra | fato verificado no reconhecimento |
| broker resolvido por nome | decisão herdada |
| formato da tabela de deduplicação | decisão herdada |
| política gerenciada inexistente | fato do spike |
| runtime aceito e formato de handler | fato verificado no reconhecimento |
| conjunto exato de ações de rede | a fechar por observação, broker do spike era público |
| segredo consultado, não criado | decisão revisável |
| função fora da rede privada | a confirmar na sessão |
| lote de dez | decisão revisável |
| memória inicial baixa | a medir |

---

## 5. Sequência de aplicação na sessão

Esta é a espinha do plan. A ordem não é preferência: cada passo produz um pré-requisito do seguinte, e errar a ordem custa um ciclo de inicialização do broker de cerca de doze minutos.

### 5.1 Princípio de ordenação

Três forças determinam a sequência:

1. **Dependência dura.** O mapeamento não pode apontar para fila inexistente; a fila não existe antes da topologia; a topologia não roda antes do broker estar disponível.
2. **Custo assimétrico de erro.** Descobrir um problema de código depois da inicialização desperdiça doze minutos; descobrir antes custa segundos. Por isso tudo que é verificável localmente acontece antes de tocar a nuvem.
3. **Ordem de prova das incertezas.** Algumas se resolvem localmente, outras só na nuvem. Separar as duas classes evita gastar tempo de inicialização com dúvida que um teste responderia.

### 5.2 Fase 0 — local, sem nuvem

Objetivo: chegar na nuvem com zero dúvida local.

Boa parte desta fase já terá sido resolvida pela tarefa de reconhecimento (§10.2), executada muito antes da sessão. O que resta aqui é a confirmação de que o estado continua íntegro no momento de subir.

| Passo | Ação | Critério de conclusão |
|---|---|---|
| 0.1 | `dotnet build` | verde |
| 0.2 | `dotnet format style --verify-no-changes` | código de saída zero |
| 0.3 | `dotnet test` | verde |
| 0.4 | `dotnet lambda package` e medir o tamanho | tamanho anotado |
| 0.5 | `terraform validate` | validação aceita o identificador de runtime |
| 0.6 | Conferir o arquivo de variáveis preenchido | nome do broker e identificador do segredo presentes |

**Regra de corte:** não avançar para a Fase 1 sem 0.1 a 0.3 verdes.

**Sobre 0.5:** esta verificação existe porque versões antigas do provedor rejeitam o identificador de runtime do .NET 10 ainda na validação local. Descobrir isso depois da inicialização do broker desperdiçaria o ciclo inteiro. A tarefa de reconhecimento já deve tê-la resolvido; aqui é confirmação.

**Lacuna herdada possível:** se a tarefa de reconhecimento constatou que a amostra de payload não contém evento de pagamento com valor monetário, o teste de contrato está incompleto e a captura acontece na Fase 5, quando o ambiente estiver de pé.

### 5.3 Fase 1 — inicialização do broker

A inicialização leva cerca de onze minutos e meio, medidos anteriormente. O plan trata esse tempo como janela de trabalho, não de espera.

Durante a inicialização, executar em paralelo:

- criar ou confirmar o segredo com as credenciais do broker, o que produz o identificador exigido pelas variáveis;
- preparar o arquivo de variáveis com nome do broker e identificador do segredo;
- revisar o grupo de segurança do broker, liberando a porta de entrada do protocolo seguro de mensageria;
- deixar o comando de topologia pronto no terminal da máquina que fica na rede privada.

**Critério de conclusão:** broker disponível e identificador do segredo em mãos.

### 5.4 Fase 2 — topologia cria as filas

O broker fica em rede privada, então quem fala com ele é a máquina dentro da rede, não a estação de trabalho.

Filas a materializar:

- `user-created.fcg-notifications-fn`
- `payment-processed.fcg-notifications-fn`

**Duas verificações obrigatórias antes de sair desta fase:**

1. **As filas existem e estão ligadas aos pontos de distribuição corretos.** Fila sem ligação recebe zero mensagens, e o sintoma é indistinguível de falha de permissão. Confundir os dois custa horas.
2. **Confirmar que as filas nasceram no domínio virtual padrão.** O reconhecimento já estabeleceu que a topologia usa o domínio padrão, então isto é confirmação, não descoberta. Se por algum motivo tiverem nascido em domínio nomeado, cada mapeamento precisará de bloco de acesso adicional.

### 5.5 Fase 3 — aplicar a infraestrutura da função

```
terraform init && terraform plan && terraform apply
```

**Critérios de conclusão:** aplicação sem erro, quatro saídas materializadas, e os dois mapeamentos em estado habilitado.

Este é o ponto de verdade. Se os mapeamentos ficarem em falha, é aqui que as incertezas de rede, credencial e permissão se manifestam.

**Procedimento de diagnóstico** — ler a mensagem literal e classificar:

| Sintoma | Causa provável | Ação |
|---|---|---|
| permissão negada com ação nomeada | política de rede incompleta | adicionar exatamente a ação citada e reaplicar |
| conexão recusada ou tempo esgotado | alcance do broker privado ou grupo de segurança | conferir porta liberada; se persistir, considerar broker público |
| falha de autenticação no protocolo | credencial ou domínio virtual | conferir segredo; conferir a anotação da Fase 2 |

A anotação do domínio virtual feita na Fase 2 é o que torna o terceiro caso distinguível do segundo.

### 5.6 Fase 4 — publicar o artefato

Se o caminho do pacote já apontava para o arquivo compactado, a Fase 3 já publicou. Esta fase cobre as iterações seguintes.

**Critério de conclusão:** a função responde a uma invocação de teste sem erro de inicialização. Um erro de handler não encontrado aparece aqui, indicando divergência entre a configuração e o nome real do método.

### 5.7 Fase 5 — prova da integração ponta a ponta

Esta é a fase que justifica todas as anteriores. A prova é pela saga real, não por invocação sintética, porque o que se quer demonstrar é que a mensagem publicada no broker aciona a função.

Primeiro fluxo, criação de usuário:

```
requisição de cadastro → evento publicado → distribuição → fila → integração → função → registro
```

**Critérios, em ordem:**

1. a fila recebeu a mensagem, visível antes de ser consumida;
2. a fila esvaziou e apresenta consumidor ativo;
3. o registro aparece no grupo de logs, com o texto do efeito e os campos estruturados de identificação e correlação.

O terceiro item é o critério real: é literalmente a cena exigida na demonstração.

Segundo fluxo, pagamento — o mais rico, porque exercita o valor monetário que motivou a revisão da §0.2. Provar os dois ramos: aprovado e recusado. O ramo recusado também valida o motivo da recusa e o desvio condicional do roteamento.

**Oportunidade:** se a tarefa de reconhecimento constatou que a amostra não continha evento de pagamento com valor monetário, capturar o payload aqui e incorporá-lo aos testes depois.

### 5.8 Fase 6 — verificações que só a nuvem responde

Com a integração provada, o restante roda barato porque o ambiente já está de pé.

| Ordem | Verificação | Procedimento | Ajuste se necessário |
|---|---|---|---|
| 6.1 | tempo de inicialização | ler a duração de inicialização no relatório de execução | subir a memória |
| 6.2 | deduplicação real | republicar a mesma mensagem e conferir que o efeito não se repete | — |
| 6.3 | comportamento em falha temporária | forçar exceção e observar se a mensagem retorna à fila | define a política de reentrega |
| 6.4 | relançar contra absorver | comparar os dois comportamentos | define a política de descarte |
| 6.5 | destino de falhas | inspecionar se a integração oferece destino configurável | informativo |

**6.3 e 6.4 rodam por último, deliberadamente:** eles introduzem mensagens problemáticas de propósito e podem exigir limpeza da fila. Executá-los antes contaminaria as medições anteriores. O resultado de 6.4 é o que permite confirmar ou inverter o padrão conservador da classificação de erros.

### 5.9 Ordem condensada

```
Fase 0  local .................. build, testes, pacote, validação
Fase 1  inicialização ~12min ... segredo, variáveis, rede
Fase 2  topologia .............. filas, ligações, domínio virtual
Fase 3  infraestrutura ......... mapeamentos habilitados
Fase 4  artefato ............... invocação sem erro
Fase 5  prova ponta a ponta .... registro visível
Fase 6  verificações ........... medição, deduplicação, falhas
```

### 5.10 Orçamento e pontos de corte

| Fase | Estimativa | Observação |
|---|---|---|
| 0 | 30 a 60 min | maior parte já feita nas tarefas de código |
| 1 | ~15 min | inicialização com trabalho paralelo |
| 2 | ~15 min | script adaptado do existente |
| 3 | 30 a 90 min | maior variância |
| 4 | ~10 min | |
| 5 | ~20 min | |
| 6 | ~45 min | |
| **Total** | **3 a 4 h** | uma sessão longa ou duas |

**Corte natural entre sessões:** o fim da Fase 5. Com a prova feita e a cena capturada, o objetivo principal está satisfeito; a Fase 6 é refinamento e pode ir para outra sessão sem perda de contexto.

**Regra de parada:** se a Fase 3 não fechar em cerca de noventa minutos, adotar a alternativa de broker público, já exercitada anteriormente. O requisito é a função ser acionada por mensagem — a rede privada é rigor arquitetural desejável, não exigência. Trocar destrava o objetivo e o modelo privado vira evolução documentada.

**Higiene de custo:** o broker é o item caro, cobrado por hora. Ao encerrar, decidir explicitamente entre mantê-lo ou destruí-lo, sabendo que religá-lo custa outros doze minutos. Registrar a decisão para a sessão seguinte.

---

## 6. Empacotamento .NET 10

### 6.1 Fatos verificados

| Questão | Resposta |
|---|---|
| existe runtime gerenciado para .NET 10? | sim, disponível desde janeiro de 2026, como runtime gerenciado e imagem base |
| identificador do runtime | `dotnet10` |
| a biblioteca de utilidades suporta .NET 10? | sim, declarado oficialmente |
| o provedor de infraestrutura aceita o identificador? | depende da versão; versões antigas rejeitam na validação |

O terceiro item reduz substancialmente o risco associado à biblioteca de idempotência: a verificação passa a ser rotina no primeiro restore, e não um risco central.

O quarto item é a descoberta mais valiosa desta seção, e está tratada em §4.1 e no passo 0.8.

### 6.2 Caminho principal

```bash
dotnet tool install -g Amazon.Lambda.Tools
dotnet lambda package -pl src/Fcg.Notifications.Fn -o fcg-notifications-fn.zip
```

**Razão da escolha:** a ferramenta oficial conhece o layout esperado pelo runtime gerenciado, com os assemblies na raiz do pacote. Montar o pacote manualmente é a causa clássica do erro de handler não encontrado, que custaria um ciclo de diagnóstico na Fase 4.

Alternativa manual, se a ferramenta apresentar problema:

```bash
dotnet publish src/Fcg.Notifications.Fn -c Release -r linux-x64 --self-contained false -o ./publish
cd publish && zip -r ../fcg-notifications-fn.zip . && cd ..
```

**Handler:** `Fcg.Notifications.Fn::Fcg.Notifications.Fn.Function::HandleAsync`, no formato assembly, tipo e método.

### 6.3 Caminho de contingência

Acionado apenas se o provedor rejeitar o identificador e atualizar a versão não for viável: runtime personalizado com publicação autocontida. Custo: pacote consideravelmente maior, o que pressiona a memória. Por isso é contingência, não padrão.

**Compilação nativa antecipada** merece nota como caminho descartado conscientemente. Ela reduziria tamanho e tempo de inicialização, mas depende de reflexão limitada, e tanto a biblioteca de mensageria quanto a de utilidades usam reflexão intensamente. Investigar consumiria orçamento com alto risco de impasse. A razão do descarte é boa matéria para a demonstração.

### 6.4 Impacto no pacote

Entram no pacote: biblioteca de mensageria e suas abstrações, biblioteca de utilidades, pacote de contratos, cliente do banco de chave-valor, bibliotecas de hospedagem da função e as extensões de configuração e log que a mensageria carrega.

Medição no passo 0.7, com três faixas de leitura:

| Tamanho | Leitura | Ação |
|---|---|---|
| abaixo de 15 MB | confortável | seguir com a memória inicial |
| 15 a 40 MB | aceitável | seguir e observar o tempo de inicialização |
| acima de 40 MB | pesado | considerar aumentar a memória preventivamente |

Não há estimativa aqui: o número sai da medição. A comparação é com o tempo de inicialização medido anteriormente, obtido sem estas duas bibliotecas.

### 6.5 Forma de entrega do pacote

Arquivo compactado local referenciado diretamente, em vez de armazenamento intermediário. Para uma função pequena com publicação manual, isso evita um repositório de objetos, uma política e uma etapa. Se o pacote ultrapassar cinquenta megabytes, limite do envio direto, passa a usar armazenamento intermediário. O ponto de virada é objetivo.

### 6.6 Fluxo na sessão

```
1. empacotar
2. medir o tamanho
3. validar a infraestrutura localmente
4. aplicar
5. iterações repetem 1 e 4
```

Os passos 1 a 3 pertencem à Fase 0.

---

## 7. Integração contínua

### 7.1 Escopo

A automação valida; a publicação é manual, por disciplina. Isso não é limitação técnica: é controle sobre um ambiente que cobra por hora em uma conta com crédito finito.

**Consequência relevante:** a automação não precisa de credencial de nuvem. O único segredo é o token do próprio ambiente de execução, usado para acessar o repositório de pacotes. Zero credencial de nuvem no repositório merece uma linha no arquivo de apresentação e uma menção na demonstração.

### 7.2 Restauração autenticada

O repositório de pacotes exige token mesmo para pacotes públicos, ao contrário do registro de imagens. Sem credencial, a restauração falha com erro de autorização.

### 7.3 O fluxo

```yaml
name: ci

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

permissions:
  contents: read
  packages: read

jobs:
  build-e-testes:
    runs-on: ubuntu-latest

    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Instalar o SDK
        uses: actions/setup-dotnet@v4
        with:
          dotnet-version: '10.0.x'

      - name: Autenticar na fonte de pacotes
        run: |
          dotnet nuget update source github-fcg \
            --username ${{ github.actor }} \
            --password ${{ secrets.GITHUB_TOKEN }} \
            --store-password-in-clear-text

      - name: Restaurar
        run: dotnet restore

      - name: Compilar
        run: dotnet build --no-restore -c Release

      - name: Verificar estilo
        run: dotnet format style --verify-no-changes --no-restore

      - name: Executar testes
        run: dotnet test --no-build -c Release

      - name: Verificar formatação da infraestrutura
        run: terraform fmt -check -recursive terraform/
```

**Notas de desenho:**

- **Um trabalho, não três.** O molde anterior usa três porque publica imagem; aqui não há imagem, e um trabalho sequencial evita recompilar.
- **Formatação verificada dentro da compilação.** A propriedade do arquivo de configuração de build liga a verificação automaticamente no ambiente de integração.
- **Sem avisos como erro**, conforme §1.4. O estilo continua verificado pelos dois mecanismos acima.
- **Formatação da infraestrutura sim, validação não.** A verificação de formato roda sem provedor nem credencial. A validação completa exige inicializar o provedor, e a validação que realmente importa acontece no passo 0.8 da sessão, com a versão exata que será usada.

### 7.4 Não vazamento

A verificação estrutural fica a cargo do gancho já existente no repositório, que impede o versionamento de arquivos com nomes proibidos.

O que o gancho não cobre é referência **no conteúdo**, em especial em comentários — o vazamento mais escorregadio, porque o arquivo tem nome inocente. Há dois tipos:

1. **Nomeação literal.** Citação direta de nome de diretório ou arquivo de planejamento. Detectável por expressão regular.
2. **Referência oblíqua.** Menção a decisão numerada, hipótese identificada, número de seção ou identificador de tarefa. Não cita nome proibido, mas denuncia a existência de um artefato externo. Não detectável sem falso positivo excessivo.

Identificadores seguros para ampliar o gancho, por não ocorrerem em código legítimo: padrões de hipótese com prefixo, decisões numeradas com prefixo, menções a categorias numeradas de teste, referências a spike numerado e o símbolo de seção seguido de número.

Termos que **não** entram em expressão regular por gerarem ruído: as palavras plano, especificação, tarefa e portão, que aparecem em contextos técnicos legítimos.

Para o tipo 2 a defesa é a regra de §0.3 aplicada na escrita, verificada na revisão de cada tarefa.

### 7.5 O que a automação prova

| Prova | Como |
|---|---|
| o código compila | compilação |
| o pacote de contratos resolve autenticado | restauração |
| o envelope real é decodificado | teste de decodificação |
| o contrato dos eventos foi preservado | teste de contrato |
| o roteamento está correto | teste de roteamento |
| os handlers herdados mantêm comportamento | testes herdados |
| a classificação de erro funciona | teste de classificação |
| o estilo está coerente | verificação de estilo e formatação |

**Não prova:** alcance do broker, credencial de protocolo, comportamento de falha da integração, deduplicação real e tempo de inicialização. Tudo isso pertence à sessão, por construção.

---

## 8. Esqueleto de testes locais

### 8.1 Fronteira

Testes locais são os que rodam sem nuvem e sem broker. É o que a automação executa e o que a Fase 0 usa como portão. Deduplicação real, comportamento de falha da integração e tempo de inicialização ficam para a sessão.

Princípio de ordenação: cada teste prova uma junta diferente da cadeia. Se a decodificação falha, os demais não têm o que provar.

### 8.2 Projeto de teste

```xml
<Project Sdk="Microsoft.NET.Sdk">

  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <IsPackable>false</IsPackable>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="coverlet.collector" Version="6.0.4" />
    <PackageReference Include="FluentAssertions" Version="7.2.0" />
    <PackageReference Include="Microsoft.Extensions.Diagnostics.Testing" Version="10.0.0" />
    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.14.1" />
    <PackageReference Include="xunit" Version="2.9.3" />
    <PackageReference Include="xunit.runner.visualstudio" Version="3.1.4" />
  </ItemGroup>

  <ItemGroup>
    <ProjectReference Include="..\..\src\Fcg.Notifications.Fn\Fcg.Notifications.Fn.csproj" />
  </ItemGroup>

  <ItemGroup>
    <Using Include="Xunit" />
  </ItemGroup>

  <ItemGroup>
    <None Update="Fixtures\payload-esm-real.json" CopyToOutputDirectory="PreserveNewest" />
  </ItemGroup>

</Project>
```

Versões idênticas às do repositório antecessor. A biblioteca de asserções fica na versão sete por causa da mudança de licenciamento nas versões seguintes.

O último grupo é a única adição: a amostra precisa ir para o diretório de saída, senão o teste não a encontra em tempo de execução.

### 8.3 A amostra de payload

`Fixtures/payload-esm-real.json` guarda o payload capturado anteriormente, salvo literalmente. É o que transforma incerteza em teste determinístico.

**Requisito importante:** a amostra precisa conter um evento de pagamento com valor monetário preenchido. Sem isso, o teste de contrato passa e o problema de conversão de valores monetários só apareceria em produção — exatamente o problema que motivou a revisão da §0.2.

**Pendência da Fase 0.1:** conferir se a amostra existente atende. Se não atender, capturar durante a Fase 5, quando o ambiente estiver de pé, e completar o teste depois. Nenhum outro teste depende disso.

### 8.4 Decodificação do envelope

```csharp
using System.Text.Json;
using FluentAssertions;
using MassTransit.Serialization;

namespace Fcg.Notifications.Fn.Tests;

public class EnvelopeParserTests
{
    [Fact]
    public void DeveDecodificarEnvelopeDoPayloadReal()
    {
        string base64 = PayloadFixture.PrimeiraMensagemBase64();

        MessageEnvelope envelope = EnvelopeParser.Parse(base64);

        envelope.MessageId.Should().NotBeNullOrWhiteSpace();
        envelope.MessageType.Should().NotBeNullOrEmpty();
        envelope.Message.Should().NotBeNull();
    }

    [Fact]
    public void DeveExporCorpoComoElementoJson()
    {
        string base64 = PayloadFixture.PrimeiraMensagemBase64();

        MessageEnvelope envelope = EnvelopeParser.Parse(base64);

        envelope.Message.Should().BeOfType<JsonElement>();
    }

    [Fact]
    public void DeveRejeitarConteudoInvalido()
    {
        Action acao = () => EnvelopeParser.Parse("conteudo invalido");

        acao.Should().Throw<FormatException>();
    }
}
```

O segundo teste fecha a dúvida sobre o tipo concreto do corpo. Se falhar, a mensagem de erro revela o tipo real e o ajuste é de duas linhas.

### 8.5 Contrato dos eventos

O teste mais importante do conjunto.

```csharp
using Fcg.Contracts.Enums;
using Fcg.Contracts.Events;
using FluentAssertions;

namespace Fcg.Notifications.Fn.Tests;

public class ContratoDeEventosTests
{
    [Fact]
    public void DeveDesserializarCriacaoDeUsuarioComTodosOsCampos()
    {
        UserCreatedEvent evt = PayloadFixture.LerEvento<UserCreatedEvent>("user-created");

        evt.UserId.Should().NotBeEmpty();
        evt.Email.Should().NotBeNullOrWhiteSpace();
        evt.Name.Should().NotBeNullOrWhiteSpace();
    }

    [Fact]
    public void DeveDesserializarPagamentoComValorMonetarioPreservado()
    {
        PaymentProcessedEvent evt = PayloadFixture.LerEvento<PaymentProcessedEvent>(
            "payment-processed"
        );

        evt.OrderId.Should().NotBeEmpty();
        evt.UserEmail.Should().NotBeNullOrWhiteSpace();
        evt.GameName.Should().NotBeNullOrWhiteSpace();
        evt.Status.Should().BeOneOf(PaymentStatus.Approved, PaymentStatus.Rejected);
        evt.Amount.Should().BeGreaterThan(0);
    }
}
```

A última asserção parece modesta e é decisiva: é exatamente o que teria detectado o problema descrito na §0.2. Valor monetário chegando zerado significa que a convenção de serialização não foi respeitada.

### 8.6 Roteamento

```csharp
using FluentAssertions;
using MassTransit.Serialization;

namespace Fcg.Notifications.Fn.Tests;

public class MessageDispatcherTests
{
    [Fact]
    public async Task DeveRotearCriacaoDeUsuarioParaBoasVindas()
    {
        var contexto = new ContextoDeDispatch();
        MessageEnvelope envelope = PayloadFixture.Envelope("user-created");

        await contexto.Dispatcher.DispatchAsync(envelope, CancellationToken.None);

        contexto.BoasVindas.Collector.GetSnapshot().Should().ContainSingle();
        contexto.Confirmacao.Collector.GetSnapshot().Should().BeEmpty();
        contexto.Recusa.Collector.GetSnapshot().Should().BeEmpty();
    }

    [Fact]
    public async Task DeveRotearPagamentoAprovadoParaConfirmacao()
    {
        var contexto = new ContextoDeDispatch();
        MessageEnvelope envelope = PayloadFixture.Envelope("payment-approved");

        await contexto.Dispatcher.DispatchAsync(envelope, CancellationToken.None);

        contexto.Confirmacao.Collector.GetSnapshot().Should().ContainSingle();
        contexto.Recusa.Collector.GetSnapshot().Should().BeEmpty();
    }

    [Fact]
    public async Task DeveRotearPagamentoRecusadoParaRecusa()
    {
        var contexto = new ContextoDeDispatch();
        MessageEnvelope envelope = PayloadFixture.Envelope("payment-rejected");

        await contexto.Dispatcher.DispatchAsync(envelope, CancellationToken.None);

        contexto.Recusa.Collector.GetSnapshot().Should().ContainSingle();
        contexto.Confirmacao.Collector.GetSnapshot().Should().BeEmpty();
    }

    [Fact]
    public async Task DeveRejeitarTipoDeMensagemDesconhecido()
    {
        var contexto = new ContextoDeDispatch();
        MessageEnvelope envelope = PayloadFixture.EnvelopeComTipo("urn:message:Outro:Evento");

        Func<Task> acao = () => contexto.Dispatcher.DispatchAsync(envelope, CancellationToken.None);

        await acao.Should().ThrowAsync<NotSupportedException>();
    }
}
```

**Decisão de teste:** verificar o roteamento pelo registro de log de cada handler, em vez de por objetos simulados. Como os handlers herdados apenas registram, o log é o efeito observável, e essa abordagem preserva a herança intacta sem exigir interfaces artificiais criadas apenas para teste.

`ContextoDeDispatch` é um auxiliar que monta os três registradores falsos e o roteador, evitando repetição.

### 8.7 Handlers herdados

Portados com uma única alteração: as diretivas de uso do espaço de nomes novo. Os corpos permanecem idênticos, o que prova que a herança preservou o comportamento.

```csharp
using Fcg.Notifications.Fn.Commands;
using Fcg.Notifications.Fn.Handlers;
using FluentAssertions;
using Microsoft.Extensions.Logging.Testing;

namespace Fcg.Notifications.Fn.Tests;

public class HandlersHerdadosTests
{
    [Fact]
    public async Task DeveRegistrarBoasVindasComNomeEEmail()
    {
        FakeLogger<EnviarBoasVindasHandler> logger = new();
        EnviarBoasVindasHandler handler = new(logger);

        await handler.HandleAsync(
            new BoasVindasCommand("ana@fcg.com", "Ana"),
            CancellationToken.None
        );

        FakeLogRecord registro = logger.Collector.GetSnapshot().Single();
        registro.Message.Should().Contain("Ana").And.Contain("ana@fcg.com");
    }

    [Fact]
    public async Task DeveRegistrarConfirmacaoComJogoEPedido()
    {
        FakeLogger<EnviarConfirmacaoHandler> logger = new();
        EnviarConfirmacaoHandler handler = new(logger);
        Guid pedidoId = Guid.NewGuid();

        await handler.HandleAsync(
            new ConfirmacaoCompraCommand("ana@fcg.com", "Ana", "Hades", pedidoId),
            CancellationToken.None
        );

        FakeLogRecord registro = logger.Collector.GetSnapshot().Single();
        registro.Message.Should().Contain("Hades").And.Contain(pedidoId.ToString());
    }

    [Fact]
    public async Task DeveRegistrarRecusaComMotivo()
    {
        FakeLogger<EnviarRecusaHandler> logger = new();
        EnviarRecusaHandler handler = new(logger);

        await handler.HandleAsync(
            new RecusaCompraCommand("ana@fcg.com", "Ana", "Hades", Guid.NewGuid(), "Cartão recusado"),
            CancellationToken.None
        );

        FakeLogRecord registro = logger.Collector.GetSnapshot().Single();
        registro.Message.Should().Contain("Cartão recusado");
    }

    [Fact]
    public async Task DeveIncluirPrefixoEmTodasAsMensagens()
    {
        FakeLogger<EnviarBoasVindasHandler> boasVindas = new();
        FakeLogger<EnviarConfirmacaoHandler> confirmacao = new();
        FakeLogger<EnviarRecusaHandler> recusa = new();
        Guid pedidoId = Guid.NewGuid();

        await new EnviarBoasVindasHandler(boasVindas).HandleAsync(
            new BoasVindasCommand("ana@fcg.com", "Ana"),
            CancellationToken.None
        );
        await new EnviarConfirmacaoHandler(confirmacao).HandleAsync(
            new ConfirmacaoCompraCommand("ana@fcg.com", "Ana", "Hades", pedidoId),
            CancellationToken.None
        );
        await new EnviarRecusaHandler(recusa).HandleAsync(
            new RecusaCompraCommand("ana@fcg.com", "Ana", "Hades", pedidoId, "Cartão recusado"),
            CancellationToken.None
        );

        boasVindas.Collector.GetSnapshot().Single().Message.Should().StartWith("[EMAIL]");
        confirmacao.Collector.GetSnapshot().Single().Message.Should().StartWith("[EMAIL]");
        recusa.Collector.GetSnapshot().Single().Message.Should().StartWith("[EMAIL]");
    }
}
```

### 8.8 Classificação de erros

```csharp
using Amazon.DynamoDBv2.Model;
using FluentAssertions;

namespace Fcg.Notifications.Fn.Tests;

public class ClassificadorErroTests
{
    [Theory]
    [MemberData(nameof(FalhasTemporarias))]
    public void DeveClassificarFalhasDeInfraestruturaComoTemporarias(Exception ex)
    {
        ClassificadorErro.EhTransiente(ex).Should().BeTrue();
    }

    [Theory]
    [MemberData(nameof(FalhasDefinitivas))]
    public void DeveClassificarFalhasDeContratoComoDefinitivas(Exception ex)
    {
        ClassificadorErro.EhTransiente(ex).Should().BeFalse();
    }

    [Fact]
    public void DeveTratarExcecaoDesconhecidaComoDefinitiva()
    {
        ClassificadorErro.EhTransiente(new Exception("qualquer")).Should().BeFalse();
    }

    public static TheoryData<Exception> FalhasTemporarias() =>
        [
            new TimeoutException(),
            new ProvisionedThroughputExceededException("limite"),
            new HttpRequestException("rede"),
        ];

    public static TheoryData<Exception> FalhasDefinitivas() =>
        [
            new NotSupportedException("tipo desconhecido"),
            new System.Text.Json.JsonException("corpo malformado"),
            new InvalidOperationException("envelope invalido"),
        ];
}
```

A classe classificadora tem visibilidade interna, e o projeto principal declara acesso ao projeto de teste (§1.5). A alternativa seria torná-la pública, o que ampliaria a superfície sem necessidade.

### 8.9 Critérios de conclusão

```bash
dotnet build
dotnet format style --verify-no-changes
dotnet test
```

Os três verdes. Há ainda um critério qualitativo que a contagem não captura: o teste de contrato precisa exercitar um valor monetário real. Testes verdes com amostra incompleta dão falsa segurança justamente na junta mais frágil.

---

## 9. O que este Plan não fixa

A sessão de reconhecimento (§0.25) fechou vários itens que este quadro antes listava como abertos: versões dos pacotes, tipo do parâmetro de evento, domínio virtual das filas e aceitação do runtime. O que permanece genuinamente aberto:

| Item | Por quê |
|---|---|
| conjunto exato de ações de rede na política | fecha por observação no primeiro apply com broker privado; o spike usava broker público e não exerceu esse caminho |
| se a função precisa entrar na rede privada | fecha na primeira aplicação |
| tamanho do pacote e tempo de inicialização | fecham por medição |
| tipo exato da exceção de condição da biblioteca de idempotência | fecha na tarefa de deduplicação, contra o pacote e o banco local |
| valor monetário no teste de contrato | a amostra não tinha pagamento; fecha com captura na prova ponta a ponta |
| texto final das mensagens de log estruturado | detalhe de implementação |
| conteúdo do arquivo de apresentação | escrito após a prova, com números reais |

---

## 10. Encaminhamento

### 10.1 Classificação das pendências

Nem toda pendência aberta tem o mesmo efeito sobre as tarefas. A distinção que importa é entre pendência **contida**, que cabe em um arquivo e não afeta as demais tarefas, e pendência **contaminante**, que atravessa fronteiras e pode inverter a ordem de dependência entre tarefas.

**Contidas** — resolvem-se dentro de um único arquivo, sem efeito colateral:

| Pendência | Onde resolve |
|---|---|
| versões dos pacotes | arquivo de projeto |
| conjunto de ações de rede na política | arquivo de permissões |
| domínio virtual das filas | arquivo de mapeamentos |
| se a função entra na rede privada | arquivo da função |
| memória e tamanho do pacote | um número em variável |

Estas não prejudicam nenhuma tarefa. Fixá-las por antecipação seria invenção, e o custo de resolvê-las no momento certo é baixo.

**Contaminantes** — atravessam fronteiras e exigem tratamento antes das demais tarefas:

| Pendência | Alcance |
|---|---|
| tipo do parâmetro de evento recebido | assinatura do orquestrador, configuração do handler na infraestrutura, forma de carregar a amostra nos testes, possivelmente uma dependência a mais |
| disponibilidade da biblioteca de utilidades | implementação de deduplicação, wiring de log, arquivo de projeto, variável de ambiente declarada na infraestrutura |
| amostra sem valor monetário | deixa um teste incompleto até que uma sessão de nuvem aconteça, invertendo a ordem natural |

### 10.2 Tarefa zero — reconhecimento (concluída)

A tarefa zero **já foi executada**. Ela resolveu as três pendências contaminantes e mais algumas, todas registradas em §0.25 e §0.26. Um resumo do que fechou: tipo do parâmetro de evento e do corpo do envelope, estrutura de extração do lote, versões dos pacotes, superfície e compatibilidade da biblioteca de idempotência, aceitação do runtime pelo provedor, e domínio virtual das filas.

Restaram como fato, não como dúvida, quatro lacunas: ações de rede da política não exercidas (o broker do spike era público), ausência de payload de pagamento na amostra, iteração do lote nunca implementada antes, e ausência de infraestrutura de referência para função, mapeamento e política. Todas estão em §0.25 e informam as tarefas correspondentes.

**Consequência para o encaminhamento:** as tarefas de código já podem ser escritas com os fatos no corpo, sem espaços reservados nem bifurcações nos pontos que o reconhecimento fechou. É a condição que torna seguro delegar as tarefas mecânicas a um laço de execução, se for essa a escolha.

### 10.3 Ordem das tarefas

A ordem abaixo respeita a dependência real. Note que o orquestrador vem **antes** dos testes de decodificação, porque o tipo do parâmetro de evento determina como a amostra é carregada nos testes.

| # | Tarefa | Depende de |
|---|---|---|
| 0 | Reconhecimento — **concluída** (§10.2) | — |
| 1 | Estrutura do repositório, projeto e configuração de build | 0 |
| 2 | Handlers e comandos herdados, com colapso de espaços de nomes | 1 |
| 3 | Orquestrador, decodificação de envelope e classificação de erros | 1 |
| 4 | Roteamento por tipo de mensagem | 2, 3 |
| 5 | Deduplicação sobre a biblioteca de utilidades, atrás da fronteira de aplicação | 1 |
| 6 | Testes locais completos | 3, 4, 5 |
| 7 | Infraestrutura declarada | — |
| 8 | Automação de integração | 6 |
| 9 | Sessão de aplicação, conforme §5 | 7, 8 |

**Mudança em relação a uma leitura ingênua da ordem:** decodificação e orquestrador ficam juntos na tarefa 3, porque compartilham o tipo do parâmetro de evento. Separá-los criaria uma tarefa que não pode ser concluída sem antecipar a decisão da outra. Com o reconhecimento concluído, o tipo já é fato, então a tarefa 3 nasce sem essa dependência em aberto.

**A tarefa 5 usa a biblioteca de utilidades diretamente**, pela interface de armazenamento pública, conforme decidido a partir da evidência do reconhecimento (§2). Não há mais bifurcação entre duas implementações.

**A tarefa 7 não depende de nenhuma tarefa de código** — runtime, handler e versões já são fato. A infraestrutura declarada pode ser escrita em paralelo com toda a implementação. Isso dá folga de agendamento.

### 10.4 Formato dos inputs de tarefa

Cada tarefa é uma sessão independente. O input reestabelece contexto, instrui a propor o plano antes de editar, e define critérios de conclusão verificáveis por comando — nunca por afirmação de que um arquivo foi editado.

Toda tarefa que gera código carrega, no input, as duas restrições de §0.3:

1. comentários nunca em caixa alta;
2. comentários nunca referenciam artefato de planejamento, decisão numerada, hipótese identificada, número de seção ou identificador de tarefa.

Nenhuma das duas é detectável pelo compilador. Ambas dependem de constarem explicitamente na instrução de cada sessão.

Critérios de conclusão padrão para tarefas de código:

```bash
dotnet build
dotnet format style --verify-no-changes
dotnet test
```
