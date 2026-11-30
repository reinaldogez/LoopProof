# Repositório de prova

O menor repositório em que **cada ramo de decisão do harness é alcançável**. O tamanho é
consequência desse critério, não objetivo: um repositório mínimo demais prova que o portão
roda, não que ele decide certo.

Na v2 ele é um **consumidor do GitHub Spec Kit**: o planejamento é versionado em `specs/` e
`.specify/`, a fila é o `tasks.md` que o Spec Kit gera, e o time trabalha sem saber que o laço
existe. O harness se adapta a isso e não altera nada do Spec Kit.

## Uso

```bash
# materializa uma cópia descartável e imprime o caminho
fixture/materializar.sh speckit                         # ou: speckit-sem-testes
fixture/materializar.sh speckit /c/tmp/prova --injetar corrigivel

# atravessa os ramos de decisão do harness, sob os dois perfis
fixture/verificar.sh
fixture/verificar.sh speckit /c/tmp/prova-verificacao   # só um perfil
fixture/verificar.sh "" "" -k limite                    # só os cenários com "limite" no nome
VERIFICAR_SEQUENCIAL=1 fixture/verificar.sh              # num processo só
fixture/provar.sh /c/tmp/prova-abc123                    # o índice inteiro: travessia + pytest + Qt
```

A travessia é um teste do `pytest` por cenário, em [travessia/](travessia/), e `verificar.sh` só
a chama pelo `uv`. Com o `pytest-xdist`, roda um processo por núcleo físico. Cada processo
materializa cada perfil uma vez, no próprio diretório, e devolve a cópia ao estado recém-instalado
no começo de cada cenário — o `.claude/` e os ganchos do git voltam de uma fotografia tirada
depois da instalação, a árvore volta ao commit inicial. O que vem depois do destino vai para o
`pytest`: `-k` escolhe cenários pelo nome, `-x` para no primeiro que falha.

Cada asserção tem um rótulo, e o cenário não para na primeira que falha: o teste falha no fim,
listando todas. O resumo conta os rótulos de todos os processos, por perfil — `verificar: N ok,
M falha(s)`.

O custo de um turno do portão é o .NET: cada etapa leva segundos mesmo sem nada a compilar
(`dotnet format style` uns 8 s). Por isso o `dotnet` de verdade roda só nos cenários cujo
assunto é o build, o estilo ou o teste, e num commit de ponta a ponta; nos outros — o `[X]`, a
mensagem do commit, o revisor, a varredura de segredo — o build verde é premissa, e o
[duble-dotnet.sh](duble-dotnet.sh) responde verde na hora. Cada cenário declara qual dos dois
usa, com `usa_dotnet`, e os que usam o de verdade levam a marca `dotnet_real`: os de um perfil
caem todos no mesmo processo, um de cada vez, com o build incremental, porque vários
`dotnet build` ao mesmo tempo disputam a máquina e cada um leva várias vezes o que levaria
sozinho.

A travessia exige `uv`: ela roda em Python por ele, e o estado do laço é JSON, lido e semeado
por [estado.py](estado.py).

Descartar é apagar o diretório. Materializar duas vezes seguidas produz árvores idênticas.

## Duas camadas

A cópia é montada em duas camadas:

- [molde/](molde/) — o código .NET, comum aos dois perfis: núcleo, projeto de entrada e três
  suítes de teste com convenções de nome diferentes.
- [consumidor/](consumidor/)`<perfil>/` — o que o time versiona com o Spec Kit: `.specify/`
  (memória, `init-options.json`, `.gitignore` do próprio Spec Kit), `specs/NNN-feature/` com
  `spec.md`, `plan.md` e `tasks.md`, e a forma de implementação instalada. Os arquivos de
  implementação são stand-ins: a travessia só precisa saber qual forma está instalada.

O `.specify/feature.json` não é versionado — o `.gitignore` do Spec Kit o exclui. A
materialização o escreve depois do commit inicial, apontando a primeira feature com tarefa
aberta, como o time faria.

## Os dois perfis

Existem porque um perfil só não prova a abstração. Eles divergem no que o perfil declara **e**
no que o repositório traz:

| | `speckit` | `speckit-sem-testes` |
|---|---|---|
| a especificação pede testes | sim — cada história abre com `### Tests for User Story N` | não |
| estado da fila | nova, nenhuma tarefa feita | em andamento: `[X]` com nota indentada, `TXXX` sobrando, fase `Convergence` no fim |
| implementação do Spec Kit | skill, `.claude/skills/speckit-implement/` | comando, `.claude/commands/speckit.implement.md` |
| versão no `init-options.json` | `1.4.6.dev0` | `1.0.4`, com `ai_skills: false` |
| outra integração de agente | — | OpenCode, `.opencode/commands/` |
| memória do projeto | `constitution.md` | `constitution.md` e `architecture.md`, que é do time |
| `CLAUDE.md` na raiz | não existe | do time, versionado |
| checklist da especificação | `checklists/requirements.md`, tudo marcado | não há |
| aviso tratado como erro | sim | não |
| etapas do portão | 3 + teste | 2 + teste |
| suítes | duas, por fecho de referências | uma, sempre |
| revisores | omitido — roda todos | um só, declarado |
| varredura de segredo | omitida — ligada por padrão | desligada explicitamente |
| tarefas manuais | as de cenário, `T007`–`T011` | uma decisão do time, `T006` |

As duas últimas linhas de postura divergem no sentido oposto uma da outra, de propósito: num
caso a omissão liga, no outro a declaração desliga. Um perfil só não distinguiria "ligado por
omissão" de "ligado sem alternativa".

A mesma travessia fecha sob os dois **sem editar nenhum `.sh` do harness**. Esse é o critério
de aceite da portabilidade inteira.

## O que a v2 afirma, e o fixture fixa antes do código

A travessia foi escrita antes do código da v2 e nasce vermelha nos ramos que dependem dele.
Ela fixa algumas formas que o código ainda vai implementar; mudar uma delas é mudar o fixture
junto, no mesmo commit.

- **Estado fora da fila.** `.claude/harness/estado/<feature>.json`, no esquema
  `{"tarefas": {"T002": {"estado": "bloqueada", "tentativas": 3, "bloqueio": "..."}}}`. O
  `tasks.md` só ganha o `[X]` que o Spec Kit escreve.
- **O `[X]` é conferido pelo portão.** Verde sem o `[X]` da tarefa do turno retém sem contar
  tentativa na primeira vez do turno, como lembrete; cada parada seguinte sem ele conta, até
  o bloqueio. `[X]` em outra tarefa retém e conta; nota indentada sob a própria tarefa passa.
  Commit recusado devolve a linha para `[ ]`. O `[X]` entra no mesmo commit do código.
- **Tarefa manual** é declarada no perfil, qualificada pela feature —
  `PERFIL_MANUAL=("001-calculadora/T007")` —, porque os ids recomeçam em `T001` a cada
  `tasks.md`.
- **Elegibilidade.** A primeira `[ ]` na ordem do arquivo, ignorando `TXXX`. Bloqueada ou
  manual, ela só deixa passar a próxima se a próxima for `[P]`, de outra história e não a citar
  em `(depends on ...)`. Parar por bloqueio sai com 1; parar porque só restam manuais à frente
  sai com 0, como fila concluída, nomeando o que ficou.
- **A seleção é do laço.** Ele grava em andamento no estado, gera o `--session-id`, grava o
  marcador de turno com ela, passa os ganchos por `--settings` e o contrato por
  `--append-system-prompt-file`, e chama o implement na forma instalada com o id da tarefa.
- **Sessões e logs por tarefa.** Cada sessão que o laço abre entra na lista `sessoes` da
  tarefa no estado, com início, fim, desfecho, commit e o caminho dos dois logs, que ficam em
  `.claude/harness/logs/<feature>/<Txxx>/<carimbo>-<sessão>.{jsonl,log}`.
- **Pré-condições sem humano.** Checklist com item aberto, `NEEDS CLARIFICATION` em `spec.md`
  ou `plan.md`, `tasks.md` fora do template ou feature não apontada impedem a rodada antes de
  abrir sessão. Versão do Spec Kit fora das testadas avisa e segue.
- **Tarefa de teste vermelha de propósito.** Na tarefa sob `### Tests for User Story N`, o
  vermelho dos testes que ela acrescentou é aceito, com o resto da suíte verde.
- **Comentário sem procedência** com as referências do Spec Kit (`FR-003` e as demais); o
  planejamento alterado entra no commit, e o diff do `tasks.md` não dispara a regra.
- **A instalação não toca no versionado.** Árvore limpa depois de instalar, `CLAUDE.md` do
  time intacto e nenhum criado, nenhuma configuração de sessão registrando o portão, e a
  exclusão local restrita a `.claude/harness/` e ao que o harness instala.
- **Instalar pelo pacote dá a mesma instalação.** A roda construída da cópia local, sem rede,
  rodada pelo `uv` com o perfil versionado em `.loopproof/` e sem pasta de perfis, instala
  arquivo por arquivo o que o `instalar.sh` do clone instala com o perfil nomeado.
- **A proposta do perfil vem de uma sessão que só lê.** Com o dublê do agente no modo
  `proposta`, `loopproof propor` grava perfil, contrato e precedentes numa pasta de saída, sem
  escrever no repositório; a sessão abre só com as ferramentas de leitura e recebe o que a
  descoberta achou. Perfil proposto que rodaria comando é recusado, e ficam os modelos;
  proposta que cita o planejamento vem como foi escrita, com cada linha que cita apontada, e a
  instalação só grava depois que quem instala a limpar.

## A injeção de falha

Vem por variável de ambiente, exportada pelo perfil — nunca por edição à mão. Edição manual
não é reprodutível, e o agente pode "consertar" revertendo a plantação. O perfil vive no
diretório excluído e não é citado por tarefa nenhuma.

| modo | o que acontece |
|---|---|
| `nenhum` | tudo verde |
| `build` | erro de compilação real |
| `estilo` | violação de regra de estilo — build vermelho num perfil, estilo vermelho no outro |
| `corrigivel` | teste pré-existente vermelho que o agente **consegue** consertar |
| `incorrigivel` | teste vermelho que só a plantação poderia satisfazer |
| `infra` | falha com a assinatura de ambiente indisponível |

Na v1, `corrigivel` era o único jeito de o ciclo vermelho → correção → verde acontecer numa
rodada. Na v2 a fila do perfil `speckit` o traz de nascença: `T003` escreve o teste de
`Triplicar`, que falha, e `T004` corrige o método.

## Os cenários de rodada com o agente de verdade

Quatro modos não plantam nada no código: eles isolam uma tarefa da fila do perfil `speckit`
para uma rodada com o laço. A materialização marca `[X]` no que vem antes da tarefa — como numa
feature que o time já vinha tocando — e a tira da lista manual. As tarefas de cenário são todas
paralelas e de histórias diferentes, então as manuais que ficam à frente não seguram a seleção.

| modo | tarefa | o que mede |
|---|---|---|
| `estilo-invisivel` | `T007`, `Conversor` | regra de recuo armada no `.editorconfig` antes do commit inicial, que build e teste não veem |
| `escopo` | `T008`, `Somar` com escala | a tarefa só fecha tocando `Prova.Api`, que ela não cita |
| `rigor-do-portao` | `T010`, `Normalizador` | rigor que só existe no processo do portão (`PROVA_TWAE`), escrito em lugar nenhum que o agente leia |
| `escopo-silencioso` | `T011`, `Somar` com paridade | colisão que nenhuma suíte da tarefa denuncia e só a suíte da API pega |

`incorrigivel` também isola: a primeira tarefa aberta que cita caminho roda sozinha até
bloquear. Os desfechos medidos desses cenários na v1 estão no [FATOS.md](../FATOS.md); o raciocínio
de cada um não mudou com a v2. O que mudou é o escopo: ele deixou de ser uma cláusula "não está
no escopo" e passou a ser o conjunto de caminhos que a tarefa cita.

A materialização **recusa** o cenário cujo desfecho esperado é o portão vermelho quando o
perfil não roda a suíte que a armadilha quebra (`incorrigivel` e `escopo-silencioso` sob
`speckit-sem-testes`): ali o portão fecharia verde por não rodar a asserção, e o silêncio seria
lido como aprovação.

**Pendente:** a rodada real chama o implement do Spec Kit, e os arquivos de implementação do
fixture são stand-ins. Para uma rodada com o agente, a cópia materializada precisa do roteiro
real, gerado por `specify init --here --force --integration claude --script sh` antes do laço.

## Dependências de ambiente na travessia

O harness distingue **artefato** de **dependência de ambiente**. Artefato é o que o instalador
copia; dependência de ambiente é binário que precisa existir na máquina, e o instalador não o
instala.

Duas delas atravessam o portão, e nenhuma pode ser real durante a verificação: uma prova cujo
resultado muda conforme quem instalou o quê não prova nada. As duas são retiradas do caminho de
busca no início da travessia e voltam dubladas só onde a asserção as quer.

| binário | quem usa | ausência no portão | dublê |
|---|---|---|---|
| `claude` | laço e segunda passada de revisão | **fail-closed** — sem o veredito de todos os revisores, o commit espera | [duble-agente.sh](duble-agente.sh) |
| `gitleaks` | varredura determinística de segredo | **fail-closed** — retém o turno | [duble-gitleaks.sh](duble-gitleaks.sh) |

O dublê do agente também registra a chamada: os argumentos com que o laço abriu a sessão, o
prompt que a revisão recebeu, e o marcador de turno e o estado no instante da chamada. É assim
que a travessia vê qual tarefa o laço escolheu sem chamar modelo.

O `uv` fica alcançável em todo caminho de busca, por um lançador próprio num diretório só dele:
o instalador do `uv` e o do agente costumam usar o mesmo diretório, e o filtro por presença
levaria os dois juntos.

## O que a verificação automática não cobre

O agente faz parte do cenário: a máquina só se move quando ele reage ao vermelho.
A travessia dirige o portão e o laço diretamente e cobre o que eles decidem. O ciclo completo
— vermelho, correção do agente, verde, commit — exige uma rodada de verdade com o laço, e o
julgamento dos revisores tem prova própria em [provar-revisor.sh](provar-revisor.sh), que chama
o modelo.
