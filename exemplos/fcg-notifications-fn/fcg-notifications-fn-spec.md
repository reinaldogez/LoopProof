# fcg-notifications-fn — Spec da Função Serverless

> **Artefato:** `fcg-notifications-fn-spec.md` (Service Specify / Fase 3 do fluxo Spec-Driven — o único ciclo SDD quase completo da fase, §2b do research)
> **Inputs:** `system-delta.md` (TRAVADO 20/07 — D1–D6, §H, §P, §Q), `research-fase3.md` (§3 Família A, §F3 plataforma de logs), `nota-evidencia-spike1.md` (fatos ESM/Lambda/MQ), `fcg-notifications-spec.md` + `fcg-notifications-plan.md` (molde de formato e fonte da herança do worker), `fcg-contracts` v1.1.0.
> **G0 executado** contra o repo real `fcg-notifications` (efeito = log, não e-mail; idempotência SETNX Redis; dois eventos consumidos).
> **Escopo:** o "o quê" e o "porquê" da função `fcg-notifications-fn` — idempotência, efeito e contrato de log, tratamento de erro/poison, shape do handler, contrato de testes, materialização repo/Terraform.
> **Fora de escopo (adiado para o plan):** ordem de aplicação na sessão, done criteria literais por task, empacotamento .NET 10 fino, wiring concreto do Powertools.
> **Não-versionado:** exclusão **estrutural** (`.git/info/exclude`), nunca nominal.
> **Regra epistemológica:** fato de plataforma (verificado) ≠ hipótese (a provar em sessão) ≠ decisão de arquitetura. Marcada em cada afirmação sensível.

---

## 1. Visão geral da função

A `fcg-notifications-fn` **substitui** o worker `fcg-notifications` da Fase 2 (a ser arquivado pós-gate). Refatora a NotificationsAPI para **função serverless acionada por mensagens** (requisito F2 do enunciado da Fase 3), com código + IaC em repo próprio. O efeito de "notificar" é, por herança verificada do worker, um **log estruturado** (`[EMAIL] ...`) — não e-mail real — exibido na **plataforma centralizada da função: CloudWatch Logs**.

| Atributo | Valor |
|---|---|
| Origem | Greenfield (substitui worker `fcg-notifications`) |
| Forma de execução | AWS Lambda .NET 10, 128MB inicial (até 512MB se cold start exigir — H-DF4.1) |
| Acionamento | Event Source Mapping (ESM) sobre Amazon MQ for RabbitMQ **privado** na VPC (H1) |
| Consome | `UserCreatedEvent`, `PaymentProcessedEvent` (via `fcg-contracts` v1.1.0) |
| Publica | Nenhum evento |
| Efeito | Log estruturado JSON no CloudWatch (herdado do worker; não e-mail real) |
| Idempotência | AWS Lambda Powertools (Idempotency) sobre DynamoDB condicional + TTL |
| Plataforma de logs | **CloudWatch Logs** (da função; Grafana/LGTM é a do cluster, outra frente) |
| Namespace | `Fcg.Notifications.Fn.*` |
| Repo | `fcg-notifications-fn` (código + Terraform próprio; CI build+test **sem CD**) |
| Estado Terraform | Independente, **sem remote state cross-reference** |

A função é o componente mais magro do sistema: recebe um envelope, decodifica, deduplica, despacha, loga. Toda a arquitetura ao redor é dimensionada por proporção (§4), não por simetria com os serviços da Fase 2.

---

## 2. Contexto herdado (G0 verificado)

Verificado no repo real `fcg-notifications` antes de qualquer afirmação:

- **Efeito = log estruturado, não e-mail real.** Os handlers `BoasVindas`, `Confirmacao`, `Recusa` fazem `logger.LogInformation` com prefixo `[EMAIL]` e template nomeado, retornando `Task.CompletedTask`. Zero SMTP/SES. A função **herda** esse efeito.
- **Idempotência do worker = SETNX Redis (TTL 24h)**, chaveada por `context.MessageId`; lança se ausente; ACK em ambos os caminhos. O Redis mudou de papel (D5) → a função precisa de resposta própria.
- **Dois eventos consumidos:** `UserCreatedEvent` (boas-vindas) e `PaymentProcessedEvent` (confirmação/recusa por `PaymentStatus`). A função **preserva ambos**.
- **Handlers de negócio reaproveitáveis** — classes simples (`ILogger` + command) que *são* o valor herdado; a carcaça de camadas ao redor, não.

---

## 3. Idempotência (DF1)

### 3.1 Decisão cravada
Padrão **idempotent consumer** via **AWS Lambda Powertools for .NET (Idempotency)** sobre DynamoDB — persistência condicional + TTL — aplicado **transversalmente aos dois handlers**.

### 3.2 Fundamento
O log `[EMAIL]` *é* o efeito de notificação, e enviar duas notificações é um defeito real (não uma linha de log inócua). O worker já tratava isso com SETNX; a D5 aposentou o Redis; o padrão de mercado para deduplicação em consumidor serverless é DynamoDB condicional + TTL. Powertools entrega esse padrão de forma idiomática, com menos código próprio.

### 3.3 Fallback registrado
`IIdempotencyStore` + `DynamoIdempotencyStore` escrito à mão (`PutItem` condicional `attribute_not_exists` + TTL nativo) — porte direto da abstração da Fase 2, trocando Redis por DynamoDB. **Acionar se:** incompatibilidade Powertools × .NET 10, atrito de versionamento, ou controle de schema insuficiente. Custo ~2–2,5h.

### 3.4 Costura DynamoDB × Powertools × Terraform
Powertools **não cria** a tabela — é biblioteca *runtime* que opera (`PutItem`/`GetItem`/`UpdateItem`) uma tabela **já existente**, cujo nome recebe por config. Provisionamento = **Terraform** (declarativo, versionado); uso = Powertools (runtime). A tabela nasce no **root da própria função** (não na frente D4), com o schema que o Powertools espera: partition key `id` (String), `ttl { attribute_name = "expiration", enabled = true }`, billing `PAY_PER_REQUEST`. É **distinta** da tabela-biblioteca da D4 (read model CQRS) — duas tabelas, dois propósitos.

### 3.5 Hipótese (não bloqueia)
**H-DF1.1 (era "fato aberto"):** compatibilidade Powertools Idempotency × .NET 10 — verificar na 1ª sessão (cai junto da prova da H1). Se falhar → fallback §3.3.

> **Rationale de vídeo:** "Como o log estruturado *é* o efeito de envio de e-mail — não-repetível —, aplicamos o padrão idempotent consumer via AWS Lambda Powertools sobre DynamoDB condicional + TTL, adotando a ferramenta madura do ecossistema serverless; a implementação manual da mesma garantia fica registrada como fallback."

---

## 4. Efeito da função e contrato de log (DF2)

### 4.1 Escopo de eventos — uma Lambda, dois ESMs
**Uma única Lambda** atende os dois eventos, com **dois ESMs** (um por fila): `user-created.fcg-notifications-fn` e `payment-processed.fcg-notifications-fn`. Dispatch por `messageType` do envelope MassTransit. Preserva a coesão do worker (processo único consumindo ambos); um log group, uma tabela de idempotência, uma IAM role. Duas Lambdas só se justificariam por SLAs/escala divergentes — não é o caso.

### 4.2 Efeito = log estruturado (herdado)
Não e-mail real (SES/SMTP traria custo, credencial, verificação de domínio, risco de entrega — fora do enunciado). Emitido via **Powertools Logger** em JSON no **CloudWatch**.

### 4.3 Contrato de campos fixos por invocação
| Campo | Conteúdo |
|---|---|
| `evento` | `UserCreated` \| `PaymentProcessed` |
| `messageId` | do envelope MT (mesmo da idempotência — correlaciona dedup no vídeo) |
| `resultado` | `enviado` \| `duplicado_ignorado` \| `erro` |
| `destinatario` | e-mail simulado |
| `conteudo` | mensagem renderizada com prefixo `[EMAIL]` |
| `correlationId` | do envelope (amarra ao trace da saga) |

### 4.4 Plataforma centralizada da função = CloudWatch Logs
Decisão do research §F3. Log group `/aws/lambda/fcg-notifications-fn`, retenção explícita 7–14d no Terraform da função; **sem** roteamento para Loki/Grafana. Grafana/LGTM é a plataforma do **cluster** (dashboard F3 de latência — outra frente, fcg-ops). "Centralizada" = destino único e consultável para os logs *daquele* componente, não destino comum a todo o sistema. Separação por domínio de execução: cluster→Grafana, função→CloudWatch.

### 4.5 Dependência cruzada
Logging amarrado ao Powertools Logger (coeso com DF1). Se o fallback DF1 for acionado → logging volta a Serilog/console JSON no CloudWatch.

> **Rationale de vídeo:** "A função herda do worker o efeito de notificação como log estruturado — não e-mail real — emitido via Powertools Logger em JSON no CloudWatch Logs, que é a plataforma centralizada da função exigida pelo enunciado (distinta do Grafana/LGTM, que é a do cluster); uma única Lambda atende os dois eventos, com a invocação e a deduplicação diretamente observáveis na cena."

---

## 5. Erro, retry e mensagem venenosa (DF3)

### 5.1 Decisão cravada — A2 + B3, DLX como evolução

**Retry transiente (A2 — deixar o ESM reentregar):** o handler **não** faz retry in-process (numa função efêmera, pagar a espera é antipadrão de custo). Falha transiente (throttle DynamoDB, timeout) → handler relança → ESM reentrega em invocação futura, seguro pela idempotência (§3). Descarta o `UseMessageRetry(3,2s)` do worker, que fazia sentido num processo longo.

**Poison message (B3 — catch-all discriminante):** o handler classifica a exceção:
- **transiente** → relança → ESM reentrega (A2), protegido por idempotência;
- **fatal/veneno** (payload malformado, `messageType` desconhecido, desserialização impossível) → loga `resultado: erro` + retorna normalmente (ACK) → ESM deleta → **loop infinito quebrado no código**, sem depender de recurso do ESM que não existe.

**DLX (B1) — evolução, não requisito do gate:** dead-letter exchange no RabbitMQ (`x-dead-letter-exchange` + `x-delivery-limit` em quorum queue), configurada pela topologia que já roda da EC2 (D2). Mais maduro, "morto" inspecionável. Custo ~2–3h da folga apertada. Entra se sobrar folga; senão, B3 passa o gate honestamente.

### 5.2 Trade-off aceito
B3 **perde a mensagem venenosa** (resta só o log `resultado: erro`). Tolerável porque o efeito é notificação — perder um e-mail *com rastro do erro no CloudWatch* é aceitável; seria inaceitável se fosse débito financeiro. Evolução consciente = DLX.

### 5.3 Hipóteses a provar na 1ª sessão
A nota do Spike 1 **não** cobre semântica de falha do ESM. O que segue é hipótese das docs AWS:
- **H-DF3.1:** ESM de Amazon MQ não deleta o batch em erro → redelivery (base de A2).
- **H-DF3.2:** ESM de MQ não tem failure destination/DLQ gerenciada (base de poison-handling viver fora do ESM).
- **H-DF3.3:** relançar vs retornar controla reentrega vs delete (base de B3).
Se H-DF3.2 se refutar, a decisão reabre — mas o fallback é o próprio B3, que não depende dela.

> **Rationale de vídeo:** "Como o ESM de Amazon MQ reentrega em erro e não oferece DLQ gerenciada, tratamos falha transiente deixando o ESM reentregar — seguro pela idempotência já decidida — e neutralizamos a mensagem venenosa com um catch-all discriminante que a registra e descarta com rastro no CloudWatch, tendo a DLX no broker como evolução consciente."

---

## 6. Shape do handler e estrutura do projeto (DF4)

### 6.1 Shape do handler (FATO Spike 1 — materializar)
Sequência fixa:
```
handler ESM
  → foreach item do batch          (dict de LISTAS — itera sempre, mesmo batch_size=1)
    → base64 decode do item
    → desserializa envelope MT      (tipos do fcg-contracts v1.1.0)
    → lê messageType
    → [idempotência §3]
    → dispatch por messageType      (§4.1)
    → [log estruturado §4]
    → [erro §5]
```

### 6.2 Decisão — minimal handler + services
**Sem** portar a Clean Architecture do worker (4 projetos/módulos/DI completo = desproporcional a uma função efêmera; pesa cold start ~600ms sem valor proporcional). Reaproveita os **handlers de negócio** do worker (que *são* o efeito herdado); descarta a **carcaça** de camadas.

### 6.3 Fundamento (padrão de mercado Lambda)
Consenso serverless: handler fino + lógica extraída em classes testáveis + dependências/assemblies minimizados (cold start). Aplicação do §3.9 (right-sizing por medição) ao **código**, não só aos recursos — porta Clean Architecture formal a uma Lambda seria over-engineering reconhecível.

### 6.4 Estrutura
```
src/Fcg.Notifications.Fn/
  Function.cs              # handler ESM (shape §6.1)
  EnvelopeParser.cs        # base64 decode + desserialização do envelope MT
  Handlers/
    ConfirmacaoHandler.cs  # herdado do worker (loga [EMAIL])
    RecusaHandler.cs       # herdado
    BoasVindasHandler.cs   # herdado
  Contracts/               # só se precisar de DTOs do envelope; negócio vem do fcg-contracts
tests/Fcg.Notifications.Fn.Tests/
terraform/
```
Um projeto `src`, não quatro. DI mínimo (só Powertools + handlers + dispatcher).

### 6.5 Hipótese
**H-DF4.1:** 128MB comporta a função com Powertools; se o cold start estourar, subir p/ 256/512MB (ajuste de uma linha no Terraform). Começar medindo em 128MB.

> **Rationale de vídeo:** "Aplicamos ao código o mesmo right-sizing dos recursos: a função reaproveita os handlers de negócio do worker — que *são* o efeito herdado — mas descarta a carcaça de Clean Architecture, adotando o padrão de mercado de Lambda (handler fino + lógica em classes testáveis) proporcional a uma função cujo trabalho é decodificar o envelope e registrar a notificação, mantendo o cold start leve."

---

## 7. Contrato de testes (DF5)

### 7.1 Regra de alocação (o cerne)
Nada que dependa da plataforma AWS é mockado para simular integração. **CI = Categoria 1** (build+test, sem AWS, sem CD). **Categoria 2 = checklist de sessão humana** com done observável no CloudWatch.

### 7.2 Categoria 1 — local, sem AWS → CI
- **1a. Decode + parse do envelope.** Fixture = payload real do ESM capturado no Spike 1. *Done:* `dotnet test` verde, asserção sobre campos extraídos.
- **1b. Contrato vs `fcg-contracts` v1.1.0.** Desserialização campo-a-campo; pega quebra de contrato. *Done:* asserção campo-a-campo.
- **1c. Dispatch por `messageType`.** 3 casos + desconhecido→erro fatal. *Done:* roteamento correto (mock de handler).
- **1d. Handlers de negócio herdados.** Testes portados do worker, adaptados ao contrato de log §4.3. *Done:* log estruturado, `resultado: enviado`.
- **1e. Discriminação transiente vs fatal (§5).** *Done:* transiente propaga; fatal engolida com log de erro.

### 7.3 Categoria 2 — só a sessão prova → checklist humano
- **2a. H1 — ESM privado via ENIs (hipótese-mãe, D2).** `POST /api/pedidos` → saga → evento no broker → ESM invoca Lambda → log no CloudWatch. Fallback: público (Spike 1).
- **2b. H-DF3.1/3.2/3.3 — semântica de falha do ESM.** Observar reentrega/delete/failure-destination no CloudWatch. Converte hipótese em fato.
- **2c. Idempotência E2E real — TODA a idempotência vive aqui.** Forçar redelivery, confirmar `duplicado_ignorado` no CloudWatch + item na tabela DynamoDB real.
- **2d. H-DF4.1 — cold start 128MB com Powertools.** Medir; decidir 128 vs 256/512.

### 7.4 Consequência aceita
Idempotência 100% na sessão → a lógica de dedup **não tem cobertura automatizada** (sem Testcontainers DynamoDB Local). Coerente com tratar Powertools como dependência madura (confiada, não testada unitariamente). Custo: erro de wiring (chave/TTL) só aparece na sessão — tolerável, pois a sessão é obrigatória de qualquer forma (H1); a dedup pega carona sem custar sessão extra.

> **Rationale de vídeo:** "O contrato de testes segue a regra epistemológica do projeto — decode, contrato de contratos, dispatch e discriminação de erro são provados localmente sem AWS; a idempotência e o acionamento pelo broker privado, que só a nuvem prova fielmente, são checklist empírico de sessão observável no CloudWatch — nada que dependa da plataforma é mockado para fingir integração."

---

## 8. Materialização repo/Terraform (DF6)

### 8.1 Cravado (D6.1)
Repo `fcg-notifications-fn`: .NET 10 + testes + Terraform próprio. Lambda 128MB inicial, ESM, IAM inline mínima, log group retenção 7–14d, `reserved_concurrency` baixo. Namespace `Fcg.Notifications.Fn.*`. `fcg-contracts` v1.1.0 via GitHub Packages (`packages: read`). Estados independentes, sem cross-reference. CI build+test sem CD. Antecessor arquivado pós-gate.

### 8.2 Layout
```
fcg-notifications-fn/
  src/Fcg.Notifications.Fn/          # §6.4
  tests/Fcg.Notifications.Fn.Tests/  # Categoria 1 §7.2
  terraform/
  .github/workflows/                 # build+test, sem CD
  .git/info/exclude                  # exclusão ESTRUTURAL (não .gitignore nominal)
```

### 8.3 Inventário Terraform (root da função)
- `aws_lambda_function` — 128MB inicial (H-DF4.1), runtime .NET 10.
- `aws_lambda_event_source_mapping` × **2** (§4.1). Broker por **data source por nome**, não ARN hardcoded.
- `aws_dynamodb_table` — idempotência (§3.4). Terraform cria; Powertools consome. Schema: partition key `id`, TTL `expiration`, `PAY_PER_REQUEST`.
- `aws_iam_role` + inline mínima — `dynamodb:{PutItem,GetItem,UpdateItem}` na tabela; `logs:*` no log group; `secretsmanager:GetSecretValue` **na secret específica** do broker (o ESM lê o secret sob esta role — §8.4); `mq:DescribeBroker` + permissões de ENI (`ec2:CreateNetworkInterface` etc.) se H1 (broker privado) exigir. Managed policy das docs não existe (Spike 1) → inline. **Nota:** o *código* não toca o secret; a permissão existe porque o *ESM* (operando sob a role) o consome.
- `aws_cloudwatch_log_group` — `/aws/lambda/fcg-notifications-fn`, retenção 7–14d.
- `aws_secretsmanager_secret` — credencial `username`/`password` do broker.

### 8.4 Credencial do broker — dois mecanismos coexistentes (IAM + BASIC_AUTH)

Autenticar o ESM no RabbitMQ exige **duas peças em planos distintos** — não uma no lugar da outra:

1. **IAM (autorização de serviço AWS):** a execution role autoriza o ESM a *tocar* nos recursos AWS — `secretsmanager:GetSecretValue` na secret, `mq:DescribeBroker`, permissões de ENI se privado (H1). É "o ESM pode operar aqui?".
2. **`source_access_configuration BASIC_AUTH` (credencial de protocolo do broker):** o RabbitMQ tem autenticação **própria** (usuário/senha nativos do broker, que IAM não conhece). O bloco `source_access_configuration { type = "BASIC_AUTH", uri = <arn do secret> }` diz ao ESM qual secret contém essas credenciais. É "com que usuário/senha o ESM loga no AMQP?".

Analogia: IAM = chegar na porta do banco (autorização/rede); BASIC_AUTH = ter a senha do banco (credencial de protocolo). Ambas necessárias. BASIC_AUTH é **obrigatório** para ESM+RabbitMQ — a AWS não faz IAM-auth no protocolo AMQP; precisa das credenciais nativas do broker.

**A vantagem sobre "Lambda lê Secrets Manager em runtime"** não é "zero IAM para o secret" (a role *tem* `GetSecretValue`) — é que **a lógica de negócio nunca toca a credencial**. Quem lê o secret é o **ESM** (infraestrutura), sob a role; o **handler** (código) nunca chama `GetSecretValue` nem vê a senha. A permissão existe, mas no lugar certo (serviço, não código).
**Hipótese:** `source_access_configuration` para broker **privado** (H1) confirma-se na 1ª sessão (Spike 1 provou público).

### 8.5 Contrato de variáveis do root (amarração P2, sem cross-reference)
- `broker_name` → `data "aws_mq_broker"` por nome. Vem da convenção da frente D2.
- `queue_payment_processed` / `queue_user_created` → nomes referenciados pelos ESMs. Filas criadas pelo **script de topologia da EC2** (D2); o Terraform da função **só referencia**. Acoplamento por convenção de nome, não por estado.
- `broker_secret_arn` → ARN do secret p/ o `source_access_configuration` do ESM.

### 8.6 Outputs
`function_arn`, `function_name`, `log_group_name` (cena do vídeo → CloudWatch), `dynamodb_table_name`. Nenhum consumido por outra frente.

### 8.7 O que o plan herda pronto
Layout, inventário, contrato de variáveis, regra de estados independentes. O plan aterrissa: ordem de aplicação na sessão (broker boot ~12min → topologia cria filas da EC2 → `terraform apply` da função → deploy do pacote → prova H1), done criteria por task, empacotamento .NET 10 (caminho Spike 1).

> **Rationale de vídeo:** "O repo `fcg-notifications-fn` carrega código e IaC próprios com estado Terraform independente — resolve o broker por data source por nome e autentica o ESM no broker via secret BASIC_AUTH do Secrets Manager, sem o código jamais ver a senha e sem remote state cross-reference — de modo que função e broker evoluem desacoplados, amarrados só por convenção de nome."

---

## 9. Hipóteses consolidadas (insumo do plan e da 1ª sessão)

| ID | Hipótese | Prova | Fallback |
|---|---|---|---|
| H1 | ESM aciona Lambda a partir de broker **privado** via ENIs | 1ª sessão: saga E2E → log no CloudWatch | Broker público (provado Spike 1) |
| H-DF1.1 | Powertools Idempotency compatível com .NET 10 | 1ª sessão (junto de H1) | Idempotência à mão (§3.3) |
| H-DF3.1 | ESM não deleta batch em erro → redelivery | 1ª sessão: exceção no handler | — (define A2) |
| H-DF3.2 | ESM de MQ sem failure destination gerenciada | 1ª sessão: inspecionar API/console | B3 não depende dela |
| H-DF3.3 | relançar vs retornar controla reentrega vs delete | 1ª sessão: os dois caminhos | — (define B3) |
| H-DF4.1 | 128MB comporta a função com Powertools | 1ª sessão: medir cold start | 256/512MB (1 linha TF) |
| H-DF6.1 | `source_access_configuration` BASIC_AUTH funciona p/ broker privado | 1ª sessão (junto de H1) | credencial via env (tfvars fora do VCS) |

---

## 10. Restrições transversais respeitadas

Orçamento da frente **~15h mediana** (código+IaC+testes+sessões) dentro do §Q. **D1 rege o ritmo:** a frente nasce na nuvem — a 1ª sessão prova H1 e absorve o boot ~12min do broker no planejamento. Princípios §3.9 (right-sizing por medição) em toda decisão de recurso. **Não-vazamento absoluto:** nenhum arquivo versionado menciona `.specify/`, `.claude/` ou `CLAUDE.md` — exclusão estrutural. PT-BR em tudo. Gate da Leva 1: **31/08**; entrega: **15/09/2026**.
