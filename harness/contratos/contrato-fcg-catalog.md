# Contrato do repositório — `fcg-catalog`

Microsserviço de catálogo e compra da plataforma FCG (.NET 10, DDD + Clean Architecture,
orientado a eventos). Dono das duas pontas da saga de compra: publica `order-placed` ao criar
pedido e consome `payment-processed` para aprovar ou rejeitar. Resource server — valida tokens
RS256 do identity, não emite nenhum.

O material de referência que não é regra permanente — tabela de rotas, observabilidade,
empacotamento, seed, health e comandos do dia a dia — está na skill `fcg-catalog-referencia`,
carregada sob demanda. Não reescrevê-lo de memória: invocar a skill.

## Fontes deste repositório

- Fatos verificados: `.specify/repo-facts.md`
- Fila de trabalho: `.specify/tasks-fcg-catalog-fase3.md`
- Sob demanda: `.specify/fcg-catalog-plan.md`, `.specify/fcg-catalog-spec.md`,
  `.specify/naming-conventions.md`, `.specify/spec.md`, `.specify/plan.md`, `.specify/research.md`

A fila da fase anterior usa cabeçalho de nível três e não tem campos de estado: ela **não** é
legível pelo parser do harness e não é a fila ativa. A fila ativa é a nomeada acima.

## Exclusão estrutural

Nenhum arquivo versionado pode ter nome que denuncie a existência da camada de planejamento, nem
citá-la em conteúdo, nem carregar marcador de processo (número de decisão, identificador de
tarefa, referência a seção de documento de planejamento). A exclusão é sempre estrutural, pela
via de exclusão local do controle de versão, nunca por um arquivo de ignore rastreado. O contrato
e os artefatos de planejamento não são versionados.

Material sensível também fica fora do controle de versão: o token que autentica o restore do
pacote de contratos vive na configuração de pacotes do usuário, nunca na versionada.

## Portão de conclusão

São **quatro** comandos, nesta ordem:

```
dotnet csharpier check .
dotnet build
dotnet format style --verify-no-changes
dotnet test
```

O formatador de terceiros entra no portão porque o gancho de pré-commit versionado do repositório
o cobra de qualquer jeito: sem ele no portão, o gate fecha verde e o commit falha depois, com uma
causa que o gate não anunciou. O laço roda com o gancho de pré-commit do gerenciador de tarefas
desligado — o gate é dono único da verificação, e deixar os dois ligados faz o build rodar duas
vezes por tarefa.

## Como o repositório compila

- `TreatWarningsAsErrors` está **ligado**, de propósito, junto de `EnforceCodeStyleInBuild`.
  **Não desligar, não rebaixar.** Ao contrário de repositórios cujo build tolera aviso, aqui um
  aviso derruba o build: a correção é resolver o aviso, nunca silenciá-lo.
- **Não suprimir diagnóstico para o portão passar.** Supressão de analisador que valha pasta ou
  arquivo inteiro é declarada **por escopo no `.editorconfig`**, com comentário do motivo técnico
  — esse é o mecanismo prescrito do repositório, não gate-gaming. `#pragma` só para exceção de
  uma linha.
- `Directory.Build.props`, `.editorconfig` e `nuget.config` só são alterados por tarefa que os
  nomeie. Se o build exigir mudança em um deles fora dessas tarefas, pare e registre em vez de
  ajustar.
- Formatação é por csharpier mais `dotnet format`. Não desligar, não trocar por verificação, não
  rodar com exclusão de caminho.

## Arquitetura — quatro camadas, dependência para dentro

```
Api → Infrastructure → Application → Domain
```

- **Domain** — entidades, value objects, enums, exceptions, interfaces, domain services. Não
  referencia ninguém (zero referência de pacote). Regras de negócio e invariantes vivem aqui.
- **Application** — use cases, DTOs, options. Agnóstica de broker: conhece a abstração de
  publicação, nunca o broker concreto.
- **Infrastructure** — acesso a dados, repositórios, migrations, mensageria, seed.
- **Api** — controllers finos, middleware, auth, health, pipeline, composição.

Cada camada expõe uma extensão de injeção de dependência; a mensageria fica numa extensão própria
chamada de dentro da extensão de infraestrutura.

### Agregados e value objects

- **`Jogo`** — CRUD administrativo; soft delete por `Desativar`. Dois jogos podem ter o mesmo
  título.
- **`Pedido`** — porta o estado da saga em `Status`. Snapshot **imutável** de preço. `Aprovar()`
  e `Rejeitar(motivo)` só a partir de `Pendente`. `PertenceAo(usuarioId)` responde sobre
  propriedade.
- **`ItemBiblioteca`** — identidade própria; criado ao consumir pagamento aprovado; único por par
  usuário-jogo.
- **`Preco`** (`>= 0`) e **`Titulo`** (não-vazio, trim, máx. 200) são `record`. Cada um tem
  `Criar`, que valida e lança exceção de domínio, e `Reconstituir`, sem validação, para a leitura
  do mapeador.

Entidades têm construtor privado mais factory `Criar` — não existe objeto inválido. Repositórios
**nunca** chamam o commit; isso é do unit of work no fim do use case.

### Saga em coreografia pura

Não há orquestrador externo nem state machine de saga. O estado é o `Pedido.Status`. O consumer
de pagamento não decide nada: recebe o fato consumado e avança o agregado. A inteligência está no
domínio; o consumer é encanamento.

## Convenções que não se renegociam

### Idioma e nomenclatura

- Domínio interno em PT-BR (`Jogo`, `Pedido`, `Preco`, `Aprovar`, `SalvarAlteracoesAsync`).
- Sufixos de interface e exceção, pastas de infraestrutura, adapters, consumers, sufixos de teste
  e nomes de pattern em EN (`IJogoRepository`, `DomainException`, `Repositories/`,
  `PaymentProcessedConsumer`).
- Nomes de fronteira em kebab ou snake minúsculo (`order-placed`,
  `payment-processed.fcg-catalog`, banco `catalog`).
- Projetos: `Fcg.Catalog.{Domain,Application,Infrastructure,Api}` e
  `Fcg.Catalog.Tests.{Unit,Integration,Bdd}`. É `Api`, não `API`.

### Banco

- snake_case integral pela convenção de nomenclatura do mapeador. Tabelas `jogos`, `pedidos`,
  `itens_biblioteca`.
- Enum `StatusPedido` persistido como `int` ordinal com valores explícitos **append-only**
  (`Pendente = 0`, `Aprovado = 1`, `Rejeitado = 2`). Nunca reordenar nem reusar um valor: sob
  armazenamento ordinal isso corrompe linhas históricas em silêncio.
- Invariante "no máximo um pedido pendente por par usuário-jogo": checada no domain service **e**
  reforçada por índice único parcial no banco. Aprovados e rejeitados ficam fora do filtro, então
  retry após rejeição é permitido.
- `ItemBiblioteca` tem índice único não-parcial no par usuário-jogo.
- Monetário sempre decimal de precisão fixa, nunca ponto flutuante.
- Sem chave estrangeira física entre agregados — a referência é por id, e o agregado é a fronteira
  de consistência.
- Migração é ato explícito por sinalizador de runtime, nunca no startup.

### Estilo de código

Namespace com escopo de arquivo; chaves em linha própria; campos privados com sublinhado e
camelCase; sufixo `Async`; primary constructor para injeção de dependência; `var` só quando o tipo
é aparente, tipo built-in sempre explícito; corpo de expressão quando cabe em uma linha.

### Exceções de domínio para HTTP

Ordem de captura no middleware: conflito (409), autenticação (401), acesso negado (403), domínio
(400), cancelamento (499, sem corpo), genérica (500). Resposta em `application/problem+json` com
`traceId`. Nunca usar exceção genérica da plataforma para erro de domínio; nunca criar exceção de
regra de negócio na camada de aplicação.

## Mensageria

- A biblioteca de mensageria fica fixada na faixa 8.x; a 9.x é comercial e não se atualiza para
  ela.
- Outbox transacional sobre o banco relacional; Inbox **ativo**.
- Nome de exchange e de fila vive no bus, não no contrato. O pacote de contratos são records
  puros, sem atributo de nome de entidade. Publicação por topologia de mensagem; consumo por
  endpoint de recebimento explícito com o nome literal da fila.
- Os contratos vêm do pacote publicado — não duplicar tipos localmente.

**Publicar (fluxo REST).** No use case de criar pedido, a publicação **precede** o commit, para
que a linha da Outbox caia na mesma transação que o pedido. A entrega ao broker é background
pós-commit. A criação de pedido responde 202: a saga é assíncrona e a leitura do pedido é o
polling do resultado.

**Consumir — a casca não é dona do commit.** A casca do consumer é fina: extrai campos e despacha
por status para dois use cases. Lógica de negócio nunca vive nela. No ramo aprovado há três
escritas (atualização do pedido, inserção do item, marca do inbox) e todas vão numa transação
única gerenciada pelo harness do Inbox: o use case do consumer **não** chama o commit nem abre
transação própria — faz as mutações e retorna. Repositórios e unit of work devem resolver a mesma
instância de contexto, a do escopo da mensagem; um segundo contexto por descuido produz duas
transações, quebra a atomicidade, e o defeito só aparece sob reentrega. A idempotência de
reentrega é do Inbox e não se reimplementa à mão.

Semântica de borda, nos use cases: pedido já em estado terminal é no-op com log e confirmação;
identificador de pedido inexistente é log e confirmação, descartando. Nunca lançar erro, retry ou
fila morta nesses dois casos.

## Autorização

Três formas, por natureza distinta: policy declarativa por role para mutação de jogo; policy
declarativa comparando o dono na rota com a claim de sujeito, para biblioteca; e autorização
baseada em recurso, formal, para leitura de pedido, onde o dono só é conhecido depois de carregar
o agregado — a action carrega, autoriza e retorna. A criação de pedido recebe apenas o
identificador do jogo; usuário, e-mail e nome vêm das claims, nunca do corpo.

## Testes

Três projetos: unitário, integração e BDD. Nomes de teste em PT-BR. Os unitários de use case
verificam ordem de chamadas — publicação antes do commit, ausência de publicação em falha, e que
o use case do consumer **nunca** chama o commit. Os de integração sobem contêineres compartilhados
por fixture de coleção, em série, com reset de banco entre testes, e os hosted services da
mensageria removidos do host de teste, porque o sweeper da Outbox trava com o reset. As provas-chave
são: índice parcial, round-trip dos value objects, Outbox na mesma transação e reentrega que não
duplica item de biblioteca. O BDD é showcase do fluxo de compra fim a fim.
