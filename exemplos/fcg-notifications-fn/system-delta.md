# System Delta — FCG Tech Challenge Fase 3

> **Papel deste artefato (§2b do research):** substitui System Specify + System Plan nesta fase. O research congelado em 20/07 é a fonte das decisões de plataforma (§3.1–3.10); este documento delibera e trava as seis decisões de arquitetura que estavam em aberto (D1–D6), com sub-decisões surgidas na deliberação. Formato: o das decisões 4.1–4.7 da Fase 2. Specs derivadas: função nova = ciclo quase completo; catalog = enxuto; identity/payments = seções deste delta; fcg-ops = levas aditivas.
>
> **Status:** TRAVADO em 20/07/2026, após deliberação D1→D6 em sequência. Não reabrir sem fato novo.
>
> **Regra epistemológica aplicada:** cada decisão distingue **fato de plataforma** (verificado por spike), **hipótese-a-provar** (suportada pela plataforma, ainda não verificada no nosso setup — sempre com fallback provado) e **decisão de arquitetura** (deliberada aqui). Hipóteses consolidadas em §H; quadro de horas em §Q.

---

## Sumário das decisões

| # | Decisão | Veredito |
|---|---|---|
| D1 | Papel do k3d local | **(i) refinada em 3 camadas:** compose (loop interno) → k3d (verificação k8s) → EC2/k3s (integração + demo), com cadência de integração intensa desde o dia 1 |
| D2 | Broker público × privado | **Privado na VPC** (ESM via ENIs = hipótese-a-provar; público = fallback provado) |
| D3 | Onde valida o JWT | **Rede privada (VPC Link + Cloud Map) + validação mantida no serviço** (com ressalvas registradas) |
| D4 | NoSQL: banco + caso de uso | **DynamoDB** + **biblioteca do usuário como read model CQRS** (projeção event-driven; write-side intocado) |
| D5 | Recorte do cache Redis | **Cache-aside** na leitura pública do catálogo (`IDistributedCache`); read-side em Redis descartado por redundância com D4 |
| D6 | Organização de repos | **`fcg-notifications-fn`** (código+IaC da função); Terraform do satélite em **`fcg-ops/terraform/`**; antecessor **arquivado** pós-gate; CI build+test **sem CD** |

---

## D1 — Papel do k3d local: três camadas de ambiente, nuvem desde o dia 1

**Decisão:** modelo de três camadas com propósito único por camada:

1. **Compose local** — loop interno de código (build, testes, saga E2E local). Ambiente primário de desenvolvimento, como na Fase 2.
2. **k3d local** — verificação de manifestos/k8s antes de qualquer push que toque orquestração.
3. **EC2/k3s** — exclusivamente sessões de integração com o satélite AWS (MQ+ESM+Lambda, Gateway→backends, DynamoDB) e demo/vídeo. Aberta e fechada pelo runbook §3.8.

**Cadência (parte integrante da decisão, não detalhe operacional):** sessões de integração **curtas e frequentes** (2–3/semana nas semanas de nuvem, ~1–2h cada), nunca raras e longas. Cada frente da Leva 1 **nasce e itera na nuvem**: a Lambda é desenvolvida contra MQ+ESM reais desde a primeira iteração; cada rota/política do gateway é um `terraform apply` + teste real. O que fica local é o que já existe e não muda (os três microsserviços, saga, LGTM). **O gate de 31/08 é verde na EC2, não localmente** — a definição de "pronto" da fase mora na nuvem.

**Formulação-síntese:** *local é onde o sistema herdado vive; nuvem é onde o delta da Fase 3 nasce, itera e é validado — desde o dia 1, em sessões frequentes e disciplinadas.*

**Justificativa:** o loop interno permanece rápido, gratuito e offline (a maioria das ~18–22h/sem é loop interno; colocá-las na EC2 multiplicaria as horas de instância por 3–4× sobre o orçado e degradaria o ciclo em 2 vCPU/8GB compartilhados). A paridade k3d↔k3s é estrutural (mesmo produto; mesma StorageClass `local-path` default), reduzindo os eixos de variação a exposição de Service e host/TLS do broker — configuração declarada, nunca código. A disciplina de sessão (§3.8) permanece sustentável porque sessões são eventos discretos; dev diário na EC2 a erodiria (o risco real da alternativa não era custo, era erosão de disciplina). A cadência intensa responde ao risco clássico do modelo de dois ambientes: big-bang de integração no fim do ciclo.

**Alternativa descartada:** desenvolvimento direto na EC2 (um só ambiente) — loop interno degradado, toda sessão de trabalho vira sessão AWS, broker gerenciado teria que viver durante dev (viola §3.8) ou perde-se a vantagem de fidelidade, ponto único de falha para todo o trabalho.

**Rationale de vídeo (1 frase):** "Ambientes de propósito único — o loop de desenvolvimento roda local a custo zero e velocidade máxima; a nuvem entra onde ela é insubstituível: os serviços gerenciados que só existem lá. A paridade é estrutural — k3d e k3s são o mesmo Kubernetes — e o que varia entre ambientes é configuração declarada, nunca código."

---

## D2 — Broker: privado na VPC

**Decisão:** o Amazon MQ da entrega é **privado** (`publicly_accessible = false`). Publishers legítimos: os microsserviços na EC2 (via TLS 5671, patch `RabbitMq__UseSsl` — fato provado no Spike 1) e scripts de topologia/teste executados da EC2 via SSH. O ESM alcança o broker por ENIs gerenciadas na VPC. Dev local usa o RabbitMQ local (paridade Fase 2, conforme D1).

**Justificativa:** o Amazon MQ for RabbitMQ **não oferece security group** — um broker público é protegido exclusivamente por credencial, exposto à varredura contínua da internet. A única justificativa para exposição pública (publicar do laptop direto no broker, para iterar na Lambda sem EC2) morreu com a D1: o loop real de iteração da Lambda numa sessão de integração é (1) EC2 já de pé por definição de sessão; (2) deploy via `terraform apply` do laptop (fala com a API AWS, não com o broker); (3) disparo do teste de dentro da VPC — preferencialmente pelo caminho de produção (`POST /api/pedidos` → saga real → `PaymentProcessedEvent`), não por atalho sintético; (4) verificação via CloudWatch do laptop. Aplicação direta do §3.9(b): privado por default; público só com justificativa — e não há justificativa.

**Não-opções conscientes:** público (provado no Spike 1 — vira **fallback documentado**); privado + túnel SSH como decisão arquitetural (é ferramenta opcional de runbook — `ssh -L 5671` —, não arquitetura).

**Hipótese-a-provar (→ §H):** ESM via ENIs na VPC + topologia rodando da EC2 — suportado pela plataforma, não verificado no nosso setup. Provada na primeira sessão da Leva 1 (F2); fallback = modo público provado.

**Nota de método (para o vídeo):** o modo público foi **provado** em spike e o privado foi **escolhido** — decisão informada por evidência, não por medo.

**Rationale de vídeo (1 frase):** "O broker é o sistema nervoso do sistema e a plataforma não oferece security group para ele — então apliquei o princípio 'privado por default, público só com justificativa': como todos os publishers legítimos vivem na VPC e o consumidor serverless a alcança por ENIs gerenciadas, não existe requisito que justifique exposição pública."

---

## D3 — JWT e topologia de acesso: backend privado por construção + validação mantida no serviço

### D3.a — Sub-decisão de rede: integração privada via VPC Link + Cloud Map

**Decisão:** o gateway alcança os backends por **integração privada**: HTTP API → **VPC Link** (ENIs na VPC; sem cobrança própria para HTTP APIs) → **Cloud Map** (namespace `fcg.local`; serviços `users` → `EC2:NodePort-identity` e `catalog` → `EC2:NodePort-catalog`; ~US$0,10/recurso/mês) → EC2. Security group: NodePorts aceitam tráfego **apenas da VPC**; SSH/22 apenas do IP do dev; Grafana/UIs de management via túnel SSH (nunca públicas). Resultado: **não existe caminho de rede da internet até os backends fora do gateway** — o gateway é literalmente a "única porta de entrada" da rubrica F1.

**Justificativa:** revisão, com fato novo, do trade-off "NodePorts publicamente alcançáveis" que o §3.1 aceitara — o fato novo é o custo ~zero do VPC Link para HTTP API combinado ao Cloud Map como alvo sem load balancer. O Cloud Map **não fica no caminho do tráfego**: é registro de descoberta (resolve `serviço → IP:porta`); o tráfego flui direto das ENIs à EC2.

**Não-opções conscientes:**
- **ALB/NLB como alvo do VPC Link:** balancearia um nó único a ~US$16–22/mês, 24/7, sem stop — componente certo para problema inexistente (§3.9a).
- **Proxy reverso/ingress (Traefik, que o k3s traz embutido):** não substitui o VPC Link (proxy exposto só trocaria a porta pública de lugar) e, como complemento, duplicaria em duas camadas o roteamento por path que a rubrica F1 atribui explicitamente ao gateway.

**Camadas de proteção resultantes contra abuso/robôs:** (1) throttle no stage — rate 10 rps / burst 20, ativo desde o primeiro apply (§3.9b), teto de custo e de carga; (2) JWT na borda — 401 sem custo de backend (fato, Spike 2); (3) rede — NodePorts inalcançáveis de fora da VPC; (4) rate limiting de aplicação herdado no identity (429 em rajada — achado do Spike 3). **AWS WAF = não-opção consciente** (~US$5+/mês para uma demo já quadruplamente protegida).

**Hipótese-a-provar (→ §H):** VPC Link + Cloud Map → NodePort no nosso setup, incluindo sobrevivência do **discovery circular do issuer** (rota `/.well-known/{proxy+}`) sob integração privada. Fallback provado: integração pública do Spike 2. Esforço estimado do delta: +2–4h de Terraform/SG.

### D3.b — Validação do JWT: mantida no serviço, por mérito

**Decisão:** o gateway valida na borda (JWT authorizer; fato provado) **e** o catalog mantém a validação criptográfica existente. Delta nos serviços: **uma linha de config** — `Jwt__Issuer` do catalog passa a ser a URL do gateway (consequência universal do issuer circular, registrada no Spike 2); identity ganha o endpoint de discovery + `Jwt__PublicBaseUrl` (trecho spec-ready na nota do spike). Zero mudança de código de validação.

**Ressalvas registradas (a pedido, parte integrante da decisão):**
1. A validação no serviço **não é remendo de rede**: com a D3.a, o backend está oculto por construção; a validação permanece por mérito próprio — a **autorização por role** (admin nos endpoints de escrita) vive no catalog e depende das claims; o custo de validar assinatura com JWKS cacheado é de microssegundos; zero trust por escolha é mais barato que confiança por necessidade.
2. A alternativa (iii) — contexto injetado via parameter mapping, com serviços lendo headers confiáveis — foi considerada **viável** sob a rede privada (o mapping foi provado no Spike 2) e **preterida por cronograma**: trocaria middleware de auth funcionando por refactor + reescrita de testes (~4–8h) às vésperas do gate, sem prêmio de segurança.
3. A opção (i) "só borda" pura não existe para este sistema: o authorizer do HTTP API valida issuer/aud/exp/escopos, não impõe roles arbitrários por rota — remover a validação do catalog exigiria ler identidade de headers injetados, ou seja, recairia na (iii).

**Rationale de vídeo (1 frase):** "A rede garante que só o gateway chega aos serviços — VPC Link e Cloud Map custam centavos e fazem do gateway literalmente a única porta de entrada; os serviços validam o token mesmo assim porque a autorização por role vive neles, o custo de validar é desprezível, e zero trust por escolha é mais barato que confiança por necessidade."

### D3.c — Registro para reavaliação futura: migração para contexto injetado (cenário B)

> **Propósito desta seção:** a validação nos serviços **não é necessária** com a rede da D3.a — ela é a opção de menor custo total *neste ciclo*. A alternativa (contexto injetado) foi avaliada em profundidade em 20/07/2026 e adiada. Esta seção registra a avaliação completa — desenho, custo, prós e contras de ambos os cenários — para que uma reavaliação futura (candidata natural: Leva 3 pós-entrega, junto do EKS) parta de informação, não de memória. Gatilhos legítimos de reabertura: folga real de cronograma; adoção de service mesh ou VPC Link exclusivo com garantia de rede mais forte; ou requisito novo que torne o JWKS-no-serviço um problema operacional real.

**O fato técnico que dimensiona qualquer migração:** não existe "só tirar a validação". O catalog usa as claims do JWT para **autorização** (role admin nos endpoints de escrita), e o JWT authorizer do HTTP API valida issuer/aud/exp/escopos mas **não impõe claims custom (role) por rota**. Remover a validação do serviço = **substituir a fonte de identidade**: o gateway injeta claims via parameter mapping (mecânica provada no Spike 2) em headers (`X-User-Id`, `X-User-Role`, …) e o serviço reconstrói o `ClaimsPrincipal` a partir deles para as policies de autorização continuarem funcionando. Ou seja, o cenário B é o (iii) da deliberação original — "só borda" puro não existe para este sistema enquanto houver autorização por role nos serviços.

**Cenário A — validação mantida no serviço (decisão vigente, D3.b):**

*Como fica:* pipeline de auth dos serviços intacta (Bearer + JWKS); único delta é config (`Jwt__Issuer` = URL do gateway na nuvem; identity local no dev). Custo: **~0h de código**.

*Prós:* zero risco de regressão às vésperas do gate; defesa em profundidade real — se um security group for editado errado numa sessão de Terraform (o erro mais comum de IaC), o serviço continua rejeitando token inválido em vez de aceitar header forjado; **falha barulhenta** (401 visível) em vez de silenciosa; paridade total local×nuvem (o ambiente local sem gateway roda a mesma pipeline com o identity local); testes de integração exercitam o caminho real de produção.

*Contras:* o catalog carrega dependência de runtime da URL pública do gateway para buscar o JWKS (issuer circular) — na subida a frio com gateway/identity fora, a validação falha até o JWKS ser alcançável (mitigado por cache e retry do middleware, mas é acoplamento real); duas implementações de política de auth para manter coerentes (a da borda é declarativa e mínima, mas existe); a redundância em si é uma escolha a defender (defesa registrada na D3.b).

**Cenário B — contexto injetado via parameter mapping (adiado):**

*Como fica:* gateway valida e injeta claims em headers; serviços **não validam token** — um middleware reconstrói o principal a partir dos headers confiáveis; policies de autorização inalteradas na superfície (mesmas policies, outra fonte de claims); a confiança nos headers é garantida exclusivamente pela rede (D3.a: NodePorts só aceitam tráfego da VPC).

*Custo estimado: ~6–10h*, decomposto: parameter mapping no Terraform do gateway (~1h, provado); catalog — trocar middleware Bearer por reconstrução de principal + ajuste de policies (~2–3h); reescrever testes de integração que hoje geram JWT para injetar headers (~2–3h); resolver o ambiente local **sem gateway** — ou middleware dev que fabrica headers, ou modo Bearer mantido condicionalmente por ambiente (~1–2h; a segunda opção mantém os dois códigos vivos e erode o ganho de simplicidade); identity, se incluído no mesmo tratamento (+~1–2h).

*Prós:* serviço mais simples em produção — sem JWKS, sem dependência de runtime da URL do gateway (o acoplamento circular do issuer sai do serviço e fica confinado ao authorizer); um único ponto de política de autenticação no sistema; arquitetura "pura" do padrão gateway-como-perímetro, coerente com a narrativa de confiança-por-rede da D3.a.

*Contras:* a segurança inteira passa a depender de **uma** configuração de SG estar eternamente correta — qualquer coisa que alcance o NodePort forja identidade colocando headers à mão, e o erro que abre essa porta é **silencioso** (nada quebra; o sistema apenas fica vulnerável); divergência local×nuvem no caminho de auth — o que se testa localmente deixa de ser o que roda na nuvem, exatamente o drift que a D1 combate; horas gastas da folga pequena do §Q em código funcionando, com reescrita de testes; ganho externamente **invisível** (rubrica e avaliador não veem diferença).

**Síntese da decisão de adiar (20/07/2026):** B compra elegância conceitual pagando com horas escassas, risco de regressão, divergência de ambientes e um modo de falha silencioso — por um ganho que nenhum observador externo detecta. A troca só se torna racional quando o preço em risco cair (pós-entrega, sem gate na frente) ou quando a garantia de rede subir de patamar (mesh/EKS). Em engenharia de risco: **falha barulhenta > falha silenciosa** — este é o critério que uma reavaliação futura precisa derrubar antes de migrar.

**Resposta pronta para a banca ("por que validar duas vezes?"):** "porque hoje custa zero e falha seguro; a migração para confiança-por-rede está mapeada e custada em ~6–10h neste artefato, e foi deliberadamente adiada para depois da entrega."

---

## D4 — NoSQL: DynamoDB + biblioteca do usuário como read model CQRS

### D4.a — Banco: DynamoDB

**Decisão:** DynamoDB, on-demand, via driver oficial `AWSSDK.DynamoDBv2` (nomeado no enunciado).

**Justificativa:** credenciais via **instance profile** da EC2 — zero access key, zero secret versionado ou injetado (§3.9, proibições); always-free até 25GB e **custo zero parado** — único componente do satélite que existe 24/7 sem ritual de sessão (§3.9c); preserva os 8GB "justos" da EC2 (MongoDB in-cluster adicionaria ~1–1,5GB residentes ao nó que já roda SQL Server + 2×PostgreSQL + LGTM); mesmo Terraform do satélite; sinergia com o item 7 do research (idempotência da Lambda via Powertools+DynamoDB, se adotada na spec da função). Dev local resolvido: `amazon/dynamodb-local` no compose + `ServiceURL` + Testcontainers — o modelo D1 permanece intacto.

**Não-opção consciente:** MongoDB in-cluster — bom banco para o problema do projeto errado: consome a RAM que falta, adiciona secret+StatefulSet+PVC, zero sinergia com o satélite; a "independência da AWS" protegeria um cenário (demo sem nuvem) que não existe desde o Caminho 2.

### D4.b — Caso de uso: formalizar o CQRS latente — biblioteca do usuário como read model

**Decisão:** em vez de domínio novo, **formalizar o padrão que a arquitetura já pratica**: a biblioteca do usuário sempre foi construída por evento (consumer de `PaymentProcessedEvent` credita no PostgreSQL) — é uma projeção event-driven gravada no mesmo banco do write model. A Fase 3 lhe dá o read model que faltava:

- **Write-side: intocado.** PostgreSQL/EF permanece fonte da verdade de tudo, inclusive do crédito de biblioteca (o consumer atual não muda). Respeita o §3.6c à risca — zero rearquitetura da persistência existente.
- **Read-side: novo consumer de projeção** no catalog, com **fila própria** (`payment-processed.fcg-catalog-projections`) no exchange fanout existente (a topologia da Fase 2 foi desenhada para isso — custo zero de infra de mensageria). Mantém no DynamoDB o item desnormalizado: `PK = USER#<id>`, `SK = JOGO#<id>`, com `GameName`, `Price`, `PaymentId`, data — tudo já presente no `PaymentProcessedEvent` v1.1.0 (delta de contratos: zero).
- **Leitura:** `GET .../biblioteca` passa a ler **Dynamo-first** — uma Query por PK devolve a biblioteca desnormalizada, sem join.
- **Propriedades de graça:** `PutItem` idempotente por PK/SK (redelivery não corrompe); fila separada dá retry independente (se a projeção falhar, o crédito na fonte da verdade já aconteceu).
- **Re-projetor:** script/endpoint admin de backfill Postgres→DynamoDB — pequeno, e é ele que habilita a demo de reconstrução ("read model é descartável por design"). Único ponto de design real remanescente para a spec enxuta do catalog.

**Cobertura do módulo da pós (nomeada):** separação comando/consulta com modelos distintos (Aula 1); projeção alimentada por evento com **consistência eventual real e observável** (Aula 4) — compra via gateway → saga corre → biblioteca converge; reconstrução demonstrável a partir da fonte da verdade (Aula 4); Aula 6 já coberta pela saga coreografada da Fase 2.

**Não-opções conscientes:** Event Sourcing no write-side (Aulas 2–3) — exigiria trocar a persistência do agregado, vetado pelo §3.6c; snapshots/versionamento (Aula 5) — sem event store, sem objeto; avaliações de jogos (CRUD ~15–20h ou event-sourced ~20–28h) — domínio inventado para justificar o requisito, mais caro e com menos aderência ao sistema real. A narrativa é honesta: **CQRS com projeção event-driven**, não "ES" inflado.

**Contrato de consistência (→ spec do catalog):** a consistência eventual vira comportamento visível — o GET pode não refletir a compra por alguns segundos; não é bug, é o padrão; a spec crava o contrato e a demo usa isso a favor.

**Esforço:** ~12–18h (consumer de projeção + repositório Dynamo + troca do read path + testes locais + tabela no Terraform) — mais barato que qualquer alternativa de domínio novo, porque agregado, evento e endpoint já existem. Risco de **execução**, não de viabilidade (mecânica inteira testável localmente).

**Rationale de vídeo (1 frase):** "Em vez de inventar um domínio para o NoSQL, formalizei o CQRS que a arquitetura já praticava: a biblioteca do usuário sempre foi construída por evento, e a Fase 3 lhe deu o read model que faltava — uma projeção desnormalizada em DynamoDB, alimentada por um consumer próprio no exchange existente, com consistência eventual observável e reconstrução demonstrável a partir da fonte da verdade."

---

## D5 — Cache Redis: cache-aside na leitura pública do catálogo

**Decisão:** Redis via `IDistributedCache` (mecanismo cravado no §3.6) em **cache-aside** sobre `GET /api/jogos` (listagem — a consulta mais quente e estável) e `GET /api/jogos/{id}` (detalhe). Chaves `jogos:lista` e `jogos:<id>`; miss → PostgreSQL → grava serializado com TTL (~5min); **invalidação nos comandos de escrita** de jogos + TTL como rede de segurança. **Não cacheia**: biblioteca (já resolvida pelo read model D4) nem dado transacional de pedidos/pagamentos (cachear seria erro de design — dizer isso no vídeo vale ponto).

**Divisão de papéis do F4 (a frase que transforma "dois requisitos" em "persistência poliglota"):**
- **DynamoDB** = read model **por usuário**, alimentado por **evento**, consistência eventual;
- **Redis** = cache **compartilhado** do dado público quente, alimentado por **demanda**, consistência por invalidação + TTL.
Dois perfis de leitura, dois mecanismos.

**Onde vive:** in-cluster, `Deployment + emptyDir`, senha via Secret — reaproveitando o padrão da Fase 2 que o notifications deixa órfão (o Redis não sai do sistema: **muda de papel**, idempotência → cache; manifesto praticamente existente no fcg-ops). Cache é descartável por definição: perder conteúdo = misses temporários.

**Não-opções conscientes:** **(b) CQRS read-side em Redis** — descartado por **redundância**, não por fraqueza: a D4 assumiu a narrativa de projeção event-driven com tecnologia melhor posicionada; duplicar o padrão custaria +12–16h comprando risco na semana do gate sem ganho de defesa. **ElastiCache** — ~US$12+/mês para cache que roda de graça no nó, sem requisito que o exija (§3.9a/c). **(c) ES completo** — já descartado no research (§3.6c).

**Demo mensurável:** primeira vs segunda chamada no mesmo endpoint, latência lado a lado **no dashboard do Grafana** — F3 e F4 amarrados na mesma cena do vídeo.

**Esforço:** ~4–8h, tudo testável localmente (Testcontainers com módulo Redis; compose já sobe Redis).

**Rationale de vídeo (1 frase):** "O Redis entrou onde cache-aside é o padrão correto — a leitura pública e quente do catálogo, com invalidação nos comandos e TTL de segurança — deliberadamente distinto do read model em DynamoDB: um é cache de demanda do dado compartilhado, o outro é projeção por evento do dado por usuário; dois perfis de leitura, dois mecanismos, e a melhora de latência aparece ao vivo no dashboard do Grafana."

---

## D6 — Organização de repos

### 6.1 — Repo da função: `fcg-notifications-fn`

Prefixo do domínio preservado (rastreabilidade com o antecessor); kebab-case da convenção; `-fn` mantém o nome neutro de fornecedor (o serviço é "a função de notificações"; Lambda é o runtime da vez). Conteúdo, por exigência literal do enunciado: projeto .NET 10 da função + testes + **Terraform do que pertence à função** — Lambda, ESM, IAM role com inline policy mínima (fato do Spike 1: a managed policy das docs não existe), log group com **retenção 7–14d explícita** (§3.9a), `reserved_concurrency` baixo (§3.9b). Namespace `Fcg.Notifications.Fn.*`. Consome `fcg-contracts` v1.1.0 via GitHub Packages (padrão de auth de CI da Fase 2, `packages: read`).

### 6.2 — Terraform do satélite: `fcg-ops/terraform/`

A rubrica decide o essencial: "configuração do gateway (rotas, políticas) versionada no repositório de orquestração" — e a configuração do gateway **é** Terraform; logo o gateway mora no fcg-ops. Fatiar o resto (MQ, EC2, VPC Link, Cloud Map, DynamoDB) para um repo dedicado cortaria o satélite por uma fronteira conceitualmente inexistente. Diretório `terraform/` irmão dos manifestos k8s: o fcg-ops narra como o sistema sobe **em duas camadas** (satélite AWS via Terraform → workloads via manifestos), e o README central exigido pelo enunciado conta exatamente essa ordem. A tabela DynamoDB (D4) mora aqui — infraestrutura compartilhada consumida pelo catalog; serviços não carregam IaC neste projeto (única exceção: a função, por exigência do enunciado).

**Costura entre os dois roots de Terraform:** estados independentes, **sem remote state cross-reference** — o root da função resolve o broker por *data source* (`aws_mq_broker` por nome) e recebe fila/credencial por variável documentada. Acoplamento por dados, não por estado: cada root aplica/destrói sozinho, como o ritual de sessão (§3.8) exige. Fila e topologia continuam criadas pelo script de topologia rodando da EC2 (D2); o ESM apenas referencia o nome.

### 6.3 — `fcg-notifications` atual: arquivar, nunca apagar

README ganha no topo: "⚰️ Substituído na Fase 3 por `fcg-notifications-fn` (link) — este repo é o worker container da Fase 2, preservado como histórico" — e o repo é **arquivado no GitHub** (read-only, badge visível). Preserva o histórico avaliado da Fase 2, dá ao avaliador a seta explícita de sucessão, e materializa em cena de vídeo o requisito "substituindo o container que rodava continuamente". **Arquivar somente após o gate da Leva 1 verde** — enquanto a função não está provada na nuvem, o worker é o fallback vivo.

### 6.4 — CI: build+test no push; deploy nunca pelo CI

Padrão 3-job da Fase 2 onde couber: no `fcg-notifications-fn`, job de test (xUnit local, sem AWS) e job de package (zip como artifact); Sonar opcional se sobrar folga. **Sem CD para a AWS** — deploy é sempre `terraform apply` humano dentro de sessão aberta e fechada por runbook.

**Explicação para usar na demo (a pedido — o "porquê" do não-CD, em dois argumentos):**
1. **Não é limitação técnica:** OIDC GitHub→AWS resolveria a credencial do pipeline sem access key versionada — o caminho existe e é conhecido.
2. **É disciplina de custo e de ciclo de vida (§3.8/§3.9):** neste projeto, recurso AWS só nasce dentro de uma sessão com abertura (inventário do que está vivo) e fechamento (`terraform destroy` do que não persiste + inventário zerado). Um pipeline que aplica infraestrutura a cada push criaria recursos **fora** desse ritual — exatamente o vetor clássico de custo silencioso em conta pessoal (recursos órfãos que ninguém viu nascer). O deploy humano dentro da sessão é a implementação do princípio "todo recurso tem dimensão, exposição e ciclo de vida deliberados **antes** de existir"; CD entraria num contexto com equipe, ambientes permanentes e guard-rails organizacionais — que é o contexto em que ele pertence.

**Rationale de vídeo (1 frase):** "A função ganhou repo próprio com seu código e sua IaC, como o enunciado exige, e o restante do satélite AWS vive em Terraform dentro do fcg-ops — o repo de orquestração agora conta a história completa de como o sistema sobe, da nuvem ao cluster; o antecessor foi arquivado com a seta de sucessão no README, e o deploy permanece humano por disciplina de custo, não por falta de pipeline."

---

## §H — Hipóteses-a-provar (consolidadas, com dono e fallback)

| Hipótese | Origem | Onde se prova | Fallback provado |
|---|---|---|---|
| ESM alcança broker **privado** via ENIs na VPC; script de topologia roda da EC2 | D2 | Primeira sessão de integração da Leva 1 (F2) — sem spike dedicado: o teste acontece no primeiro apply da Família A em modo privado | Broker público (Spike 1) |
| VPC Link + Cloud Map → NodePort funciona no nosso setup; **discovery circular do issuer** (`/.well-known/{proxy+}`) sobrevive à integração privada | D3.a | Primeira sessão de gateway da Leva 1 (F1) — verificar subnets exigidas pelo VPC Link e registro de IP no Cloud Map | Integração pública (Spike 2) |

Ambas são hipóteses **suportadas pela plataforma** com fallback provado — risco de fricção/horas, não de viabilidade da entrega.

## §Q — Quadro de horas consolidado (pós D1–D6)

| Frente | Estimativa |
|---|---|
| F2 Serverless (Família A, broker privado) | ~15h (mediana) |
| F1 Gateway + VPC Link/Cloud Map + issuer/discovery | ~10–16h (inclui +2–4h da integração privada) |
| Cluster k3s/EC2 (provisionar + runbook) | ~6–10h |
| D4 read model biblioteca (consumer + Dynamo + read path + re-projetor + testes) | ~12–18h |
| D5 cache-aside Redis | ~4–8h |
| F3 Dashboard Grafana | ~3–6h |
| SDD restante (specs + tasks) | ~10–15h |
| Vídeo + relatório | ~10–15h |
| **Total** | **~70–103h** — dentro do orçamento ~60–100h com gate em 31/08; folga pequena mas real; nenhuma frente com viabilidade incerta |

Fixes herdados da Fase 2 (`dataLancamento` timezone; identity-plan §8.1) entram na janela pré-integração F1 (o POST de jogos aparece na demo via gateway) — já contados no SDD/implementação acima.

## §R — Impactos por repositório (mapa para as specs)

| Repo | Delta | Artefato SDD |
|---|---|---|
| `fcg-notifications-fn` (novo) | Função .NET 10 + Terraform próprio (Lambda, ESM, IAM inline, log group c/ retenção, reserved_concurrency); decisão de idempotência (at-least-once vs Powertools+DynamoDB) pendente na spec | Ciclo quase completo (spec + plan) |
| `fcg-catalog` | **Transversal:** patch de broker (abaixo). **Distintivo:** read model biblioteca (consumer de projeção + fila nova + repositório Dynamo + read path + re-projetor); cache-aside Redis; `Jwt__Issuer` → URL do gateway (config); fix `dataLancamento` | Spec enxuta |
| `fcg-identity` | **Transversal:** patch de broker (abaixo). **Distintivo:** endpoint de discovery + `Jwt__PublicBaseUrl` (trecho spec-ready na nota do Spike 2); fix do deadlock do migrate (prioritário — afeta k8s e EC2); fix §8.1 | Seções deste delta |
| `fcg-payments` | **Transversal:** patch de broker (abaixo). **Distintivo:** nenhum | Seções deste delta |

**Delta transversal de broker (aplica-se aos três serviços acima, mesmo shape — Spike 1 provou o patch trivial e uniforme):** código = flag `RabbitMq__UseSsl` → `UseSsl(Tls12)`, uma vez por repo; config = host/porta/credencial do Amazon MQ injetados apenas nos manifestos do ambiente EC2 (alçada do fcg-ops, parametrização k3d×k3s da Leva B); RabbitMQ local inalterado no compose/k3d. Done criteria local sem AWS: build + conexão TLS contra RabbitMQ com TLS habilitado via Testcontainers. Task-molde replicável — uma sessão por repo. **Delta de instrumentação nos três: zero** (fato do Spike 3 — telemetria existente já alimenta o dashboard F3; registrado para evitar task fantasma).
| `fcg-ops` | `terraform/` (satélite: MQ, EC2/SG/Elastic IP, API GW + VPC Link + Cloud Map, DynamoDB); parametrização k3d×k3s dos manifestos; Redis muda de papel; README central em duas camadas; dashboard F3 | Levas aditivas |
| `fcg-notifications` | README de sucessão + arquivamento pós-gate | — |
| `fcg-contracts` | **Zero delta** (v1.1.0 já carrega tudo que a projeção precisa) | — |

## §V — Arquitetura de nuvem (visão consolidada)

```mermaid
flowchart TB
    cliente["Cliente externo"]
    dev["Laptop do dev<br/>terraform · aws cli · SSH (IP restrito)"]

    subgraph aws["AWS us-east-1 · satélite via Terraform (fcg-ops/terraform)"]
        apigw["API Gateway (HTTP API)<br/>JWT authorizer · issuer circular<br/>throttle 10 rps / burst 20"]
        cloudmap["Cloud Map (fcg.local)<br/>users / catalog → EC2:NodePort"]
        cw["CloudWatch Logs<br/>retenção 7–14d"]
        ddb["DynamoDB fcg-biblioteca<br/>on-demand · read model (D4)"]

        subgraph vpc["VPC"]
            vpclink["VPC Link (ENIs)"]
            subgraph ec2["EC2 m7i-flex.large · Elastic IP · SG: NodePorts só VPC"]
                subgraph k3s["k3s"]
                    identity["fcg-identity + SQL Server<br/>+ discovery /.well-known"]
                    catalog["fcg-catalog + PostgreSQL<br/>JWT validado (issuer=gateway)<br/>Redis cache-aside (D5)<br/>projeção → DynamoDB (D4)"]
                    payments["fcg-payments + PostgreSQL"]
                    redis["Redis (cache)"]
                    lgtm["LGTM + OTel<br/>Grafana via túnel SSH"]
                end
            end
            mq["Amazon MQ PRIVADO (D2)<br/>TLS 5671 · só em sessões"]
        end

        esm["ESM (ENIs na VPC)"]
        lambda["Lambda fcg-notifications-fn<br/>.NET 10 · 128MB"]
    end

    cliente -->|"HTTPS + JWT"| apigw
    apigw --> vpclink
    vpclink -.->|resolve| cloudmap
    vpclink --> identity
    vpclink --> catalog
    catalog -.->|"JWKS via URL pública"| apigw
    identity --> mq
    catalog --> mq
    mq --> payments
    payments --> mq
    mq -->|"payment-processed.fcg-catalog"| catalog
    mq -->|"payment-processed.fcg-catalog-projections"| catalog
    catalog -->|PutItem| ddb
    catalog <-->|cache-aside| redis
    mq --> esm
    esm --> lambda
    lambda --> cw
    dev -.->|"SSH / túnel"| ec2
    dev -.->|"IaC / CLI"| aws
```

## §P — Pontos abertos delegados (com dono)

> **Por que esta seção existe:** cada conversa/sessão futura re-estabelece contexto exclusivamente por artefatos materializados. Delegação que vive só na deliberação (chat) não existe para a próxima etapa. Esta lista é o resultado de auditoria do delta contra enunciado (F1–F4 + entregáveis), research §3 e kit — nada aqui é decisão pendente do delta; tudo é design delegado com endereço.

| # | Ponto aberto | O que precisa ser decidido | Dono |
|---|---|---|---|
| P1 | **Tabela de rotas do gateway** | Quais rotas passam pelo JWT authorizer e quais são obrigatoriamente abertas: `/api/auth/*` (login/registro — sem elas ninguém obtém token) e `/.well-known/*` (JWKS/discovery — sem ela o authorizer e o catalog não validam nada); demais rotas protegidas; formalizar que **payments não tem rota pública** (a rubrica F1 roteia só UsersAPI e CatalogAPI — decisão implícita da D3 a materializar) | Leva A (Terraform do gateway) |
| P2 | **Costura de segredos Terraform→k8s** | A credencial do Amazon MQ nasce no root Terraform do satélite e precisa chegar aos Secrets k8s da EC2; definir mecanismo (candidato: output do Terraform → `.env` → `init-secrets.sh`, estendendo o gerador da Fase 2) sem credencial em texto plano versionado (§3.9) | Leva A/B (fcg-ops) |
| P3 | **IAM do instance profile da EC2** | Policy least-privilege para o DynamoDB (ações mínimas na tabela específica, não `dynamodb:*` em `*`) | Leva A (Terraform) |
| P4 | **DynamoDB no ambiente k3d** | Eixo de parametrização que a D1 não previu: no k3d, o catalog usa `dynamodb-local` como Deployment in-cluster ou aponta para a AWS? (Compose já resolvido: `dynamodb-local` + `ServiceURL`) | Leva B (parametrização) |
| P5 | **Escopo completo da spec da função** | Além da idempotência (item 7 do research): comportamento de "envio" de e-mail (real vs log estruturado — herança do worker da Fase 2 a reavaliar); estratégia de erro/retry/DLQ do ESM; shape do handler (iteração do dict-de-listas, decode do envelope MassTransit base64 — fatos do Spike 1); contrato de teste local (o que prova sem AWS × o que só a sessão prova) | Spec `fcg-notifications-fn` |
| P6 | **Re-projetor do read model** | Forma (endpoint admin × script), proteção e done criteria da demo de reconstrução | Spec enxuta do catalog (já apontado em D4.b — reforço com dono) |
| P7 | **Mecanismo de parametrização k3d×k3s** | Overlays/kustomize × envsubst × diretórios paralelos — decidir uma vez, aplicar a todos os manifestos | Leva B (fcg-ops) |
| P8 | **Roteiro do vídeo + relatório** | Ordem de cenas sobre o esqueleto dos seis rationales; fluxo de demo (compra via gateway → convergência da biblioteca → reconstrução → cache no dashboard); relatório PDF/TXT com links | Fechamento |

## Próximos passos SDD (ordem)

1. **Spec da função** (`fcg-notifications-fn`) — ciclo quase completo; resolve idempotência (item 7 do research, com a sinergia DynamoDB da D4.a na mesa).
2. **Spec enxuta do catalog** — read model (contrato de consistência eventual, re-projetor), cache-aside, config de issuer.
3. **Levas aditivas do fcg-ops** — `terraform/` + parametrização k3d×k3s + dashboard.
4. **Tasks** — inputs de sessão independentes (plan mode, done criteria empíricos, não-vazamento como constraint de planejamento), cada hipótese do §H amarrada à primeira sessão da frente correspondente.
