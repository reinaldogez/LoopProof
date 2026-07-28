# repo-facts

Fatos do repositório que uma tarefa erraria sem saber. Precedência: quando este arquivo e o plano discordarem, **este arquivo vence** — ele reflete o estado real verificado.

Cada tarefa, ao concluir, acrescenta aqui apenas o que a próxima tarefa erraria sem saber: fato do repositório custoso de redescobrir, desvio do que o plano previa, restrição externa encontrada, ou dívida deixada para uma tarefa nomeada. Não é diário. Cite o fato técnico, nunca a procedência.

---

## Ambiente

- Plataforma alvo: net10.0. SDK 10.0.201 disponível.
- Terraform 1.15.8. Provedor de nuvem na faixa 6.x aceita o identificador de runtime da plataforma; validado por validação independente.
- A credencial do feed de pacotes privado já está configurada no nível de usuário da máquina. O restore do pacote de contratos funciona sem configuração adicional no repositório.
- **O interpretador de Python responde por `python`, nunca por `python3`.** A versão é 3.13.14 e
  o módulo de YAML está presente em 6.0.3, então nada falta instalado. O nome `python3` casa com
  um atalho de loja do sistema operacional que imprime aviso e sai com código diferente de zero:
  um comando escrito com esse nome falha por nome, não por ausência de dependência, e instalar
  qualquer coisa em resposta é desperdício. `node` não está disponível, e o interpretador de
  linha de comando do sistema não tem módulo de YAML — a leitura de YAML é por `python`.

## Versões de pacote resolvidas

Usar exatamente estas no arquivo de projeto:

- Amazon.Lambda.Core 3.2.0
- Amazon.Lambda.RuntimeSupport 2.1.2
- Amazon.Lambda.Serialization.SystemTextJson 3.0.0
- AWS.Lambda.Powertools.Idempotency 3.2.2
- AWS.Lambda.Powertools.Logging 3.2.2
- AWSSDK.DynamoDBv2 4.0.102
- MassTransit 8.5.10 (pacote completo, não apenas as abstrações; traz as abstrações como dependência transitiva)
- Fcg.Contracts 1.1.0

Todas as oito resolveram no restore exatamente nessas versões, sem substituição.

Log e injeção de dependência **vêm por dependência transitiva** e não precisam ser
referenciados: `Microsoft.Extensions.Logging.Abstractions` 10.0.0,
`Microsoft.Extensions.DependencyInjection.Abstractions` 10.0.0 e
`Microsoft.Extensions.DependencyInjection` 8.0.1. Note a assimetria de versão: a
implementação da coleção de serviços entra em 8.0.1 enquanto as abstrações entram em
10.0.0. A composição funciona assim; se precisar alinhar, é referência explícita nova,
não ajuste de versão transitiva.

`dotnet list package` reporta **nove** referências de primeiro nível, não oito:
o formatador é referência de primeiro nível declarada no arquivo de propriedades
compartilhado e aparece na listagem de cada projeto. As oito da lista acima estão
presentes nas versões exatas; a nona é o formatador em 1.2.6.

## Serialização e envelope

- O pacote de mensageria expõe um tipo público de envelope de mensagem e um serializador com opções públicas estáticas. Usar essas opções para desserializar o envelope e o corpo.
- Valores decimais trafegam como texto no corpo serializado. Desserializar com opções próprias, sem essas opções, lê valor monetário errado ou lança exceção. Por isso o pacote completo de mensageria é referenciado, não apenas as abstrações.
- O corpo de cada mensagem, após decodificar o envelope, é um elemento JSON. A conversão para o tipo do contrato usa as mesmas opções do serializador da mensageria.
- **Confirmado por teste sobre o payload real:** desserializar a interface de envelope com as
  opções do serializador da mensageria funciona, e o corpo sai como `JsonElement` — não como
  dicionário nem como o tipo do contrato. A fábrica de conversores dessas opções é o que mapeia
  a interface para a implementação concreta; sem elas a desserialização direta na interface
  falha.
- **As opções do serializador da mensageria não registram conversor de enumeração para texto.**
  Verificado por varredura do assembly: nenhuma referência a conversor de enumeração como
  texto. Consequência: o campo de estado de pagamento trafega como **número** no corpo, e um
  documento montado à mão com o nome do membro em texto não desserializa. Escrever o valor
  inteiro do membro cobre os dois casos, porque a leitura numérica vale com ou sem conversor.
- **Campos do evento de pagamento, conferidos contra o assembly de contratos:** `eventVersion`,
  `occurredAt`, `paymentId`, `orderId`, `userEmail`, `userName`, `gameId`, `gameName`, `price`,
  `status`, `rejectionReason`. O campo monetário chama-se **`price`**, é `decimal`, e a leitura
  pelas opções da mensageria aceita o valor escrito como texto — exercitado com `"199.90"`.
  O evento de criação de usuário tem `eventVersion`, `occurredAt`, `userId`, `name`, `email`.
- A desserialização do envelope **tolera documento parcial**: um envelope com apenas
  identificador de mensagem, identificador de conversa, endereços de origem e destino, tipo de
  mensagem, corpo e horário de envio decodifica sem erro. Os demais campos ficam nulos.
- A decodificação de base64 **ignora espaço em branco**. Consequência para teste negativo: um
  literal como `"conteudo invalido"` é base64 válido, decodifica, e a falha só aparece adiante
  como erro de JSON. Para exercitar a recusa na porta de entrada, o literal precisa de caractere
  fora do alfabeto de base64.

## Forma do gatilho

- O parâmetro de entrada da função é um elemento JSON bruto, desserializado pelo serializador padrão da plataforma declarado no assembly.
- A raiz do gatilho traz as mensagens agrupadas por fila, num campo cujo valor é um mapa de fila para lista de mensagens. A função sempre itera, mesmo com lote de tamanho um, porque o contrato é de lista.
- A chave de cada grupo é o nome da fila seguido do domínio virtual, separados por dois-pontos duplos.
- Cada mensagem carrega propriedades básicas e um campo de dado. O campo de dado é o envelope completo codificado em base64.
- O envelope decodificado tem os campos: identificador de mensagem, identificador de requisição, identificador de correlação, identificador de conversa, identificador de iniciador, endereços de origem, destino, resposta e falha, tipo de mensagem, mensagem, expiração, horário de envio, cabeçalhos e host.
- O tipo de mensagem é uma lista de identificadores qualificados no formato de urna. Casar pelo sufixo do nome do evento.
- Os cabeçalhos do protocolo de mensageria chegam como arrays de bytes; decodificar apenas se precisar de rastreamento.
- **Nomes de campo conferidos contra a amostra, sem divergência:** o agrupamento por fila é
  `rmqMessagesByQueue`, o corpo codificado é `data`, e a raiz ainda traz `eventSourceArn` e
  `eventSource` — os dois ignorados pela extração, que só precisa do agrupamento.
- A amostra do gatilho vive versionada em `tests/Fcg.Notifications.Fn.Tests/Fixtures/payload-esm-real.json`,
  cópia byte-idêntica da captura feita no reconhecimento, guardada fora deste repositório em
  `Documents/fcg-spike1/payload-capturado.json`. O mesmo diretório guarda o envelope já
  decodificado, útil para conferir campo sem decodificar à mão. A amostra contém **uma única
  mensagem, de criação de usuário** — nenhum evento de pagamento.

## Broker e filas

- As filas nascem no domínio virtual padrão. Nenhum bloco de domínio virtual é necessário nos mapeamentos de origem de evento.
- A chave de fila observada confirma o domínio padrão.

## Biblioteca de idempotência

- O armazenamento sobre o banco de chave-valor é utilizável diretamente, sem o modelo baseado em atributo e sem etapa de configuração. Verificado por execução.
- A gravação de registro é uma escrita condicional atômica: grava apenas se não houver registro válido para a chave, e sinaliza por exceção quando já existe. Não é necessário ler antes de gravar; a atomicidade resolve corrida entre invocações.
- O construtor auxiliar do armazenamento aceita o cliente concreto do banco, não a interface do cliente. Consequência: teste unitário substitui a fronteira de aplicação por dublê; teste de integração aponta o cliente concreto para um banco local em contêiner e exercita o armazenamento real.
- **O construtor do armazenamento é interno; não existe construtor público.** A única via de
  construção é o construtor auxiliar, com `WithTableName` e `WithDynamoDBClient` antes de
  `Build()`. Sem informar o cliente, `Build()` lança `ArgumentNullException` ao tentar montar
  um cliente próprio. Verificado por reflexão sobre o assembly e por execução.
- Os nomes de atributo padrão da biblioteca são: chave de identificador e atributo de expiração. Os demais atributos que ela grava são livres de esquema. A tabela declara apenas a chave e o atributo de expiração; o construtor usa os padrões, informando só nome da tabela e cliente.
- **Padrões conferidos por reflexão:** chave `id`, expiração `expiration`, estado `status`,
  dado `data`, validação `validation`, expiração em curso `in_progress_expiration`, e um
  prefixo estático `idempotency#`. Confirmado por execução que informar apenas nome da tabela
  e cliente basta: a tabela criada com partição `id` e expiração `expiration` funciona sem
  passar nenhum nome de atributo ao construtor auxiliar.
- **O item gravado traz exatamente três atributos:** `id`, `status` e `expiration`. A chave sai
  crua, **sem** o prefixo estático — ele só entra quando há chave de ordenação configurada.
  Os atributos de dado e validação não são gravados quando o registro os traz vazios.
- **O tipo da exceção de falha de condição é
  `AWS.Lambda.Powertools.Idempotency.Exceptions.IdempotencyItemAlreadyExistsException`**, com
  `Amazon.DynamoDBv2.Model.ConditionalCheckFailedException` como exceção interna e a mensagem
  `Failed to put record for already existing idempotency key: <chave>`. Confirmado por
  execução contra banco local: a segunda gravação da mesma chave lança esse tipo. É o que a
  marcação captura para devolver falso.
- **Particularidade do banco local:** a declaração de expiração é aceita e devolvida
  confirmada. A remoção física por expiração não foi exercitada, e nenhuma asserção depende
  dela — o contrato de deduplicação é decidido pela gravação condicional, não pela varredura
  de expiração.
- Sem fricção com a plataforma. O pacote traz binário específico para ela.

- O dublê em memória da fronteira vive em
  `tests/Fcg.Notifications.Fn.Tests/Idempotencia/IdempotencyStoreEmMemoria.cs`, é interno, e o
  construtor aceita chaves já marcadas — é assim que um teste de orquestração obtém marcação
  que devolve falso, sem criar outro dublê.
- O filtro `FullyQualifiedName~Idempotencia` casa **sete** testes, não seis: além das duas
  derivações do contrato, casa o teste de fumaça, cujo nome de método contém a palavra. As seis
  do contrato estão todas em `Fcg.Notifications.Fn.Tests.Idempotencia`.

## Contêineres em teste

- Testcontainers resolveu em **4.13.0**. Imagem usada pela derivação de integração da
  deduplicação: `amazon/dynamodb-local:latest`, cujo comando padrão já sobe em memória na
  porta 8000 — nenhuma sobrescrita de comando é necessária.
- **A API de espera mudou em relação à faixa anterior do pacote.** `UntilPortIsAvailable` não
  existe mais; as substitutas são `UntilInternalTcpPortIsAvailable` e
  `UntilExternalTcpPortIsAvailable`. A interface de espera vive em
  `DotNet.Testcontainers.Configurations`, não em `DotNet.Testcontainers.Builders`, então são
  necessárias as duas diretivas de uso. O construtor sem parâmetros de `ContainerBuilder` está
  marcado obsoleto e emite aviso: usar a sobrecarga que recebe a imagem.
- A sondagem da porta interna não serve para essa imagem, que não traz ferramenta de shell;
  a espera é pela porta publicada no host.

## Herança do serviço antecessor

- Três handlers de negócio e três comandos correspondentes são herdados verbatim, mudando apenas a linha de espaço de nomes. O efeito de cada handler é registrar em log, não enviar mensagem real.
- **A separação de espaços de nomes custou uma diretiva global.** No antecessor, comando e
  handler dividiam o mesmo espaço de nomes por funcionalidade, então nenhum handler tem
  diretiva de uso para o comando que recebe. Com os comandos em espaço irmão, o corpo
  byte-idêntico não compila sozinho. A reconciliação é `src/Fcg.Notifications.Fn/GlobalUsings.cs`,
  com `global using Fcg.Notifications.Fn.Commands;` — arquivo a mais em relação ao layout
  previsto, e o único jeito de manter o corpo dos seis intacto. Consequência: dentro do
  projeto de produção, `using Fcg.Notifications.Fn.Commands;` já vale sem ser escrito. Manter
  a diretiva explícita onde os literais a trazem não reprova nada.
- A assinatura de cada handler é `Task HandleAsync(<Comando>, CancellationToken)`, o construtor
  é primário recebendo `ILogger<T>`, e as três mensagens começam com o prefixo `[EMAIL] `.
  Os comandos são records posicionais: boas-vindas com e-mail e nome; confirmação com e-mail,
  nome, nome do jogo e identificador de pedido; recusa com esses quatro mais o motivo.
- O mapeamento de evento para handler: criação de usuário vai para boas-vindas; pagamento aprovado vai para confirmação; pagamento recusado vai para recusa; outro estado de pagamento lança exceção.
- A abstração de deduplicação do antecessor é preservada como fronteira de aplicação.

## Composição e log

- **O caminho principal de log valeu; a contingência não foi necessária.** O pacote de log das
  utilidades expõe `AddPowertoolsLogger` como extensão de `ILoggingBuilder`, em
  `AWS.Lambda.Powertools.Logging.PowertoolsLoggingBuilderExtensions`, com sobrecarga sem
  argumentos e outra que recebe configuração. Entra como provedor da interface padrão, os
  handlers herdados não são tocados, e nenhum provedor próprio foi escrito.
- **Variáveis de ambiente lidas pela composição: `IDEMPOTENCY_TABLE_NAME` e
  `IDEMPOTENCY_TTL_HOURS`.** A primeira é obrigatória — sem ela a composição lança, porque
  seguir sem tabela significaria seguir sem deduplicar. A segunda é opcional e cai para vinte e
  quatro horas quando ausente ou ilegível. `POWERTOOLS_SERVICE_NAME`, também declarada no bloco
  de ambiente, é lida pela própria biblioteca de log e não aparece em código deste lado.
- O provedor é estático e preguiçoso em `Function`, e o construtor sem parâmetros resolve por
  ele. Consequência para teste: a composição real é construída **uma vez por processo**, na
  primeira ativação sem argumentos. Um segundo teste de ativação no mesmo processo mediria o
  provedor já em cache, não a composição — por isso a ativação é provada por um único teste.
- O teste de ativação define `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` e
  `AWS_EC2_METADATA_DISABLED` além das duas da composição, e restaura os valores anteriores ao
  final. Sem credencial e região no ambiente, o cliente do banco tenta o serviço de metadados da
  instância e a ativação deixa de ser local. Elas são globais ao processo: outro teste que passe
  a depender dessas variáveis precisa contar com isso.

## Campos dos contratos, conferidos por reflexão

- **O campo monetário do evento de pagamento chama-se `Price`, não `Amount`.** O literal de teste
  do plano usa `evt.Amount`, que não existe e não compila. O tipo é `decimal`.
- `PaymentProcessedEvent` traz também **`UserId`**, ausente da lista de campos registrada antes.
  Os demais conferem.
- **`PaymentStatus` tem exatamente dois membros: `Approved` = 1 e `Rejected` = 2.** Não há membro
  de valor zero. Consequência: o ramo padrão do desvio por estado de pagamento só é alcançável
  com um valor fora do intervalo, não com o valor padrão do tipo.

## Build, estilo e verificação

- **A regra de `var` do `.editorconfig` reprova código com tipo explícito onde o tipo é
  aparente no lado direito.** A configuração é `csharp_style_var_for_built_in_types = false`,
  `csharp_style_var_when_type_is_apparent = true`, `csharp_style_var_elsewhere = false`, com
  IDE0007 e IDE0008 em severidade de aviso. Consequência prática: `var x = Assembly.Load(...)`
  e `var x = new Tipo(...)` são obrigatórios, enquanto `Tipo? x = obj.Metodo(...)` e
  `Tipo x = new(...)` — construção com tipo alvo — exigem o tipo explícito. Trechos de código
  transcritos de fonte externa com tipo explícito em posição aparente reprovam o portão de
  estilo. A correção é escrever `var` nessa posição; rebaixar a severidade é proibido.
- **Fronteira exata de "tipo aparente", medida contra o analisador:** são aparentes a criação de
  objeto que nomeia o tipo e a invocação cujo nome traz o tipo, como `Guid.NewGuid()` — as duas
  exigem `var`. **Não** é aparente o acesso a propriedade estática: `var agora = DateTimeOffset.UtcNow`
  é acusado por IDE0008 e exige o tipo explícito. Também não é aparente a invocação de método
  próprio cujo nome não nomeia o tipo devolvido, ainda que devolva `string`. Medido no build,
  que aponta IDE0008 na linha exata.
- O portão de estilo é o que reprova: o build fica verde com violação de IDE0007 e só
  `dotnet format style --verify-no-changes` acusa. Verificado na prática.
- **Os literais de teste do plano trazem tipo explícito em posição aparente e reprovam o
  portão como estão.** Já confirmado em `Guid pedidoId = Guid.NewGuid();`, que aparece duas
  vezes nos literais de teste. A correção é `var` na cópia; o restante do literal fica
  intacto. Esperar o mesmo nos literais ainda não materializados.
- **IDE0022 reprova método cujo corpo é uma única instrução escrito com bloco.** A configuração
  é `csharp_style_expression_bodied_methods = when_on_single_line`, e vale igualmente no projeto
  de teste: três métodos de teste de uma instrução cada foram acusados. A correção é corpo de
  expressão com `=>`; o formatador aceita a quebra de linha depois da seta e não reverte. Um
  literal de teste copiado com bloco de instrução única reprova o portão como está — mesma classe
  de ajuste do `var` em posição aparente.
- **Corpo vazio de membro e o formatador entram em conflito insolúvel quando a declaração ocupa
  mais de uma linha.** `csharp_new_line_before_open_brace = all` faz IDE0055 exigir a chave em
  linha própria; o formatador colapsa corpo vazio para `) { }` na mesma linha e desfaz a
  correção a cada build. O portão de estilo então nunca fecha. O que resolve é a declaração
  caber em uma linha, porque `csharp_preserve_single_line_blocks = true` preserva bloco já
  escrito assim. Materializado no construtor sem parâmetros da função: com o inicializador
  `: this(...)` cabendo em uma linha dentro da largura do formatador, os dois concordam; com o
  inicializador quebrado em várias linhas, não há forma que passe. Encurtar o nome do auxiliar
  de resolução foi o que fez caber. Não gastar turno tentando conciliar as duas ferramentas por
  outro caminho.
- **IDE1006 exige prefixo `s_` e caixa camelo em campo estático privado**, por regra de nomeação
  declarada no `.editorconfig`. Ela **não** aparece no build: só o portão de estilo acusa, e
  acusa como violação de nomeação e não de formatação. Vale igualmente no projeto de teste.
- **IDE0005 está declarado no `.editorconfig` em severidade de aviso mas é inerte:** nem o
  build nem o portão de estilo acusam diretiva de uso não utilizada. Sondado com uma diretiva
  claramente sem uso e com outra redundante em relação à diretiva global — nenhuma das duas
  produziu aviso ou alteração. Não contar com ele para limpar diretiva morta, e não gastar
  turno tentando fazê-lo disparar.
- O formatador reflui chamada longa em múltiplas linhas ao gravar o arquivo durante o build.
  Um literal copiado do plano pode sair do build com quebras diferentes das da fonte; isso é
  o formatador fazendo o trabalho dele, não divergência a corrigir.
- O sinalizador de tratar aviso como erro não aparece em nenhum arquivo versionado. Uma
  varredura da raiz inteira alcança também arquivos não versionados da máquina e devolve
  linhas; a verificação válida restringe-se ao conjunto versionado.
- **Formato do arquivo de solução:** o SDK 10 cria `.slnx` por padrão. O layout exige a
  extensão clássica, obtida com `dotnet new sln --format sln`. O arquivo nasce com fim de
  linha de Windows e o controle de versão avisa que converterá na próxima vez que tocá-lo;
  o aviso é inofensivo e não é falha do portão.
- A exclusão local do controle de versão já cobre os caminhos de planejamento e o índice
  fecha limpo com dez arquivos: os dois arquivos de projeto, o de solução, o de propriedades
  compartilhado, o de fontes de pacote, o de estilo, o de exclusão de artefatos, o de
  apresentação, a fronteira de idempotência e o teste de fumaça.

## Infraestrutura declarada

- O provedor de nuvem resolve em **6.56.0** sob a restrição de faixa declarada. A validação
  aceitou todos os argumentos sem recusa, **inclusive o identificador de runtime da
  plataforma** — nenhum ajuste foi necessário em relação aos literais previstos.
- **O diretório de plugins do terraform pesa cerca de 850 MB** depois da inicialização, e nasce
  dentro do diretório de infraestrutura. O arquivo de exclusão do controle de versão ganhou
  `.terraform/`, `*.tfstate`, `*.tfstate.*` e `*.tfvars` além das quatro entradas de artefato de
  build que já tinha. Sem isso o binário do provedor entra no índice. O **arquivo de trava de
  versões fica versionado**, como a própria ferramenta recomenda.
- **Duas variáveis nascem sem valor padrão: nome do broker e identificador do segredo.** A
  validação passa mesmo assim, porque não as avalia; qualquer plano ou aplicação exige informar
  as duas.
- **A validação não avalia a função que calcula a soma do pacote**, então os arquivos validam
  sem o compactado existir. No plano ela é avaliada: o pacote precisa estar no caminho declarado
  antes de planejar.
- A tripla de handler declarada foi conferida por reflexão sobre o assembly compilado: nome de
  assembly, tipo e método coincidem caractere a caractere, e existe **um único** método público
  de instância com esse nome no tipo.

## Automação de integração

- **A imagem do executor `ubuntu-latest` não traz o binário do terraform.** Ela é a 24.04, e as
  ferramentas daquele fornecedor saíram da imagem; o passo de verificação de formatação da
  infraestrutura falha por comando inexistente se o fluxo não instalar o binário antes. O fluxo
  ganhou um passo de instalação fixando **1.15.8**, a mesma versão da verificação local — a
  forma canônica do formatador pode mudar entre versões, então divergir aqui reprovaria o passo
  sem defeito real. É o único desvio do fluxo previsto.
- **A mesma imagem traz Docker cliente e servidor.** A derivação de integração da deduplicação
  roda na automação sem filtro, e o passo de testes é `dotnet test --no-build -c Release` sem
  seleção por categoria. A contingência de excluir a derivação por filtro **não foi acionada**,
  e nenhuma categoria de teste foi declarada — quem precisar filtrar depois terá que introduzir
  a anotação primeiro.
- O gancho de pré-commit vive em `.git/hooks/pre-commit`, não versionado, e tem **dois modos**:
  sem argumentos varre o índice, com argumentos verifica apenas os nomes informados e ignora o
  índice. O segundo modo existe para exercitar a regra sem preparar arquivo de verdade.
- **A comparação de nome do gancho é insensível a caixa.** Com comparação sensível, o arquivo de
  contrato do repositório na raiz — que está em caixa alta — passa pela regra, e ele é
  justamente o vazamento mais provável. A comparação de conteúdo, ao contrário, é **sensível**:
  o prefixo em maiúscula é o que separa o identificador de sequência hexadecimal ou nome de
  elemento.
- **A varredura de conteúdo descarta sequências sem espaço de 60 caracteres ou mais antes de
  comparar.** Sem isso o corpo em base64 da amostra do gatilho casa por acidente: dentro de um
  blob, `+D1+` e `+H1+` têm fronteira de palavra nos dois lados e disparam a regra. A amostra
  tem linha de 1758 caracteres. Consequência para quem alterar a amostra depois: o gancho não
  reclama dela, e não é preciso afrouxar a expressão.
- A varredura de conteúdo julga **apenas as linhas acrescentadas** do índice, não a árvore
  inteira: conteúdo já versionado não volta a ser julgado a cada commit.
- Nenhum arquivo versionado carregava os identificadores no momento em que o gancho entrou —
  a linha de base está limpa, e a primeira recusa que aparecer é regressão real.

## Empacotamento e conta de nuvem

- A ferramenta de empacotamento **não estava instalada** na máquina; foi instalada em **7.0.0**
  por instalação global e responde por `dotnet lambda`. Uma sessão nova precisa conferir isso
  antes do passo de empacotamento, porque a ausência aparece como comando inexistente e não
  como falha de empacotamento.
- **O pacote mede 3,44 MiB compactado**, 8,33 MiB expandidos em 32 arquivos. Fica na faixa
  confortável, então a memória inicial permanece e não há aumento preventivo. Está muito abaixo
  do limite de envio direto, então a entrega do compactado local vale e nenhum repositório de
  objetos entra. O maior componente isolado é a biblioteca de mensageria, com 4,30 MiB
  expandidos — mais da metade do conteúdo.
- O compactado sai com **todos os assemblies na raiz**, sem subdiretório, que é o layout exigido
  pelo runtime gerenciado para resolver a tripla. O pacote de contratos e o de log entram.
- A tripla declarada confere com o código: existe **um único** método público de instância
  `HandleAsync`, recebendo elemento JSON e contexto de execução, e o construtor sem parâmetros
  exigido pela ativação está presente.
- **A conta de nuvem está limpa: nenhum broker e nenhum segredo existem.** As duas consultas
  respondem com lista vazia e código zero, então a credencial enumera — a ausência é real, não
  falta de permissão. Consequência: a consulta de broker por nome falha enquanto a fase de
  inicialização não criar o broker, e nenhum plano fecha antes disso.
- O arquivo de variáveis vive em `terraform/terraform.tfvars`, **não versionado** — a exclusão
  por extensão já o cobre, confirmado por consulta ao controle de versão. Nasce com o
  identificador do segredo vazio, que é o único valor que a fase de inicialização precisa
  preencher antes de planejar.
- **O nome do broker é `fcg-broker`, e a decisão é nova — não vinha de lugar nenhum.** A tabela
  de convenção de nomes da frente de infraestrutura tem linha para exchange e fila, mas
  **nenhuma para broker**; a única declaração de broker que existia era a do reconhecimento,
  com nome descartável. O nome escolhido segue a forma de prefixo e caixa da tabela, com token
  genérico porque a peça é compartilhada entre as frentes e não pertence a um serviço. Não
  procurar origem para ele: não há.
- **O nome do broker é imutável depois de criado** — renomear exige destruir e recriar, com
  novo ciclo de inicialização. Como a consulta o resolve por nome, divergência entre o valor do
  arquivo de variáveis e o broker real aparece como falha da consulta, não como erro de nome.
- **As filas deste serviço levam sufixo de função e divergem da tabela de convenção**, que
  prevê o nome do consumidor sem ele. A divergência é deliberada: o serviço antecessor e esta
  função são consumidores distintos, e filas separadas impedem que os dois disputem a mesma
  mensagem. Consequência para a fase de topologia: o script que cria as filas precisa usar o
  nome com sufixo, senão o mapeamento aponta para fila inexistente e o sintoma é
  indistinguível de falha de permissão.

## Sessão de aplicação na nuvem

- **Nenhuma ação de rede precisou ser acrescentada à política.** Os dois mapeamentos nasceram
  habilitados no primeiro apply, com as ações de interface de rede que já estavam declaradas.
  A lacuna some: o conjunto declarado bastou, e não houve mensagem de permissão negada a ler.
- **A função não entrou na rede privada.** O broker nasceu alcançável de fora dela, e o serviço
  de integração alcançou ambos sem bloco de rede na função. A hipótese de alcance por interfaces
  de rede a partir de rede privada **continua não exercida** — o que se provou foi o caminho
  alternativo, e prová-la exigiria a máquina intermediária, que não existe.
- **O teto de execuções simultâneas da conta é dez, não mil.** A plataforma exige manter dez não
  reservadas, então **qualquer** reserva é recusada com erro de parâmetro inválido. A reserva
  virou variável com valor menos um, que desliga a reserva; o próprio teto da conta faz o papel
  de limite. Conta com teto no piso não comporta o valor de reserva previsto.
- **Tempo de inicialização: 404 ms, com 81 MB de 128 usados.** A memória inicial fica: sobra
  folga e a hipótese de precisar subir para 256 ou 512 não se materializou. Fecha a lacuna.
- **Comparação entre relançar e absorver: o padrão conservador se confirma, mas a implementação
  tinha um furo que só a nuvem revelou.** A decodificação do envelope acontecia **fora** da
  região protegida, então corpo malformado escapava do laço e derrubava o lote inteiro, em vez
  de descartar só a mensagem ruim. A suíte passava porque nenhum teste exercitava envelope
  malformado. Corrigido movendo a decodificação para dentro da proteção, com teste de regressão
  que reprova contra o código antigo e passa contra o novo. Depois da correção, a invocação com
  corpo malformado responde sem erro e registra o descarte.
- **O payload de pagamento capturado vive em
  `Documents/fcg-spike1/payload-pagamento-capturado.json`**, fora deste repositório. Foi obtido
  retendo a mensagem na fila com o mapeamento desabilitado e lendo os bytes de fio pela interface
  de administração; a forma do gatilho foi remontada em volta desses bytes. Exercitado contra a
  função real: produz o efeito de confirmação. **O campo monetário trafega como texto**,
  `"199.90"`, confirmando a convenção que motivou referenciar o pacote completo de mensageria.
- **A prova ponta a ponta usou publicação direta na exchange, não a saga real.** Os serviços
  produtores não estavam de pé. O trecho provado é broker → integração → função → registro, que
  é o que os critérios medem; o trecho de requisição até publicação não foi exercitado nesta
  sessão.
- O broker responde em domínio próprio de mensageria, não no domínio geral da nuvem — relevante
  para exceção de antivírus e de proxy.
- **A interface de administração responde na porta 443 e é alcançável de fora**, então a
  topologia roda da estação de trabalho enquanto o broker estiver nesse modo. Máquina
  intermediária só é necessária com broker em rede privada.
- **Decisão de encerramento: destruir tudo.** Os onze recursos da sessão foram removidos pelos
  dois estados — sete do estado da função, quatro do estado do satélite — e o inventário de
  fechamento confirma broker, segredo, tabela e mapeamentos todos vazios. Permanecem apenas a
  função de sondagem anterior, sua função de execução e seu grupo de registros, que são de fora
  desta sessão e não custam. Custo total do broker: cerca de uma hora e meia viva, algo abaixo
  de US$ 0,25.
- **Nenhum segredo ficou agendado para exclusão**, porque a janela de recuperação é zero. O nome
  do segredo é reutilizável de imediato; com janela padrão, recriar com o mesmo nome seria
  recusado por vários dias.
- **A sessão seguinte recomeça do zero**, com cerca de doze minutos de inicialização do broker.
  A ordem que funcionou: aplicar o satélite, rodar a topologia, preencher o identificador do
  segredo no arquivo de variáveis da função, aplicar a função. O identificador do segredo muda a
  cada recriação — o sufixo é aleatório —, então ele é sempre relido da saída do satélite, nunca
  reaproveitado de anotação anterior.

## Estabilidade da suíte

- **A suíte trava de forma intermitente com o processo de teste abortado**, não com asserção
  reprovada. Um episódio observado abortou em 32 dos 34 testes, reportando nenhuma falha antes
  de abortar; a repetição imediata fechou verde, e o grupo de deduplicação isolado passou nos
  sete. O motor de contêiner estava saudável e nenhum contêiner ficou órfão, então o descarte
  funciona.
- Os dois testes ausentes na corrida abortada correspondem à derivação de integração da
  deduplicação, único ponto da suíte que sobe contêiner e, portanto, o único com janela para
  derrubar o processo. A suspeita é corrida no encerramento do contêiner, não defeito de
  produção — nenhuma asserção reprovou em nenhuma das corridas.
- **Não silenciar isso.** Marcar o teste como ignorado removeria a única prova automatizada da
  deduplicação, que já é a parte do sistema sem cobertura fora do contêiner. Quem reencontrar o
  travamento repete a corrida e registra aqui; a correção exige reproduzir o travamento, e ele
  não reproduziu sob tentativa direta.

## Fonte do pacote de contratos

- O identificador `Fcg.Contracts` **existe também no feed público**, na versão 1.0.0, alvo
  `net8.0`, autor `Grupo 17 - FIAP Pos-Tech`. Não tem relação com este sistema: é homônimo
  publicado por terceiros. O pacote deste sistema é a 1.1.0, alvo `net10.0`, apenas no feed
  privado. O identificador público não é recuperável, então publicar este pacote no feed
  público exigiria outro identificador.
- `nuget.config` fixa `Fcg.Contracts` na fonte privada por `packageSourceMapping`, com padrão
  de nome exato. Sem o mapeamento o restore consulta as duas fontes para todos os pacotes, e
  identificador com versão coincidente nas duas resolveria de forma não determinística. Hoje as
  versões não coincidem, então a correção não muda o pacote resolvido — ela fecha o caso futuro.
- Não há arquivo de trava de dependências, e a decisão de não criar um foi deliberada: o custo
  de regenerar a trava a cada mudança de versão foi julgado desproporcional ao risco restante.
- Os demais serviços do sistema referenciam o mesmo pacote com `nuget.config` **sem** mapeamento.
  A correção equivalente em cada um deles não pertence a este repositório e não foi feita.

## Lacunas ainda abertas

Não são fato ainda. A tarefa que fechar cada uma acrescenta o resultado aqui.

- Marcação de idempotência em duas fases: a fronteira grava conclusão em uma única operação,
  antes do despacho. No caminho de falha temporária, o relançamento pede reentrega ao broker e a
  marca já gravada faz a reentrega ser descartada como duplicata — o efeito de negócio se perde.
  O caminho de sucesso está correto e não muda. Fechar exige estado em andamento com expiração
  própria e promoção a concluída após o despacho.

- Ações de rede a partir de broker em rede privada: **seguem não exercidas**. A sessão provou o
  caminho alternativo, com broker alcançável de fora, e o conjunto declarado bastou nesse modo.
  Exercitar o outro caminho depende da máquina intermediária, que não existe em nenhum
  repositório.
- Payload de pagamento com valor monetário: **capturado**, com o caminho registrado na seção da
  sessão de nuvem. O teste de contrato correspondente segue ignorado, com a asserção de valor
  maior que zero escrita e o motivo técnico no atributo, e é o único ignorado da suíte — que
  agora fecha em trinta e cinco testes, trinta e quatro executados. Fechar a lacuna é incorporar
  o payload à amostra e remover o atributo; a asserção não muda, e nada mais bloqueia essa
  tarefa.
- Tempo de inicialização e tamanho do pacote: **os dois deixaram de ser lacuna** — medidos nas
  seções de empacotamento e de sessão de nuvem.
