# Research — FCG Tech Challenge Fase 3 (draft v0.1)

**Status:** draft vivo — decisões cravadas + inclinações + questões abertas alimentadas pelos Spikes 1–3.
**Data:** 17/07/2026 · **Entrega da fase:** 15/09/2026 · **Execução:** solo, ~18–22h/semana estimadas.
**Baseline:** Fase 2 completa (4 microsserviços + fcg-ops + LGTM + saga E2E provada em Compose e k3d). Pendência herdada: vídeo da Fase 2; fixes conhecidos (`dataLancamento` no catalog; fcg-identity-plan §8.1).

---

## 1. Escopo da fase (enunciado)

Quatro funcionalidades obrigatórias: **(F1)** API Gateway como entrada única com validação de JWT (Kong recomendado; Azure APIM/AWS API Gateway opcionais), config versionada no repo de orquestração; **(F2)** NotificationsAPI refatorada para função serverless (Lambda/Azure Function/GCF) acionada por mensagens da fila, código + IaC em repositório próprio; **(F3)** Observabilidade: Opção A (Prometheus+Grafana via manifestos, dashboard com latência/req por status/taxa de erro para UsersAPI e CatalogAPI) ou Opção B (Datadog/New Relic); **(F4)** Persistência poliglota: NoSQL (MongoDB ou DynamoDB, driver oficial) + cache distribuído Redis (`IDistributedCache`/`StackExchange.Redis`). Entregáveis: vídeo ≤20 min, repos atualizados, repo novo da função, README central no fcg-ops, relatório.

---

## 2. Premissas da fase

- **Nuvem: AWS.** Critérios: preferência declarada + empregabilidade (volume de vagas AWS ≫ alternativas no mercado-alvo).
- **Conta: pessoal, Free Plan** (criada 17/07/2026; expira **17/01/2027**; créditos US$100 confirmados + até US$100 por atividades de onboarding). Parede absoluta de custo: Free Plan não gera cobrança — créditos são o limite; conta encerra ao exauri-los.
- **Região única: us-east-1** para todos os recursos.
- **Fase 2 permanece o alicerce:** arquitetura de eventos, contratos, Inbox/Outbox, LGTM e convenções não são renegociados — a Fase 3 adiciona.
- **Regra de não-vazamento mantida** (artefatos SDD/IA fora do versionamento entregável, exclusão estrutural).
- **Trilhas de trabalho:** frente local/cluster e frente AWS são quase independentes — bloqueio em uma não trava a outra.

---

## 2b. Adaptação do fluxo SDD para a Fase 3 (decisão de método)

O fluxo da Fase 2 (Research → System Specify → System Plan → Service Specify → Service Plan → Tasks, por serviço) foi desenhado para **criação** de sistemas. A Fase 3 é **modificação de sistema vivo + anexos** — aplicar o rito completo geraria artefato cerimonial sem conteúdo. Adaptação deliberada, preservando o espírito (decidir antes de construir; registrar o porquê; gates empíricos; não-vazamento) com forma proporcional ao trabalho:

| Fase 2 (criação) | Fase 3 (delta) | Racional |
|---|---|---|
| Research (bibliográfico) | **Research empírico** = este doc + spikes 0–3 | O risco da fase é integração com plataforma externa, não modelagem de domínio — verificação com a mão na AWS vale mais que literatura. Saem daqui decisões de **direção** (nuvem, conta, famílias, princípios §3.9); decisões de **contrato/arquitetura fina** NÃO se decidem aqui |
| System Specify + System Plan | **`system-delta.md` único** | "What" e "how" de um delta cabem num artefato: broker migra, notifications morre, gateway nasce, NoSQL/cache entram, topologia de ambientes (k3d dev × EC2 entrega). É onde se deliberam, com opções e trade-offs (formato 4.x da Fase 2): validação de JWT (§6.2b), broker público×privado, caso de uso NoSQL, papel do k3d |
| Service Specify + Plan (todos) | **Só onde há substância:** função de notificações (repo novo) = ciclo quase completo; fcg-catalog (NoSQL+cache) = spec+plan enxutos; identity/payments (patches TLS, issuer) = SEM spec própria — deltas pequenos já especificados pelos spikes, viram seções do system-delta + tasks diretas; fcg-ops = levas aditivas (formato da Fase 2, já adequado) | Peso proporcional: rito completo p/ greenfield, seção p/ patch |
| Tasks | Formato validado (inalterado) + §3.9 como constraint permanente das sessões AWS | — |

Regra epistemológica reforçada pelos spikes: distinguir sempre **fato de plataforma** (verificado/verificável), **hipótese técnica** (formulada como pergunta até um spike responder) e **decisão de arquitetura** (deliberada no artefato da fase certa, nunca "assumida de passagem"). Toda omissão de artefato do fluxo original é registrada aqui como decisão — não como esquecimento.

**Sequência da leva:** fechar research (Spikes 2 e 3) → `system-delta.md` → specs da função e do catalog → tasks.

### 3.1 Arquitetura de entrega — "Caminho 2": k3s em EC2 + serviços gerenciados AWS

**Decisão:** o cluster de entrega/demo é **k3s numa única EC2** (`m7i-flex.large`, 2 vCPU/8GB — veredito empírico: `t3.large` é bloqueado no Free Plan; `m7i-flex.large` é elegível e foi lançado/terminado com sucesso). Manifestos da Fase 2 rodam quase intactos (k3s = mesmo produto do k3d; storage `local-path` no disco da VM). Kong/LB pagos: desnecessários — exposição via IP público da VM. **Elastic IP** requerido (IP fixo entre stop/start; alvo do API Gateway).

**Justificativa:** entrega a experiência "sistema na nuvem" e habilita o AWS API Gateway (que precisa alcançar os backends), a custo ~5–6× menor e fricção ~10× menor que EKS (sem control plane pago, sem CSI/IRSA/node groups). Vocareum-style kill switch desnecessário: stop/start manual com estado preservado no disco.

**Trade-offs aceitos:** 8GB de RAM justos para o stack completo (SQL Server + LGTM) — mitigação: enxugar LGTM se necessário; nó único sem HA (irrelevante para demo); NodePorts publicamente alcançáveis (mitigar via security group restrito; documentar como trade-off consciente).

**EKS:** rebaixado a **Leva 3 opcional pós-entrega** (aprendizado específico de EKS: IRSA, node groups, CSI). Não faz parte da fase.

### 3.2 F1 Gateway — AWS API Gateway (HTTP API) com JWT authorizer; Kong descartado

**Decisão:** AWS API Gateway (HTTP API) como gateway oficial da entrega, roteando para fcg-identity e fcg-catalog na EC2 (via Elastic IP), com **JWT authorizer nativo** validando tokens via issuer/JWKS (OpenID discovery).

**Justificativa:** (a) o authorizer resolve nativamente o que no Kong OSS exige plugin customizado/chave hardcoded (o plugin `jwt` não consome JWKS — referência: Grupo 30 precisou buildar imagem Kong com `jwt-keycloak`); (b) empregabilidade: AWS API Gateway aparece ordens de magnitude mais em vagas que Kong; (c) coesão: mesma conta/região/IaC do restante do satélite. O enunciado permite explicitamente a alternativa.

**Prova de integração (Spike 2, 19/07 — via real: gateway → EC2 pública, IP:porta não-443):**
- **Issuer: URL https obrigatória** (fail-fast na criação do authorizer; string simples e `http://` rejeitados com `Invalid issuer`). **Padrão issuer circular PROVADO:** issuer = URL do próprio gateway, discovery+JWKS servidos através dele (rota `/.well-known/{proxy+}` aberta); sem loop/timeout. Detalhe p/ debugging: a criação do authorizer não valida o discovery — erro só na 1ª request.
- **`aud` obrigatório e imposto de fato** — e o token da Fase 2 **já traz `aud=fcg`**: delta de emissão ZERO (issuer/audience já eram configuráveis por env).
- **Delta total do identity p/ F1:** um endpoint estático `/.well-known/openid-configuration` + propriedade `Jwt__PublicBaseUrl` (trecho spec-ready na nota do spike); JWKS já existia.
- **Contrato de borda provado:** sem token/adulterado → 401 do gateway **sem tocar o backend** (10 rejeitadas, zero hits no log do identity); `Authorization` repassado **intacto**; claims não viram headers por default, mas parameter mapping `$context.authorizer.claims.*` funciona (provado) — evidência neutra às três opções do §6.2b.
- **Medições:** overhead do gateway ~+210ms (inclui TLS; direta era http puro), authorizer ~+20ms; throttle 10/20 no stage desde o 1º apply; integração HTTP_PROXY p/ `http://IP:porta` sem fricção.
- **Consequência de configuração (qualquer opção do §6.2b):** issuer emitido vira a URL do gateway ⇒ `Jwt__Issuer` dos resource servers (catalog) acompanha — config, não código.

**Trade-offs aceitos:** F1 acoplada à conta AWS (mitigação: IaC reconstrói em minutos; ensaio pré-gravação); "entrada única" é lógica, não física (NodePorts existem — security group mitiga).

### 3.3 F2 Serverless — Família A: Amazon MQ for RabbitMQ + Lambda .NET 10 + Event Source Mapping — **CONFIRMADA POR SPIKE (19/07)**

**Decisão:** o broker do sistema migra para **Amazon MQ for RabbitMQ** (single-instance, piso **`mq.m7g.medium`** — veredito empírico: família t3 inexistente para RabbitMQ nesta conta/região; matriz confirmada via `describe-broker-instance-options`: m5 só 3.13, m7g 3.13+4.2). A NotificationsAPI é substituída por **Lambda .NET 10** (runtime gerenciado desde jan/2026) acionada por **ESM** direto das filas RabbitMQ. Container fcg-notifications, seu Redis de idempotência e seus manifestos deixam de existir.

**Prova E2E (Spike 1, 19/07):** evento real do fcg-identity local (Outbox EF) → Amazon MQ via amqps/TLS → ESM → Lambda .NET 10 → CloudWatch. Fatos medidos que substituem estimativas:
- **Patch TLS spec-ready:** flag `RabbitMq__UseSsl` (default false) → `h.UseSsl(s => s.Protocol = SslProtocols.Tls12)` no host; env `RabbitMq__Port=5671`; sem certificado custom (cadeia Amazon já confiada na imagem alpine). Delta uniforme e trivial para os 3 serviços — a estimativa de ~15h da frente tem folga.
- **Payload ESM capturado** (`payload-capturado.json` + envelope decodificado): raiz `{eventSourceArn, rmqMessagesByQueue}`; chave `"<fila>::<vhost>"`; `data` = base64 do envelope MassTransit completo (`message` = contrato puro); headers AMQP como arrays de bytes; **contrato é dict de LISTAS — a função real itera o batch mesmo com batch-size 1**. O envelope reader está totalmente especificado pela captura.
- **Boot do broker: 11min32s** apply→RUNNING (melhor que os 15–25min estimados) — ciclo apply/destroy por sessão confirmado confortável.
- **Preço: US$0,1367/h** (Pricing API, Single-AZ us-east-1) — ciclo da fase ~40h ≈ US$5,5.
- **Latência publish→log: ~400–600ms em regime** (1ª amostra 1,5s com warm-up do poller) — confortável p/ notificação assíncrona.
- **IAM real:** a managed policy `AWSLambdaMQExecutionRole` das docs **não existe** — ESM exige inline policy mínima (mq:DescribeBroker + GetSecretValue + ec2 de ENI, escopo por ARN; modelo registrado na nota do spike).
- **Endpoint sai em `*.mq.us-east-1.on.aws`** (não amazonaws.com) — relevante p/ proxy/AV e docs.
- **Topologia órfã:** script via management API (443) provado idempotente (PUT upsert; binding não duplica).

**Inbox/Outbox: intocados** — confirmado no spike (Outbox operou normal contra o broker gerenciado).

**Dimensionamento da função:** `memory_size = 128` como baseline (Spike 0 mediu 79MB de uso real no runtime .NET 10; default de 512MB do console é desperdício). Definido via IaC, nunca no console, para evitar drift. Memória escala CPU no Lambda — subir para 256MB só se medição da função real justificar (registrar na spec).

**Custos aceitos (estimativa ~15h total):** TLS/porta 5671 condicionais no MassTransit de 3 serviços + republish; topologia recriável por script (exchanges/filas dos serviços vivos o MassTransit redeclara ao conectar; órfãs são as 2 filas da perna notifications + bindings — script via management API pós-provisionamento); config dupla local×nuvem (ConfigMaps já parametrizam host/porta; adicionar flag SSL); pedágio de boot ~15–25 min por `apply`; parser do envelope MassTransit na Lambda (payload ESM: base64 em `rmqMessagesByQueue`).

**Alternativa B2 (fallback documentado):** RabbitMQ in-cluster intocado + `fcg-forwarder` (consumer MassTransit mínimo → SQS) + trigger SQS→Lambda. ~8h, custo ~US$0, entrega JSON limpo à função. Rejeitada como principal: padrão *messaging bridge* é solução de contorno/migração, não o que se construiria sem restrição de custo; flanco retórico ("substituiu container criando container"). Permanece como rota de fuga se o Spike 1 esbarrar em muro (ex.: incompatibilidade TLS MassTransit×MQ).

### 3.4 Versão do RabbitMQ — paridade local×nuvem (inclinação: 3.13)

**Decisão (promovendo decisão implícita da Fase 2 a explícita):** a Fase 2 fixou `rabbitmq:3-management` sem deliberar versão (default sensato da época). Com o Amazon MQ no desenho, versão vira variável. **Inclinação: 3.13 nos dois lados** (pin local `rabbitmq:3.13-management-alpine` + engine 3.13 no MQ) — paridade elimina eixo de compatibilidade; MassTransit 8.5.10 provado contra 3.13. Contrapartida registrada: série 3.x em fim de vida comunitário (AWS ainda suporta; irrelevante no ciclo). m7g aceita ambas → decisão livre de acoplamento com instância. Confirmar tag local exato (G0) antes de cravar.

### 3.5 F3 Observabilidade — Opção A (LGTM existente) + dashboard novo — **INSUMOS PROVADOS POR SPIKE (20/07)**

**Decisão:** manter LGTM da Fase 2 (supera a Opção A pedida); gap real é **um dashboard Grafana provisionado** com latência, contagem de requisições por status code e taxa de erros, com destaque nomeado para UsersAPI (fcg-identity) e CatalogAPI (fcg-catalog). Logs da função: **CloudWatch Logs** como plataforma centralizada da função (Grafana/LGTM segue sendo a do cluster). Datadog/New Relic descartados (jogariam fora trabalho pronto + dependência de conta externa).

**Fatos do Spike 3 (telemetria real, Compose):**
- Métrica-base única: `http_server_request_duration_seconds_{bucket,count,sum}` (histograma padrão ASP.NET Core/OTel .NET); existe p/ identity e catalog; workers (payments/notifications) não têm — esperado e irrelevante à rubrica.
- **Discriminador de serviço = `exported_job`** (`Fcg.Identity.Api`/`Fcg.Catalog.Api`) — NÃO `job` (=`otel-collector`) nem `service_name` (vazio). Pegadinha do exporter registrada.
- Labels suficientes: `http_response_status_code` completo (200–500) + `http_route` + método. Buckets default (15 fronteiras, 7 ≤100ms) dão p50/p95 úteis — **zero delta de instrumentação nos serviços**.
- **As 3 PromQL da rubrica testadas com valores reais** (registradas na nota; validação E2E via proxy do datasource Grafana `uid=prometheus`).
- **Critério de erro proposto: taxa = só 5xx; 4xx em painel separado** (sessão real: 4xx+5xx daria 56,8% "de erro" vs 7% de 5xx — padrão SRE). Decisão final na spec do dashboard.
- **Entregável concreto:** criar `observability/grafana/provisioning/dashboards/` (provider + JSON) no fcg-ops — hoje inexistente. Delta é 100% fcg-ops.

### 3.6 F4 Cache — Redis via `IDistributedCache` no fcg-catalog (mecanismo CRAVADO; recorte de design EM ABERTO)

**Cravado (research):** o requisito F4 será atendido com Redis via `IDistributedCache` no fcg-catalog, sobre o caminho de leitura do catálogo. O Redis de idempotência do notifications **não conta** e morre com o container (3.3).

**Em aberto (system-delta → spec do catalog):** o *recorte* do cache, num espectro de três formas — registrado aqui porque o módulo da pós "Padrões avançados: CQRS e Event Sourcing" informa a decisão:
- **(a) Cache-aside puro:** `IDistributedCache` decorando as queries existentes + invalidação nos comandos. Piso que cumpre a rubrica; menor esforço; zero mudança de arquitetura.
- **(b) CQRS "simples" com read-side em Redis** (Aulas 1 e 4 do módulo): read models projetados/mantidos em Redis, leitura Redis-first, atualização das projeções nos comandos (ou via eventos de domínio já existentes). Mais narrativa de defesa (conecta pós + fase), custo em design de consistência eventual e invalidação; esforço médio.
- **(c) CQRS + Event Sourcing completo (Marten etc.):** fora de escopo da fase — rearquitetaria a persistência do catalog sem exigência da rubrica; registrado como não-opção consciente.

A deliberação (a) vs (b) acontece no system-delta, considerando: esforço (§7 estima 4–8h para (a); (b) tende a 2–3×), valor de defesa no vídeo, e acoplamento com o caso de uso NoSQL (§6.4 — se avaliações entrarem, o read-side (b) pode projetar dados de duas fontes, o que é elegante mas soma risco).

### 3.7 IaC do satélite AWS — Terraform

**Decisão:** Terraform único para o satélite (Amazon MQ, Lambda+ESM, API Gateway, Elastic IP/security groups, DynamoDB se 4.1 confirmar, Secrets Manager), viabilizando o ciclo apply/destroy por sessão e a Leva 3 futura sem troca de ferramenta. SAM preterido (cobre só a função); Serverless Framework descartado (licenciamento comercial v4).

### 3.8 Guard-rails de custo e disciplina de sessão

**Decisão:** (já implantado) Budget `fcg-budget-25` (US$25, alertas 50/80%); Cost Anomaly Detection ativo (auto). **Runbook de sessão AWS:** abertura = `aws freetier get-account-plan-state` + inventário de recursos vivos; fechamento = `terraform destroy` do que não persiste + inventário zerado (`mq list-brokers`, `ec2 describe-instances`, etc.). Recursos sem "stop" (broker MQ) só existem dentro de sessões de integração. EC2 do cluster: stop/start (estado persiste; EBS ~US$3/mês e Elastic IP ~US$3,6/mês cobram 24/7 — únicos custos contínuos aceitos).

**Modelo de custo do ciclo (~2 meses):** EC2 ~US$5–6 (50–60h) + EBS ~US$6–7 + Elastic IP ~US$7 + MQ ~US$5–6 + API GW/Lambda/SQS/DynamoDB ~0 ⇒ **~US$25–30 dos US$100** — margem confortável.

### 3.9 Princípios transversais de provisionamento — dimensionamento e exposição (regem TODO recurso AWS da fase)

Erros de provisionamento em nuvem custam dinheiro real e são silenciosos. Todo recurso criado — via console, CLI, Terraform ou sessão de agente — passa por três perguntas ANTES de existir:

**(a) Dimensão: qual o menor tamanho que serve?** Right-sizing por medição, nunca por default (precedente: Lambda 128MB medidos vs 512MB default; m7g.medium como piso do MQ, não maior). Defaults de console tendem ao superdimensionado. Vale para: memória de função, tipo de instância, tamanho de EBS, retenção de logs (log groups do CloudWatch sem retenção configurada acumulam para sempre — definir 7–14 dias em tudo da fase), billing mode (DynamoDB on-demand, nunca provisioned).

**(b) Exposição: isso fica alcançável da internet? Por quê?** Default = privado. Público só com justificativa registrada + mitigação explícita + tempo de vida definido. A internet varre IPs e endpoints públicos da AWS continuamente — bots encontram recursos novos em minutos a horas, e serviços cobrados por request/execução expostos sem teto são o vetor clássico de exaustão de saldo. Mapa de exposição da fase:
- **EC2 do cluster:** IP público necessário (API GW → backends). Mitigação: security group nega tudo por default; abre somente o necessário e restrito a origens conhecidas (SSH/22 SÓ para o IP do usuário, nunca 0.0.0.0/0; NodePorts restritos ao API Gateway ou ao IP do usuário; UIs de management — Grafana, RabbitMQ — nunca públicas: acesso via túnel SSH).
- **Amazon MQ público (se usado p/ dev local):** 5671/TLS + senha forte gerada (nunca guest/guest — broker exposto com credencial default é comprometido em horas); vida curta (só sessões).
- **API Gateway:** público por natureza e cobra POR REQUEST. Mitigação obrigatória: **throttling no stage** (ex.: rate 10 rps / burst 20 — ordens de magnitude acima da demo, ordens abaixo de um ataque); rotas protegidas pelo JWT authorizer rejeitam na borda sem custo de backend.
- **Lambda:** nunca criar Function URL sem auth; trigger só por ESM/SQS; `reserved_concurrency` baixo (ex.: 5) como teto de exaustão.
- **Proibições permanentes:** credencial default em qualquer recurso; bucket S3 público; secret em texto plano em user-data ou arquivo versionado.

**(c) Ciclo de vida: como isso morre e o que cobra parado?** Saber ANTES de criar: para (EC2), não para (MQ, Elastic IP, EBS, NAT Gateway), ou é always-free (Lambda, SQS, DynamoDB on-demand). Recursos que não param só existem dentro de sessões, ou com permanência justificada e registrada (EBS + Elastic IP do cluster são as duas exceções aceitas — §3.8).

**Aplicação operacional:** (1) todo input de sessão de agente carrega estas três perguntas como constraint de planejamento — o `terraform plan` é revisado contra elas antes do OK humano; (2) toda nota de evidência lista, por recurso criado: dimensão + exposição + mitigação + ciclo de vida; (3) `default_tags` de projeto em tudo, viabilizando o inventário dos gates de sessão.

### 3.10 Estrutura de levas e gate

- **Leva 1 (rubrica completa):** F1–F4 na arquitetura 3.1–3.7. Gate: verde até **~31/08** (senão, corta-se escopo opcional, nunca rubrica).
- **Leva 2:** polimento + ensaio + vídeo (≤15/09).
- **Leva 3 (pós-entrega, opcional):** EKS como projeto de aprendizado, mesmo Terraform.

---

## 4. Vereditos empíricos — Spike 0 (17/07/2026, parcial)

| # | Verificação | Veredito | Evidência |
|---|---|---|---|
| 0 | Plano/saldo/expiração | FREE ativo · US$100,00 · expira 17/01/2027 | `get-account-plan-state` |
| A | Budget + anomaly detection | `fcg-budget-25` criado; CAD auto-habilitado | console/e-mail |
| B1 | EC2 `t3.large` | **BLOQUEADO** ("not eligible under the Free Plan") | print wizard |
| B1 | EC2 `m7i-flex.large` | **LIBERADO** — lançada `fcg-spike0` (Running) e terminada | console |
| B2 | Amazon MQ | **LIBERADO** — broker RabbitMQ criado (Running) e deletado; família **t3 inexistente** p/ RabbitMQ; m5=3.13; m7g=3.13+4.2; default de rede: *privately accessible* | wizard + `describe-broker-instance-options` + `delete-broker` |
| B3 | Elastic IP | **LIBERADO** — alocado (98.83.205.5) e liberado | console 18/07 |
| B4 | API Gateway HTTP API | **LIBERADO** — `fcg-spike0` criado (stage $default, auto-deploy) e deletado | console 18/07 |
| B5 | Lambda + runtime .NET 10 | **LIBERADO** — função `fcg-spike0` criada com runtime `.NET 10`; editor web não suporta .NET (esperado: deploy via zip/container) | console 18/07 |
| B6 | SQS / DynamoDB / Secrets Manager | **LIBERADOS** — ciclo create/delete provado nos três via CLI | CloudShell 18/07 |
| B7 | CloudWatch Logs | **LIBERADO** — log group `/aws/lambda/fcg-spike0` com invocação (`dotnet:10.v40`, cold start ~612ms, 79MB/512MB) | console 18/07 |

**Conclusão do Spike 0 (18/07):** 8/8 verificações concluídas. Bloqueios encontrados: `t3.large` (contornado: `m7i-flex.large`) e família t3 no MQ (absorvido: `mq.m7g.medium`). Nenhuma decisão do §3 requer revisão. Saldo pós-spike: US$120 (créditos de atividade creditados). Função `fcg-spike0` mantida viva (always-free) como cobaia do Spike 1.

**Spike 1 (19/07) — Família A E2E: CONFIRMADA.** Sessão Claude Code de ~4h, custo < US$0,20 (broker vivo 40min), teardown provado (inventário vazio). Vereditos promovidos ao §3.3; nota de evidência completa em `spikes/nota-evidencia-spike1.md`. Permanências deliberadas: função `fcg-spike0` (agora com handler que loga payload bruto — útil p/ depuração futura) e log group com retenção 7d. Achados de ambiente p/ runbook: Avast intercepta TLS em 3 camadas — exceções necessárias `*.amazonaws.com`, `*.api.aws`, `127.0.0.1` (mTLS terraform↔provider) e `*.on.aws`. Saldo pós-spike: US$139,98.

**Spike 2 (19/07) — Gateway↔identity: VIÁVEL COM DELTAS MÍNIMOS.** Via principal (EC2 real) sem fallback; custo ≈ US$0,05; teardown provado (resta só legado deliberado dos spikes anteriores). Vereditos promovidos ao §3.2; nota em `spikes/nota-evidencia-spike2.md`. Achado colateral: o deadlock do migrate em banco zerado se reproduziu na topologia EC2/compose (mesma causa da Fase 2 k8s; contornado com init one-shot `CREATE DATABASE`) — **o fix app-side pendente no identity agora afeta também a topologia da Fase 3** (reforça §6.8, que sobe de prioridade).

**Spike 3 (20/07) — Métricas: DASHBOARD ESPECIFICÁVEL SOBRE A TELEMETRIA ATUAL.** 100% local (Compose), custo zero, teardown limpo (volumes preservados). Vereditos promovidos ao §3.5: zero delta de instrumentação; 3 PromQL testadas; pegadinha `exported_job` capturada; entregável = provisionamento do dashboard no fcg-ops. Nota em `spikes/nota-evidencia-spike3.md`.

**RESEARCH CONGELADO (20/07/2026).** Spikes 0–3 executados (custo AWS somado < US$0,35); todas as incertezas técnicas da fase resolvidas por evidência. Questões remanescentes do §6 são decisões de arquitetura/design com dono definido: D1–D6 → conversa `F3 · System Delta` (transfer kit em `.specify/fase3/`); demais → specs correspondentes. Alterações a este documento a partir daqui só por fato novo, com registro.

---

## 5. Alternativas descartadas

| Alternativa | Por que descartada |
|---|---|
| **Azure (Functions + Container Apps + KEDA)** — desenho de referência do Grupo 30 | Válido tecnicamente (RabbitMQTrigger aceita broker externo), mas usuário optou por AWS (preferência+mercado). Elo de conectividade broker local↔nuvem ficou não-documentado na referência. |
| **AWS Academy Learner Lab** como conta da fase | Atritos acumulados: sessões ~4h, credenciais rotativas, IAM travado (LabRole), listas de serviço incertas, recursos morrem com a turma. Conta pessoal Free Plan devolve guard-rails, persistência e portfólio. |
| **Kong** (recomendação nominal do enunciado) | JWT/JWKS não nativo no OSS (chave hardcoded ou imagem customizada); nicho em vagas; num desenho já acoplado à AWS, manter dois gateways = trabalho dobrado sem rubrica. |
| **Full AWS com EKS** na fase | Control plane US$0,10/h sem stop + nós + NLB + EBS CSI + IRSA: 5–6× custo e ~10× fricção vs k3s/EC2, comprando zero pontos de rubrica. Vira Leva 3 pós-entrega. |
| **Trigger de RabbitMQ self-managed no Lambda** | Inexistente na plataforma — ESM só aceita Amazon MQ (self-managed = só Kafka). Túnel/exposição não ajudam (ESM recebe ARN, não endpoint). |
| **Família B2 (forwarder→SQS→Lambda)** como principal | Ver 3.3 — vira fallback documentado. |
| **Dual-bus nos produtores (Rabbit+SNS via MultiBus)** | Quebra a garantia do Outbox (segundo publish fora da transação); contamina identity/payments com SDK/credenciais. |
| **`mq.t3.micro` / free tier de 750h do MQ** | t3 inexistente p/ RabbitMQ nesta conta; franquias por serviço não existem no Free Plan atual (tudo queima crédito). |
| **mq.m5.\*** | Só 3.13 e mais cara que m7g equivalente (Graviton é a linha barata). |
| **SAM / Serverless Framework** como IaC | SAM não cobre o satélite todo; SF v4 com licenciamento comercial. Terraform unifica. |
| **Datadog / New Relic (Opção B)** | Descarta LGTM pronto; dependência de conta externa; Opção A já superada pelo existente. |
| **Túnel TCP (ngrok/cloudflared) p/ broker ou serviços** | Frágil/efêmero; e inútil p/ ESM (ver acima). Persiste só como curiosidade da análise Azure. |

---

## 6. Questões em aberto (com dono: Spikes 1–3 e Specify)

1. ~~**Spike 1 — Família A E2E**~~ **RESOLVIDO (19/07):** todos os P1–P6 respondidos com medição — ver §3.3 e nota de evidência em `spikes/`. **Resíduo que migra para a spec da função:** broker `publicly_accessible` **true vs false na entrega** — público serve dev local direto (provado); privado na VPC da EC2 é mais seguro e o ESM suporta ambos (com privado, ESM usa ENIs da VPC e o script de topologia roda da EC2). Decidir no Specify considerando o papel do k3d local (item 5).
2. ~~**Spike 2 — Gateway**~~ **RESOLVIDO (19/07):** P1–P7 respondidos por comportamento real — ver §3.2 e `spikes/nota-evidencia-spike2.md`. Rotas abertas mínimas definidas pela evidência: `/api/auth/*`, `/.well-known/*`, `/health/*`; demais fechadas por JWT.
2b. **Validação de JWT: onde? (decisão de ARQUITETURA — deliberação no system-delta; evidência do Spike 2 coletada, neutra):** **(i) só borda** — 401 sem custo de backend provado; **(ii) dupla** — `Authorization` chega intacto; catalog validaria como hoje (só `Jwt__Issuer` muda p/ a URL do gateway — config); **(iii) contexto injetado** — parameter mapping de claims provado sem tocar serviço. Latência do authorizer (~20ms) não discrimina.
3. ~~**Spike 3 — métricas**~~ **RESOLVIDO (20/07):** inventário completo em §3.5 e `spikes/nota-evidencia-spike3.md`. Achados colaterais p/ specs/vídeo: registro é `POST /api/usuarios` (não `/register`); login usa campos PT (`email`/`senha`); catalog exige token até no GET; **rate limiting ativo no identity (429 em rajada)** — relevante p/ scripts de demo e de tráfego.
4. **F4 NoSQL (Tensão 3) — inclinação DynamoDB** (sinergia conta/Terraform/credenciais via instance profile na EC2; 25GB always-free; driver nomeado no enunciado) vs MongoDB in-cluster (100% local, padrão StatefulSet conhecido). **Caso de uso a decidir:** sistema de avaliações no catalog (slice vertical, mais demo) vs event log de auditoria (consumer novo, mais barato). Decide no Specify, informado pelo B6.
4b. **Recorte do cache Redis (§3.6): cache-aside puro vs CQRS "simples" com read-side em Redis** — decisão de design no system-delta/spec do catalog, informada pelo módulo CQRS/ES da pós; acoplada ao caso de uso NoSQL (item 4). ES completo descartado por escopo.
5. **Papel do k3d local:** permanece ambiente de desenvolvimento (inclinação: sim), com EC2 como integração/demo — formalizar parametrização dos manifestos (StorageClass/Service/host do broker) no System Plan delta.
6. **Organização de repos:** repo da função (`fcg-notifications-fn`?) — estrutura, CI, relação com fcg-ops; destino do repo fcg-notifications atual (arquivar com README apontando o sucessor?).
7. **Idempotência da função:** aceitar at-least-once (defensável p/ e-mail) vs Powertools+DynamoDB (sinergia com 4). Decide no Specify da função.
8. **Fixes herdados da Fase 2** (`dataLancamento`; identity-plan §8.1): janela de aplicação antes da integração F1 (o POST de jogos aparece na demo via gateway).
9. **Cronograma detalhado** (de trás pra frente a partir de 15/09) — fechar após roteiros dos spikes.

---

## 7. Estimativas de esforço (referência p/ cronograma)

Base medida da Fase 2: ~200–230h em ~7,5 semanas (~25–30h/sem). Fase 3 planejada a ~18–22h/sem:

| Frente | Estimativa |
|---|---|
| F2 Serverless (Família A completa) | ~11–21h (mediana ~15h) |
| F1 API Gateway + adaptação issuer/discovery | ~8–12h |
| Cluster k3s/EC2 (provisionar + adaptar runbook) | ~6–10h |
| F4 NoSQL (depende do caso de uso) | ~10–20h |
| F4 Cache Redis no catalog | ~4–8h |
| F3 Dashboard Grafana | ~3–6h |
| Spikes 0–3 | ~8–12h |
| SDD (research/specify/plan/tasks deltas) | ~15–25h |
| Vídeo + relatório | ~10–15h |
| **Total** | **~75–120h ⇒ ~4–6 semanas ao ritmo planejado** — cabe até 15/09 com gate em 31/08 |
