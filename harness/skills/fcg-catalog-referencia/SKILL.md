---
name: fcg-catalog-referencia
description: Referência operacional do serviço de catálogo — tabela de endpoints REST e seus códigos de status, sinalizadores de migração e seed, health checks, observabilidade (endpoint OTLP, sink de log, nome de serviço), empacotamento em imagem de contêiner, e comandos de build, teste, formatação e migração. Invocar quando a tarefa tocar rota, controller, seed, health, telemetria, Dockerfile, ou quando for preciso rodar um comando do dia a dia do repositório. Não invocar para regra de arquitetura, convenção de domínio ou portão de conclusão — isso está no contrato.
---

# Referência operacional — `fcg-catalog`

Material de consulta sob demanda. Nada aqui é regra permanente de arquitetura: o que é regra
está no contrato do repositório.

## Endpoints REST

| Verbo / rota | Acesso | Status |
|---|---|---|
| `POST /api/jogos` | AdminOnly | 201 |
| `GET /api/jogos` | autenticado | 200 |
| `GET /api/jogos/{id}` | autenticado | 200 / 404 |
| `PUT /api/jogos/{id}` | AdminOnly | 200 / 404 |
| `PATCH /api/jogos/{id}/desativar` | AdminOnly | 204 / 404 |
| `POST /api/pedidos` | autenticado | **202** |
| `GET /api/pedidos/{id}` | baseado em recurso (dono ou Admin) | 200 / 403 / 404 |
| `GET /api/biblioteca/{usuarioId}` | dono ou Admin | 200 |

Controllers finos: atributo de controller de API, rota em kebab, rate limiting fixo, tipos de
resposta declarados, use cases por primary constructor. O erro sobe ao middleware — o controller
não traduz exceção.

## Autenticação — parâmetros concretos

Validação de token por JWKS direto, apontando ao endpoint de chaves do serviço de identidade,
**não** por discovery OIDC: aquele serviço não expõe documento de configuração. Parâmetros:
mapeamento de claims de entrada desligado, claim de nome igual a `sub`, claim de role igual à
padrão da plataforma, tolerância de relógio de 30 segundos. Falha rápida no startup se faltar
URI do JWKS, issuer ou audience.

## Seed e sinalizadores do Job

Seed é reference data — catálogo inicial da plataforma, não dado de desenvolvimento. É
idempotente por presença: se a tabela de jogos está vazia, cria os jogos-semente pela factory do
agregado, intocada, com identificador gerado internamente; senão, no-op.

O conjunto-semente **deve** ter pelo menos um jogo acima e um abaixo do limiar de simulação do
pagamento, para que os ramos aprovado e rejeitado sejam demonstráveis.

Os sinalizadores `--migrate` e `--seed` são independentes e combináveis, lidos antes de subir o
host web; a ordem migrate-depois-seed é forçada no código; ao terminar, o processo retorna sem
subir o host. Boot normal não migra nem semeia. O mesmo binário serve à API e ao Job.

## Health checks

- `/health/live` — liveness, só self.
- `/health/ready` — readiness é **só** o banco relacional. O broker fica **fora** do ready: a
  Outbox desacopla, então com o broker caído o pedido ainda é criado e o evento fica seguro. O
  check do bus é removido da tag de readiness explicitamente.
- `/health` — agregado, informativo.

## Observabilidade

- Endpoint OTLP pela variável oficial `OTEL_EXPORTER_OTLP_ENDPOINT`, lida diretamente e não por
  seção de configuração. Exporta traces e métricas.
- Push direto de log para o agregador, ligado pela chave de URL correspondente.
- O identificador de log é uma **label do stream** no sink, não uma propriedade estruturada —
  senão a consulta por label não resolve no painel.
- Tudo é condicionado à configuração: sem o endpoint OTLP os exporters não sobem; sem a URL do
  agregador o sink não liga. Isso permite rodar local sem a stack. Console sempre presente.
- A biblioteca de mensageria entra como source e meter da telemetria e propaga o identificador de
  trace nos headers do broker, encadeando o trace da publicação ao consumo no outro serviço.

## Empacotamento

- Imagem multi-stage, SDK para build e runtime enxuto para execução, entrypoint no assembly da
  API.
- O restore do pacote de contratos exige token mesmo sendo público. Usar montagem de segredo do
  builder e atualizar a fonte de pacotes com o token antes do restore. **Nunca** por argumento ou
  variável de ambiente de build, que vazariam na imagem. A configuração de pacotes versionada fica
  sem credencial.
- **Sem stage de migração** — os sinalizadores de migrate e seed são argumentos de runtime do
  mesmo binário.
- Exclusão de arquivos da imagem é sempre estrutural, por cópia seletiva de diretório, nunca por
  exclusão nominal.

## Comandos

```bash
# build / testes
dotnet build
dotnet test
dotnet test tests/Fcg.Catalog.Tests.Unit
dotnet test tests/Fcg.Catalog.Tests.Integration   # exige Docker

# formatação
dotnet csharpier check .
dotnet format
dotnet format --verify-no-changes

# migrations
dotnet ef migrations add <Nome> -p src/Fcg.Catalog.Infrastructure -s src/Fcg.Catalog.Api
dotnet ef database update -p src/Fcg.Catalog.Infrastructure -s src/Fcg.Catalog.Api

# rodar a API local
dotnet run --project src/Fcg.Catalog.Api

# aplicar migrate + seed
dotnet run --project src/Fcg.Catalog.Api -- --migrate --seed

# imagem com restore autenticado do contrato
DOCKER_BUILDKIT=1 docker build --secret id=gh_token,src=<arquivo-com-token> -t fcg-catalog .
```

## Tooling local

`csharpier` vem do manifesto de ferramentas locais e exige restauração de ferramenta antes do
primeiro uso. Falha de restauração é infraestrutura, não código: o remédio é restaurar as
ferramentas, nunca contornar a verificação de formato.

Não há gancho de pré-commit versionado. O portão é a autoridade única sobre a forma, e por isso
a verificação de formatação é uma etapa dele.
