# Tarefas — `fcg-notifications-fn`

Fila de trabalho do laço. Precedência de fontes: os fatos do repositório vencem o plano quando discordam; este artefato vence o plano quando o plano deixou costura em aberto e aqui ela está fechada.

Estados: `pendente`, `em-andamento`, `concluída`, `bloqueada`. Campo `Fila`: `loop`, `manual`, ou `—` para tarefa já fechada fora desta fila.

O campo `Estado` é escrito pelo agente nas transições da tarefa (`em-andamento` ao começar, `concluída` ao terminar). O campo `Tentativas` e a marca `bloqueada` da terceira falha são escritos pelo gate, nunca pelo agente.

O portão de conclusão e as duas invariantes de comentário vivem no contrato do repositório e não se repetem por tarefa. Lembrete único: comentário nunca em caixa alta, comentário nunca cita procedência de planejamento — inclusive em `.tf`, `.yaml` e mensagens de `Skip`.

Grafo, como lista de adjacência. Copiado do plano, com uma aresta acrescentada: `T3 → T7`. O plano diz que a infraestrutura declarada não depende de código para ser **escrita**, e isso continua verdadeiro; mas o campo `Depende de` governa elegibilidade no laço, e as asserções de T7 só são verificáveis com o código presente. A aresta é o menor conjunto que torna T7 verificável.

```
T0  →  T1
T1  →  T2, T3, T5
T2  →  T4
T3  →  T4, T7
T4  →  T6
T5  →  T6
T6  →  T8
T7  →  T9
T8  →  T9
T9  →  T10
```

---

## T0 — Reconhecimento
Fila: —
Estado: concluída
Tentativas: 0
Depende de: —

Escopo: fechada antes desta fila. Resultados nos fatos do repositório e nas seções de fatos do plano. Não reexecutar.

---

## T1 — Estrutura do repositório, projeto e configuração de build
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T0

Escopo: o repositório passa a compilar, formatar e testar do zero, com os dois projetos, a configuração de build e a fronteira de aplicação de idempotência no lugar. Nenhum comportamento de negócio ainda.

Não está no escopo: handlers, orquestrador, roteador, implementação de deduplicação, infraestrutura declarada, automação.

**Materializar**

- Estrutura de diretórios conforme o layout do plano (§1.1), exceto os arquivos atribuídos às tarefas seguintes.
- `Directory.Build.props` — literal do plano (§1.4). `TreatWarningsAsErrors` não entra; `EnforceCodeStyleInBuild` e CSharpier entram.
- `src/Fcg.Notifications.Fn/Fcg.Notifications.Fn.csproj` — literal do plano (§1.5), com as oito referências de pacote exatamente nas versões dos fatos do repositório. O bloco de visibilidade interna para o projeto de teste entra agora, porque tarefas seguintes dependem dele.
- `tests/Fcg.Notifications.Fn.Tests/Fcg.Notifications.Fn.Tests.csproj` — literal do plano (§8.2), inclusive o item que copia a amostra para o diretório de saída. A amostra em si chega em T3; o item pode preceder o arquivo sem quebrar o build.
- `src/Fcg.Notifications.Fn/Abstractions/IIdempotencyStore.cs` — herdado do serviço antecessor, alterando apenas a linha de espaço de nomes. Nasce aqui, e não em T3 ou T5, porque as duas dependem só desta tarefa, nenhuma depende da outra, e ambas compilam contra esta interface.
- `.editorconfig` e `nuget.config` — copiados do serviço antecessor sem alteração.
- `Fcg.Notifications.Fn.sln`, referenciando os dois projetos. Sem ele, `dotnet build` e `dotnet format` na raiz não têm alvo único e o portão não roda.
- `.gitignore` contendo apenas artefatos de build (`bin/`, `obj/`, `publish/`, `*.zip`). Nenhum caminho de planejamento aparece nele; a exclusão desses caminhos é feita pela via de exclusão local do controle de versão, fora da árvore versionada.
- `README.md` curto: o que a função faz, como compilar, como empacotar, como testar. Sem menção a documento de planejamento.
- `tests/Fcg.Notifications.Fn.Tests/FumacaTests.cs` — um teste único que resolve por reflexão o tipo da fronteira de idempotência a partir do assembly de produção e afirma que ele expõe o método de marcação. Existe para que o portão tenha o que executar desde a primeira tarefa; será mantido.

**Decisões fechadas**

- Ajuste autorizado, e apenas este, se o build acusar tipo de log ou de injeção de dependência ausente: acrescentar `Microsoft.Extensions.Logging.Abstractions` e `Microsoft.Extensions.DependencyInjection` ao arquivo de projeto, registrando nos fatos que não vieram por dependência transitiva. Nenhuma outra referência é acrescentada sem que o compilador a exija.

**Registrar nos fatos**

- Se alguma versão dos fatos não resolver no restore, a versão efetivamente resolvida e o motivo.
- Se as duas referências do ajuste autorizado precisaram ser acrescentadas.

Pronto quando:
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde, com pelo menos um teste executado
- [ ] `dotnet list src/Fcg.Notifications.Fn/Fcg.Notifications.Fn.csproj package` lista os oito pacotes nas versões dos fatos do repositório
- [ ] `grep -r "TreatWarningsAsErrors" . --exclude-dir=.git --exclude-dir=bin --exclude-dir=obj` não retorna nada
- [ ] `git ls-files | grep -Ei "(^|/)\.claude(/|$)|(^|/)\.specify(/|$)|(^|/)claude\.md$"` não retorna nada. Só os nomes estruturalmente proibidos entram na expressão; as palavras plano, especificação e tarefa ficam de fora por ruído, pelo mesmo critério do gancho de T8

---

## T2 — Handlers e comandos herdados, com colapso de espaços de nomes
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T1

Escopo: os três handlers de negócio e os três comandos passam a existir na função, com comportamento provado idêntico ao do serviço antecessor.

Não está no escopo: roteamento, registro em injeção de dependência, qualquer consciência de mensageria dentro dos handlers.

**Materializar**

- `src/Fcg.Notifications.Fn/Handlers/EnviarBoasVindasHandler.cs`, `EnviarConfirmacaoHandler.cs`, `EnviarRecusaHandler.cs`.
- `src/Fcg.Notifications.Fn/Commands/BoasVindasCommand.cs`, `ConfirmacaoCompraCommand.cs`, `RecusaCompraCommand.cs`.
- `tests/Fcg.Notifications.Fn.Tests/HandlersHerdadosTests.cs` — literal do plano (§8.7), quatro fatos.

**Origem e regra de cópia**

Os seis arquivos vêm do serviço antecessor `fcg-notifications`, obtidos por tarball do repositório, não reescritos de memória. Nos originais cada handler vive em subespaço de nomes por funcionalidade; aqui todos passam a `Fcg.Notifications.Fn.Handlers` e `Fcg.Notifications.Fn.Commands`. **A única linha que muda em cada arquivo é a de espaço de nomes.** O corpo permanece byte-idêntico — é isso que faz os testes herdados valerem como prova de que a herança não alterou comportamento. Nos testes, além do espaço de nomes do arquivo, mudam as diretivas de uso.

**Registrar nos fatos**

- Apenas se algum arquivo original divergir do que os fatos descrevem (assinatura, prefixo da mensagem de log, campos do comando).

Pronto quando:
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde
- [ ] `dotnet test --filter "FullyQualifiedName~HandlersHerdadosTests"` executa quatro testes, todos verdes
- [ ] para cada um dos seis arquivos herdados, `diff` contra o original do tarball do serviço antecessor mostra alteração restrita à linha de espaço de nomes
- [ ] `grep -L "^namespace Fcg.Notifications.Fn.Handlers;" src/Fcg.Notifications.Fn/Handlers/*.cs` não retorna nada

---

## T3 — Orquestrador, decodificação de envelope e classificação de erros
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T1

Escopo: o núcleo indivisível. A função passa a decodificar o envelope real, percorrer o lote agrupado por fila, abrir escopo de log por mensagem, consultar a fronteira de deduplicação e aplicar a política de erro. Tarefa única porque decodificação e orquestrador compartilham o tipo do parâmetro de evento; separá-las cria tarefa inconcluível.

Não está no escopo: os ramos de roteamento por evento (T4), a implementação real da deduplicação (T5), a composição e o registro em injeção de dependência (T6).

**Materializar**

- `EnvelopeParser.cs` — literal do plano (§3.2).
- `ClassificadorErro.cs` — literal do plano (§3.5), com o padrão conservador para exceção desconhecida.
- `Function.cs` — corpo do plano (§3.4), incluindo `ExtrairMensagens` com os nomes de campo observados no gatilho real, **com a correção de assinatura descrita abaixo**.
- Atributo de serializador no nível do assembly, declarando o serializador padrão da plataforma. É o que torna o parâmetro de entrada um elemento JSON bruto.
- `MessageDispatcher.cs` — apenas a casca: tipo público selado, construtor sem dependências, e `DispatchAsync(MessageEnvelope, CancellationToken)` que lança para tipo de mensagem não reconhecido. Os ramos de negócio chegam em T4. A casca existe porque esta tarefa não depende de T2 e o orquestrador precisa do tipo para compilar.
- `tests/Fcg.Notifications.Fn.Tests/Fixtures/payload-esm-real.json` — a amostra capturada no reconhecimento, copiada literalmente, sem edição. Se a amostra não estiver acessível, **reportar a ausência no fluxo de erro padrão e encerrar o turno sem editar nenhum arquivo** — não fabricar amostra, não escrever o campo de estado.
- `tests/Fcg.Notifications.Fn.Tests/Fixtures/PayloadFixture.cs` — nesta tarefa expõe apenas `PrimeiraMensagemBase64()`, que navega o agrupamento por fila da raiz, toma a primeira fila, a primeira mensagem e devolve o campo de dado.
- `tests/Fcg.Notifications.Fn.Tests/EnvelopeParserTests.cs` — literal do plano (§8.4).
- `tests/Fcg.Notifications.Fn.Tests/ClassificadorErroTests.cs` — literal do plano (§8.8).

**Correção de assinatura — decisão fechada, o plano precisa dela**

O runtime gerenciado injeta o contexto de execução como segundo parâmetro do método de entrada; ele não sabe fornecer um token de cancelamento. E duas sobrecargas de mesmo nome tornam ambígua a resolução do método pela tripla configurada. Portanto:

```csharp
// Entrada invocada pelo runtime. O token deriva do tempo restante da execução, para
// que um estouro de tempo cancele o processamento de forma cooperativa em vez de ser
// interrompido no meio de uma mensagem.
public async Task HandleAsync(JsonElement evento, ILambdaContext context)
{
    using CancellationTokenSource cts = new(context.RemainingTime);
    await ProcessarLoteAsync(evento, cts.Token);
}

internal async Task ProcessarLoteAsync(JsonElement evento, CancellationToken ct)
{
    // corpo do laço conforme o plano
}
```

O nome do método na tripla do handler continua sendo o da entrada pública. O corpo do laço, o escopo de log, a consulta de deduplicação e os dois blocos de captura ficam no método interno, que é o alvo dos testes — a visibilidade interna já está declarada para o projeto de teste.

**Registrar nos fatos**

- Confirmação, ou desmentido, de que o corpo do envelope chega como elemento JSON.
- Qualquer divergência entre os nomes de campo do gatilho descritos nos fatos e os observados na amostra.

Pronto quando:
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde
- [ ] `dotnet test --filter "FullyQualifiedName~EnvelopeParserTests"` executa três testes, todos verdes
- [ ] `dotnet test --filter "FullyQualifiedName~ClassificadorErroTests"` verde, cobrindo as três falhas temporárias, as três definitivas e a desconhecida
- [ ] a amostra existe no diretório de saída do projeto de teste após o build
- [ ] reflexão sobre o assembly de produção encontra método público de instância `HandleAsync` no tipo `Fcg.Notifications.Fn.Function` recebendo elemento JSON e contexto de execução, e apenas um método com esse nome

---

## T4 — Roteamento por tipo de mensagem
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T2, T3

Escopo: o roteador passa a mapear evento para handler de negócio, reproduzindo literalmente o que os consumidores do serviço antecessor faziam, com desserialização explícita do corpo pelas opções de serialização da biblioteca de mensageria.

Não está no escopo: composição, deduplicação, o teste de contrato de valor monetário.

**Materializar**

- `MessageDispatcher.cs` completo — literal do plano (§3.3): construtor com os três handlers, casamento por sufixo do identificador de tipo, desvio por estado de pagamento, e exceção para estado ou tipo não suportado.
- Extensão de `PayloadFixture`: `Envelope(string caso)` e `EnvelopeComTipo(string urn)`.
- `tests/Fcg.Notifications.Fn.Tests/MessageDispatcherTests.cs` — literal do plano (§8.6), quatro fatos, mais o auxiliar `ContextoDeDispatch` que monta os três registradores falsos e o roteador.

**Decisão fechada — origem dos envelopes de pagamento no teste**

A amostra real contém apenas criação de usuário. O caso `user-created` vem da amostra. Os casos `payment-approved` e `payment-rejected` são **sintetizados** pelo auxiliar: monta-se um documento de envelope com os mesmos nomes de campo observados na amostra real, com o valor monetário escrito **como texto** para exercitar a convenção do produtor, codifica-se em base64 e passa-se pelo decodificador de envelope. Sintetizar é legítimo aqui porque estes testes provam **roteamento**, não fidelidade de fio.

Isto **não** fecha a lacuna do valor monetário. Um envelope sintetizado com as mesmas opções de serialização usadas para lê-lo não prova nada sobre o produtor real. O teste de contrato monetário permanece pendente até a captura na prova ponta a ponta, e nenhuma tarefa da fila pode marcá-lo como fechado.

**Registrar nos fatos**

- Apenas se o casamento por sufixo falhar contra os identificadores de tipo da amostra real, com o formato observado.

Pronto quando:
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde
- [ ] `dotnet test --filter "FullyQualifiedName~MessageDispatcherTests"` executa quatro testes, todos verdes
- [ ] o teste de criação de usuário roteia a partir do envelope da amostra real, não de envelope sintetizado
- [ ] o teste de tipo desconhecido resulta em exceção de operação não suportada

---

## T5 — Deduplicação sobre a biblioteca de utilidades
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T1

Escopo: a fronteira de idempotência ganha implementação real sobre o armazenamento da biblioteca de utilidades, provada nos dois caminhos contra banco de chave-valor local em contêiner.

Não está no escopo: registro em injeção de dependência e leitura de variáveis de ambiente (T6); a tabela declarada na nuvem (T7).

**Pré-condição de ambiente**

Esta tarefa exige contêiner local. Antes de qualquer edição, executar `docker info`. Se não retornar zero, **reportar no fluxo de erro padrão** que a infraestrutura de contêiner está ausente e **encerrar o turno sem editar nenhum arquivo**. Não escrever o campo de estado, não avaliar o próprio resultado: quem classifica a falha e decide sobre a contagem de tentativas é o gate. Implementar sem a prova de integração descaracterizaria a tarefa, então não há entrega parcial aqui.

**Materializar**

- `src/Fcg.Notifications.Fn/Idempotency/PowertoolsIdempotencyStore.cs` — literal do plano (§2.3). A marcação é **uma única gravação condicional**: monta o registro com estado de conclusão e expiração, chama a gravação, devolve verdadeiro; captura a exceção de item já existente e devolve falso. Não ler antes de gravar — a atomicidade do banco resolve a corrida.
- Acrescentar ao projeto de teste o pacote de contêineres, por `dotnet add tests/Fcg.Notifications.Fn.Tests/Fcg.Notifications.Fn.Tests.csproj package Testcontainers`, e anotar a versão resolvida nos fatos.
- `tests/Fcg.Notifications.Fn.Tests/Idempotencia/ContratoDeIdempotencia.cs` — classe abstrata com o conjunto de asserções do contrato da fronteira: primeira marcação de uma chave devolve verdadeiro; segunda marcação da mesma chave devolve falso; chaves distintas não interferem entre si.
- Duas derivações do mesmo contrato:
  - **unitária**, sobre um dublê da fronteira mantido em memória — fixa o contrato sem tocar a biblioteca, e o dublê fica disponível para os testes de orquestração de T6;
  - **de integração**, sobre a implementação real. Sobe contêiner com a imagem oficial de banco de chave-valor local, aponta o cliente concreto ao endereço do contêiner, cria a tabela com chave de partição `id` e atributo de expiração `expiration`, e constrói o armazenamento da biblioteca pelo construtor auxiliar público informando apenas nome da tabela e cliente — os nomes de atributo padrão da biblioteca já coincidem com os declarados.

**Ponto a confirmar nesta tarefa**

O tipo exato da exceção lançada quando a condição de gravação falha. O nome usado no plano é o candidato mais provável; confirmar contra o pacote e, se for outro, ajustar a captura em uma linha. O teste de integração é o que trava o comportamento nos dois caminhos.

**Registrar nos fatos**

- O tipo exato da exceção de falha de condição — fecha uma das lacunas abertas.
- A versão resolvida do pacote de contêineres e o identificador da imagem usada.
- Confirmação de que os nomes de atributo padrão funcionaram sem informar nomes ao construtor.
- Qualquer particularidade do banco local que afete a leitura do resultado, por exemplo expiração não ser aplicada localmente.

Pronto quando:
- [ ] `docker info` retorna zero
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde
- [ ] `dotnet test --filter "FullyQualifiedName~Idempotencia"` executa as duas derivações do contrato, todas verdes
- [ ] a derivação de integração exercita a implementação real contra o contêiner: primeira marcação verdadeira, repetição falsa
- [ ] o tipo real da exceção de falha de condição está anotado nos fatos

---

## T6 — Testes locais completos e composição
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T3, T4, T5

Escopo: a função passa a ser ativável pelo runtime e a suíte local fica completa. Composição das dependências, provedor de log estruturado, teste de contrato dos eventos e testes de orquestração do lote.

Não está no escopo: qualquer prova que exija nuvem ou broker; o fechamento do teste de contrato com valor monetário.

**Materializar**

- `src/Fcg.Notifications.Fn/Startup.cs` — raiz de composição. Coleção de serviços com os três handlers, o roteador, e a fronteira de idempotência ligada à implementação real por uma única linha, conforme o plano (§2.6). A construção do armazenamento da biblioteca fica isolada em auxiliar. Nome da tabela e janela de deduplicação vêm das variáveis de ambiente declaradas na infraestrutura; a janela cai para vinte e quatro horas se a variável estiver ausente.
- Construtor sem parâmetros em `Function`, delegando ao construtor primário a partir de um provedor estático montado uma vez por instância. É exigência da tripla de handler: o runtime ativa o tipo sem argumentos. O construtor primário permanece, e é por ele que os testes injetam dublês.
- Log estruturado: a biblioteca de utilidades entra como **provedor** da interface de log padrão, pela extensão de construtor de log que ela oferece. Os handlers herdados não são tocados. Os campos de identificação e correlação são injetados pelo escopo dentro do laço, já materializado em T3.
  - **Contingência, e apenas se o pacote não expuser provedor da interface padrão:** materializar um provedor curto e selado que serializa cada registro como um objeto JSON por linha na saída padrão, incluindo os campos de escopo. A condição é objetiva — a extensão existir ou não no pacote. Registrar nos fatos qual caminho valeu.
- `tests/Fcg.Notifications.Fn.Tests/ContratoDeEventosTests.cs` — literal do plano (§8.5). O teste de criação de usuário roda sobre a amostra real. O teste de pagamento com valor monetário **nasce ignorado**, com motivo técnico no atributo, do tipo "aguarda amostra de pagamento capturada do ambiente real". O motivo não cita documento, seção nem identificador de tarefa.
- `tests/Fcg.Notifications.Fn.Tests/FunctionTests.cs` — orquestração do lote, sobre o método interno, com dublê da fronteira de idempotência e roteador real:
  - lote da amostra real produz o efeito de boas-vindas uma vez;
  - mensagem cuja marcação devolve falso não produz efeito e o laço segue;
  - envelope sem identificador de mensagem é tratado como falha definitiva, registrada e absorvida;
  - falha temporária lançada pelo roteador é relançada pelo orquestrador;
  - falha definitiva é absorvida e as mensagens seguintes do lote continuam sendo processadas;
  - o registro emitido carrega os campos de identificação e correlação no escopo.
- `tests/Fcg.Notifications.Fn.Tests/AtivacaoTests.cs` — ativa o tipo da função sem argumentos, com as variáveis de ambiente definidas no próprio teste, e afirma que a construção conclui sem alcançar rede. Prova o contrato de ativação exigido pela tripla de handler antes que a nuvem o cobre.

**Registrar nos fatos**

- Qual caminho de log valeu: extensão do pacote ou provedor próprio.
- Os nomes exatos das variáveis de ambiente lidas pela composição, para amarrar com a infraestrutura declarada.

Pronto quando:
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde
- [ ] `dotnet test` reporta zero falhas e **exatamente um** teste ignorado, o de valor monetário
- [ ] `dotnet test --filter "FullyQualifiedName~FunctionTests"` verde, cobrindo os seis casos listados
- [ ] `dotnet test --filter "FullyQualifiedName~AtivacaoTests"` verde
- [ ] os nomes de variável de ambiente lidos pela composição coincidem com os declarados no bloco de ambiente da infraestrutura

---

## T7 — Infraestrutura declarada
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T3

Escopo: os nove arquivos de infraestrutura escritos e validados localmente, sem aplicar nada.

Não está no escopo: aplicar, inicializar broker, criar filas, medir. Tudo isso é T9.

**Sobre a dependência declarada**

Runtime, tripla de handler e versões já são fato, então o **conteúdo** destes arquivos não depende de nenhuma tarefa de código e poderia ser escrito a qualquer momento. A dependência existe pela **verificação**: as asserções conferem a tripla de handler contra o assembly, o tipo e o método reais, e exigem a suíte verde. T3 é o menor conjunto que satisfaz as duas coisas — traz o tipo da função e, por transitividade, os projetos.

**Pré-condição de ambiente**

Exige alcance ao registro de provedores para inicializar sem estado remoto. Antes de qualquer edição, sondar: criar um diretório temporário fora da árvore do repositório, com um único arquivo contendo apenas o bloco de provedores exigidos na faixa de versão em uso, e executar `terraform init -backend=false` dentro dele. O diretório de infraestrutura do repositório ainda está vazio neste momento e não serve de sonda. Se a sonda não alcançar o registro, **reportar no fluxo de erro padrão** que a infraestrutura de rede para o registro de provedores está ausente e **encerrar o turno sem editar nenhum arquivo**. Não escrever o campo de estado, não avaliar o próprio resultado: a classificação da falha e a contagem de tentativas são do gate. Não entregar os arquivos apenas com a verificação de formatação — validação parcial dá a falsa impressão de infraestrutura conferida.

**Materializar**

Os nove arquivos, literais do plano: `versions.tf` (§4.1), `variables.tf` (§4.2), `dynamodb.tf` (§4.3), `secrets.tf` (§4.4), `iam.tf` (§4.5), `logs.tf` (§4.6), `lambda.tf` (§4.7), `esm.tf` (§4.8), `outputs.tf` (§4.9).

**Pendências contidas — entram como valor padrão no arquivo, nunca como pergunta**

Cada uma leva comentário técnico dizendo que é ponto de ajuste na primeira aplicação. O comentário diz a razão técnica, jamais a procedência.

| Pendência | Valor padrão que entra | Onde |
|---|---|---|
| ações de rede da política | as seis ações de interface de rede do plano, com recurso irrestrito | `iam.tf` |
| se a função entra na rede privada | **não entra** — nenhum bloco de rede é declarado; quem alcança o broker é o serviço de integração | `lambda.tf` |
| memória | 128, variável com valor padrão | `variables.tf` |
| tamanho do lote | 10 nos dois mapeamentos | `esm.tf` |
| domínio virtual das filas | padrão — **nenhum** bloco extra de acesso nos mapeamentos | `esm.tf` |

**Registrar nos fatos**

- Apenas se a validação recusar algum argumento, com a mensagem literal.

Pronto quando:
- [ ] `terraform fmt -check -recursive terraform/` retorna zero
- [ ] `terraform -chdir=terraform init -backend=false` conclui
- [ ] `terraform -chdir=terraform validate` aceita, inclusive o identificador de runtime
- [ ] `grep -c 'source_access_configuration' terraform/esm.tf` retorna 2
- [ ] `grep -c 'vpc_config' terraform/lambda.tf` retorna 0
- [ ] a tripla de handler declarada coincide, caractere a caractere, com nome de assembly, tipo e método existentes no código
- [ ] `dotnet build`, `dotnet format style --verify-no-changes` e `dotnet test` seguem verdes

---

## T8 — Automação de integração
Fila: loop
Estado: concluída
Tentativas: 0
Depende de: T6

Escopo: a automação valida a cada envio, sem nenhuma credencial de nuvem no repositório, e o gancho local passa a barrar vazamento estrutural.

Não está no escopo: publicação automática de artefato. A publicação é manual por disciplina de custo, e isso é decisão fechada.

**Materializar**

- `.github/workflows/ci.yml` — literal do plano (§7.3): um trabalho, permissão de leitura de pacotes, autenticação na fonte de pacotes com o token do próprio ambiente, restaurar, compilar, verificar estilo, executar testes, verificar formatação da infraestrutura.
- Gancho local de pré-commit, **não versionado**, que recusa o commit quando um caminho preparado tem nome que denuncia a camada de planejamento, e quando o conteúdo preparado casa com os identificadores seguros: padrão de hipótese com prefixo, decisão numerada com prefixo, categoria numerada de teste, referência a spike numerado, e símbolo de seção seguido de número. As palavras plano, especificação, tarefa e portão **não** entram na expressão, por ruído.

**Decisão fechada — o passo de testes e o contêiner**

Se o ambiente da automação não oferecer contêiner, o passo de testes exclui a derivação de integração da deduplicação por filtro de categoria, e a derivação unitária do mesmo contrato continua rodando. A prova real da deduplicação já aconteceu na fila, em T5, e está registrada nos fatos.

**Registrar nos fatos**

- Se o passo de testes precisou de filtro por ausência de contêiner, qual filtro.

Pronto quando:
- [ ] `python3 -c "import yaml,sys; yaml.safe_load(open('.github/workflows/ci.yml'))"` conclui sem erro
- [ ] `grep -c 'dotnet format style --verify-no-changes' .github/workflows/ci.yml` retorna 1
- [ ] `grep -c 'terraform fmt -check' .github/workflows/ci.yml` retorna 1
- [ ] `grep -Ei 'aws_access_key|aws_secret|AWS_REGION|role-to-assume' .github/workflows/ci.yml` não retorna nada
- [ ] o gancho, executado com um caminho de teste de nome proibido, retorna código diferente de zero
- [ ] `dotnet build`, `dotnet format style --verify-no-changes` e `dotnet test` verdes

---

## T9 — Sessão de aplicação na nuvem
Fila: manual
Estado: concluída
Tentativas: 0
Depende de: T7, T8

**Por que manual:** nenhum critério aqui é verificável por comando local. Exige credencial de nuvem, inicialização de broker de cerca de doze minutos, criação de filas por máquina dentro da rede privada, e leitura de mensagem de erro real para fechar o conjunto de ações de rede. Uma tarefa de fila jamais depende desta.

Escopo: executar as fases 1 a 6 da sequência do plano (§5), na ordem, com o procedimento de diagnóstico do plano (§5.5) e a regra de parada de noventa minutos na fase de infraestrutura (§5.10). Capturar, na prova ponta a ponta, o payload de pagamento com valor monetário — é o insumo de T10.

Não está no escopo: alterar código para contornar problema de ambiente antes de ler a mensagem literal do erro.

Critérios de conclusão, na ordem do plano:
- os dois mapeamentos em estado habilitado;
- a função responde a invocação de teste sem erro de inicialização;
- a fila recebe, esvazia e apresenta consumidor ativo;
- o registro aparece no grupo de logs com o texto do efeito e os campos de identificação e correlação;
- os dois ramos de pagamento provados, aprovado e recusado;
- tempo de inicialização, deduplicação real e comportamento em falha medidos, nesta ordem, com os dois casos de falha por último.

**Registrar nos fatos**

- As ações de rede efetivamente exigidas pela política — fecha a lacuna, citando a ação, nunca a procedência.
- Se a função precisou entrar na rede privada.
- Tamanho do pacote e tempo de inicialização medidos — fecha a lacuna.
- Resultado da comparação entre relançar e absorver, que confirma ou inverte o padrão conservador da classificação de erros.
- Decisão explícita sobre manter ou destruir o broker ao encerrar.
- O caminho do payload de pagamento capturado.

---

## T10 — Fechamento do teste de contrato com valor monetário
Fila: manual
Estado: pendente
Tentativas: 0
Depende de: T9

**Por que manual:** o insumo é um payload que só existe depois da prova ponta a ponta. Nenhum comando local o produz, e sintetizá-lo não prova nada sobre o produtor real — é exatamente a junta que o teste existe para vigiar.

Escopo: incorporar o payload de pagamento capturado à amostra de teste, remover o atributo de ignorado do teste de contrato monetário, e deixar a suíte completa verde sem teste ignorado.

Não está no escopo: alterar a asserção de valor monetário para acomodar o dado capturado. Se o valor chegar zerado, o defeito é de conversão e o teste está cumprindo seu papel — corrigir a leitura, não a asserção.

Pronto quando:
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde
- [ ] `dotnet test` reporta zero testes ignorados
- [ ] o teste de contrato de pagamento roda sobre payload capturado do ambiente real, não sintetizado, e afirma valor monetário maior que zero

---

## T11 — Marcação de idempotência em duas fases
Fila: manual
Estado: pendente
Tentativas: 0
Depende de: T6

**Por que manual:** a mudança altera o comportamento da fronteira de deduplicação sob falha, e a prova completa exige observar a reentrega real do broker — insumo que só a sessão de nuvem produz. A parte local é verificável e deve ser feita por inteiro; o que não é verificável localmente está isolado no último critério.

**O defeito**

`PowertoolsIdempotencyStore.TryMarkAsync` monta o registro com `status: DataRecord.DataRecordStatus.COMPLETED` e `inProgressExpiryTimestamp: null`, em gravação única. O orquestrador chama essa marcação **antes** de `dispatcher.DispatchAsync`. A marca de conclusão passa a existir antes de haver conclusão.

Consequência no caminho de falha temporária, e apenas nele:

1. a marcação grava conclusão e devolve verdadeiro;
2. o despacho falha com exceção classificada como temporária;
3. o orquestrador relança, deliberadamente, para que o broker reentregue;
4. na reentrega, a marcação encontra o registro da etapa 1 e devolve falso;
5. o orquestrador registra "já processada anteriormente" e segue para a próxima mensagem.

Na etapa 5 a mensagem nunca foi despachada. O relançamento existe justamente para viabilizar a reentrega, e a marcação prematura a anula — os dois mecanismos trabalham em sentidos opostos.

**O que não é o defeito**

Descartar reentrega de mensagem **efetivamente processada** é o comportamento correto e deve permanecer intacto. Esta tarefa não afrouxa a deduplicação: ela distingue "concluída" de "iniciada e não concluída", que hoje são o mesmo registro. Quem já foi despachada com sucesso continua sendo descartada na reentrega.

**Materializar**

- Segunda operação na fronteira `IIdempotencyStore`, para promover uma chave a concluída. A marcação inicial passa a gravar estado em andamento com prazo de expiração próprio; a promoção a conclusão acontece depois do despacho bem-sucedido.
- `PowertoolsIdempotencyStore`: a gravação inicial usa `DataRecordStatus.INPROGRESS` com `inProgressExpiryTimestamp` preenchido. A promoção regrava a mesma chave como `COMPLETED`. A expiração em andamento deve ser menor que o tempo máximo de execução da função, para que registro órfão de execução interrompida não bloqueie a chave até o fim da janela de deduplicação.
- `Function.ProcessarLoteAsync`: chamar a promoção logo após `dispatcher.DispatchAsync` retornar, dentro da mesma região protegida. Uma falha na promoção não pode ser tratada como falha do despacho já realizado — decidir e comentar a razão técnica.
- Ajustar o dublê em memória da fronteira, usado pelas derivações unitárias, para acompanhar as duas fases.

**Decisão em aberto, a fechar na execução**

Qual o comportamento na reentrega que encontra registro em andamento **não expirado** — o caso de duas entregas concorrentes da mesma mensagem. Descartar arrisca perder a mensagem se a execução concorrente falhar; relançar para nova entrega arrisca laço de reentrega. A biblioteca já expressa essa situação por exceção própria; verificar qual é e decidir com a razão técnica no comentário.

**Registrar nos fatos**

- O nome exato da exceção de item em andamento, e a decisão tomada para o caso não expirado.
- O valor escolhido para a expiração em andamento e sua relação com o tempo máximo de execução declarado na infraestrutura.

Pronto quando:
- [ ] `dotnet build` verde
- [ ] `dotnet format style --verify-no-changes` sem alteração
- [ ] `dotnet test` verde
- [ ] `ContratoDeIdempotencia` ganha asserção: chave marcada e **não** promovida pode ser marcada de novo após a expiração em andamento; chave marcada e promovida não pode, e as duas derivações passam
- [ ] `dotnet test --filter "FullyQualifiedName~Idempotencia"` verde, incluindo a derivação de integração contra contêiner
- [ ] `FunctionTests` ganha caso: roteador que lança falha temporária na primeira entrega e conclui na segunda produz o efeito de negócio **uma vez**, e o efeito não é suprimido pela marcação da primeira tentativa
- [ ] o caso já coberto continua verde: mensagem cuja marcação devolve falso por conclusão anterior não produz efeito
- [ ] na sessão de nuvem, uma falha temporária real seguida de reentrega do broker resulta em efeito de negócio observado no grupo de logs — único critério não verificável localmente

---

## T12 — Fixação da fonte do pacote de contratos
Fila: manual
Estado: concluída
Tentativas: 0
Depende de: —

**Por que manual:** é configuração de restore, sem efeito no comportamento do código. Não tem asserção de negócio a provar e não pertence à sequência do laço.

**O problema**

`nuget.config` declarava duas fontes sem `packageSourceMapping`. Sem mapeamento, o restore consulta todas as fontes para todos os pacotes, inclusive os de identificador privado. O identificador `Fcg.Contracts` **já está publicado no feed público** — versão 1.0.0, `net8.0`, autor `Grupo 17 - FIAP Pos-Tech`, sem relação com este projeto. O pacote deste sistema é a 1.1.0, `net10.0`, publicada apenas no feed privado.

Hoje não há ambiguidade, porque as versões não coincidem: o feed público não tem a 1.1.0, então só uma fonte responde. A exposição está no dia em que o identificador ganhar a versão 1.1.0 no feed público — aí duas fontes servem identificador e versão idênticos, e a escolha entre elas passa a depender de qual responde primeiro.

**O que foi feito**

Bloco `packageSourceMapping` em `nuget.config`, fixando `Fcg.Contracts` na fonte privada por nome exato, e todo o resto na fonte pública. Padrão exato em vez de prefixo, por ser mais restrito e explícito. Comentário registra a razão técnica, sem citar procedência.

Nenhuma mudança de comportamento: o restore resolve exatamente os mesmos pacotes de antes.

**Fica de fora, deliberadamente**

Arquivo de trava de dependências com restauração em modo travado. Cobriria também as dependências transitivas, mas exige regenerar e versionar a trava a cada mudança de versão — atrito recorrente desproporcional ao risco. Decisão revisível se a árvore de dependências crescer.

**Pendência fora deste repositório**

Os demais serviços do sistema — `fcg-catalog`, `fcg-identity`, `fcg-payments`, `fcg-notifications` — referenciam `Fcg.Contracts` 1.1.0 com o mesmo `nuget.config` sem mapeamento, e permanecem expostos ao mesmo cenário. Cada um precisa da correção equivalente no seu próprio repositório.

Pronto quando:
- [x] `dotnet restore --force --no-cache` conclui verde, resolvendo os dois projetos
- [x] `nuget.config` contém `packageSourceMapping` com `Fcg.Contracts` mapeado apenas para a fonte privada
- [x] `dotnet build` verde
- [x] `dotnet format style --verify-no-changes` sem alteração
- [x] `dotnet test` verde
