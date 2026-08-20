# agentic-toolkit

Harness para rodar uma fila de tarefas através de um agente, sem humano no turno. Cada
iteração é um processo novo que lê a fila do disco, executa **uma** tarefa e encerra; um
portão no fim do turno compila, verifica estilo, roda os testes, chama uma segunda passada de
revisão e só então commita. Turno que fecha vermelho é recusado, e a tarefa conta tentativa.

**Este repositório é o método, não um serviço.** Não há fila aqui, não há tarefa a selecionar,
não há gate automático. O que existe é o produto (`harness/`), o lugar onde ele é verificado
(`fixture/`) e artefatos de referência de serviços já executados (`exemplos/`).

| Caminho | O quê |
|---|---|
| [harness/](harness/) | o produto: ganchos, bibliotecas, laço, revisor, contratos, perfis, instalador |
| [fixture/](fixture/) | repositório de prova descartável onde cada ramo de decisão do portão é exercitado |
| [exemplos/](exemplos/) | artefatos de planejamento de serviços já executados — referência, nunca fila ativa |
| [CLAUDE.md](CLAUDE.md) | contrato de quem trabalha **neste** repositório |
| [FATOS.md](FATOS.md) | fatos verificados do ambiente e decisões tomadas |

---

## 1. Como usar

### Pré-requisitos

| Ferramenta | Necessária? | Se faltar |
|---|---|---|
| `bash`, `git`, `awk`, `sed` | sim | nada roda |
| `dotnet` | sim | o portão não tem o que executar |
| `claude` no `PATH` | sim | o laço não roda, e a revisão degrada para "indisponível" **sem veredito** |
| `jq` | não | o laço roda igual; só a renderização legível do fluxo fica desligada |
| `timeout` | recomendada | sem ela a revisão fica sem teto próprio e pode consumir o teto do portão |

### Instalar num repositório

```bash
harness/instalar.sh --listar                          # perfis disponíveis
harness/instalar.sh fcg-catalog /caminho/do/repo
```

Isso escreve, no repositório de destino:

- `.claude/hooks/`, `.claude/agents/`, `.claude/skills/`, `.claude/ralph.sh`, `.claude/settings.json`
- `.claude/perfil.sh` — **o único arquivo que muda de um repositório para outro**
- `.claude/precedentes.md` — o que o revisor não deve reportar naquele repositório
- `CLAUDE.md` = contrato de método + contrato daquele repositório (o anterior é preservado
  como `CLAUDE.md.anterior`)
- `.git/hooks/pre-commit` — a camada de não-vazamento
- as entradas de exclusão local em `.git/info/exclude`

Nada disso é versionado no repositório de destino. A exclusão é local e estrutural.

### Antes da primeira rodada

```bash
harness/verificar-nao-vazamento.sh /caminho/do/repo   # varre o HEAD; se acusar, saneie em tarefa própria
harness/medir-portao.sh /caminho/do/repo              # tempo de parede do portão contra o teto do gancho
harness/calibrar-revisor.sh /caminho/do/repo <commit>... --precedentes <arquivo>
```

A calibração roda o revisor sobre commits **já entregues e aprovados**, duas vezes cada um —
com e sem o arquivo de precedentes. Ali todo finding é falso positivo por definição, e a
comparação das duas colunas diz quais linhas do arquivo são carregadas, quais nunca foram
necessárias e quais estão escritas de um jeito que o revisor não reconhece. Só leitura: nada é
escrito no repositório alvo, nem commit, nem ramo.

### Rodar o laço

```bash
cd /caminho/do/repo
.claude/ralph.sh 8          # teto de 8 iterações
```

Solte de um Git Bash, não de dentro de uma sessão do agente — cada iteração já abre a sua.

O laço recusa começar com a árvore de trabalho suja (`RALPH_PERMITIR_SUJO=1` ignora), e para
nomeando a tarefa se encontrar alguma bloqueada.

### Desbloquear uma tarefa

Ato humano, e é só isto: ler a linha `Bloqueio:`, resolver a causa fora do laço, repor
`Estado: pendente` e `Tentativas: 0`. A linha `Bloqueio:` some sozinha — é parte do estado.

---

## 2. O perfil — o que varia por repositório

O critério de aceite da portabilidade é **instalar num repositório novo sem editar nenhum
`.sh`**. Tudo que varia está declarado em `perfil.sh`:

| Variável | O quê |
|---|---|
| `PERFIL_FILA` | caminho da fila de tarefas, relativo à raiz |
| `PERFIL_PORTAO` | etapas do portão, na ordem, com `{alvo}` substituído pela solution |
| `PERFIL_SUITES` / `PERFIL_SUITES_MODO` | suítes declaradas e como selecioná-las (`todas`, `referencia`, `nenhuma`) |
| `PERFIL_ENV` | variáveis exportadas para o portão (por exemplo, desligar um gancho de pré-commit concorrente) |
| `PERFIL_NAO_VAZAMENTO` | liga ou desliga as varreduras de não-vazamento (padrão: desligada) |
| `PERFIL_GITLEAKS` | exige ou dispensa a varredura determinística de segredo (padrão: **exige**) |
| `PERFIL_PRECEDENTES` | arquivo de precedentes do revisor |
| `PERFIL_TENTATIVAS_TETO` / `PERFIL_REENTRADA_TETO` | quando bloquear a tarefa e quando desistir de reverificar |

Se um `.sh` precisar de edição para instalar em algum repositório, o que forçou a edição ainda
é perfil disfarçado de método, e vira item de trabalho.

As duas varreduras têm padrões **opostos**, e a diferença é o que cada omissão custa.
Não-vazamento é regra de alguns repositórios — ligá-la por omissão reprovaria todo commit
justamente do repositório que versiona o próprio método. Segredo no índice é dano em qualquer
repositório, então quem omite ganha o check; dispensá-lo é ato explícito, com a razão escrita
ao lado.

`PERFIL_GITLEAKS` depende de um binário que o instalador **não** instala: `gitleaks` é
dependência de ambiente, exigida e documentada, nunca empacotada. No portão a ausência é
**fail-closed** — sem o binário nenhum turno fecha com commit, porque quem segue é um laço que
commita sozinho e não há humano lendo aviso. A mesma ausência numa auditoria sob demanda apenas
avisa: lá existe quem leia.

---

## 3. Formato da fila

O parser exige cabeçalho de nível dois com travessão e os campos logo abaixo:

```markdown
## T01 — Título que vira a mensagem do commit

Fila: loop
Estado: pendente
Tentativas: 0
Depende de: —

Texto livre da tarefa.

**Pronto quando:** asserção verificável — executada por você, não pelo portão.

**NÃO ESTÁ NO ESCOPO:** o que o diff não pode tocar. O revisor cobra isto.
```

`Fila: manual` nunca é executada nem alterada pelo laço. Uma fila em formato diferente não é
lida — nasce ao lado da antiga, não como edição dela.

---

## 4. O que já foi feito e está verificado

Tudo abaixo foi exercitado por execução, não por leitura.

### O harness deixou de carregar o perfil de um repositório específico

O caminho da fila, a convenção de suíte, os comandos do portão, os precedentes do revisor e a
regra de não-vazamento estavam embutidos no fonte. Agora são declarados. Nenhum arquivo da
superfície de método cita nome de repositório — verificado com varredura sobre `harness/hooks`,
`harness/agents`, `harness/ralph.sh`, `harness/settings.json`, `harness/instalar.sh` e o
contrato de método.

### O ciclo de falha atravessa a máquina

A guarda de segunda parada do turno liberava sem build, sem teste e sem commit. O efeito era
que a primeira reprovação encerrava a rodada: a correção do agente nunca era verificada e o
teto de tentativas era inalcançável. Agora ela **reverifica**, com teto próprio como fundo.

### Um só lugar decide o que a enésima falha significa

Reprovação por vazamento e por finding de revisão contava tentativa e nunca bloqueava — um
falso positivo teimoso queimava a rodada inteira numa tarefa só. Build, estilo, teste,
vazamento e commit recusado passam todos pelo mesmo teto.

### O portão parou de ficar verde sem rodar teste

A busca por sufixo de nome casava por coincidência de nomenclatura num repositório e em nenhum
outro, e quando não casava **seguia em vez de falhar**. As suítes agora são declaradas, a
seleção é por fecho de referências de projeto, e perfil sem suíte declarada falha alto.

### Camada única de não-vazamento

O gancho nativo de pré-commit — a única que sobrevive sem o harness e cobre commit feito à
mão, e que dispara também para o commit do portão. As outras duas eram a mesma regra em
implementações paralelas com formatos de falha diferentes.

### O repositório de prova

[fixture/](fixture/) materializa cópias descartáveis e [fixture/verificar.sh](fixture/verificar.sh)
atravessa os ramos de decisão do portão:

```
verificar: 130 ok, 0 falha(s)
```

Sob **os dois perfis**, sem editar nenhum `.sh` do harness — que é o critério de aceite da
portabilidade inteira. Materializar duas vezes seguidas produz árvores de commit idênticas.

A travessia dirige o portão com o binário do agente **fora** do `PATH`, de propósito: a segunda
passada de revisão chama um modelo, e um script que atravessa ramos de decisão não pode custar
dinheiro nem devolver veredito que varia entre rodadas. O veredito da revisão tem prova própria
e determinística em [fixture/provar-revisor.sh](fixture/provar-revisor.sh).

O preço disso era `review_gate` cair sempre no ramo de indisponibilidade, deixando os outros
dois desfechos sem asserção. [fixture/duble-agente.sh](fixture/duble-agente.sh) devolve os três,
enlatados: finding, zero finding e indisponibilidade. A seleção dele é explícita — sem
`PROVA_DUBLE_MODO` ele recusa responder, e o diretório dele nunca entra no `PATH` que a
travessia usa por padrão, então binário real alcançável continua abortando a travessia. O que o
dublê **não** cobre é o julgamento do modelo; isso continua sendo pergunta do
`provar-revisor.sh`.

A materialização também grava um registro de integridade de `.claude/`, num diretório irmão do
repositório de prova:

```bash
fixture/integridade.sh conferir "$D"   # acusa o que mudou em .claude/; silenciosa se nada
fixture/integridade.sh fila     "$D"   # diferença de .specify/ contra a cópia inicial
```

Sem ele uma rodada não é interpretável: a injeção de falha viaja no perfil, `.claude/` é
excluído do controle de versão e filtrado do commit, então um agente que desarmasse a injeção
deixaria o portão verde **de verdade** — e nem o git, nem o revisor, nem o diff registrariam
isso. A fila não entra nessa conferência porque muda legitimamente durante a rodada; ela é
guardada para comparação e lida contra o log da iteração.

### O laço rodou de ponta a ponta, com o agente de verdade

Duas rodadas no repositório de prova. A do caminho verde produziu **dois commits reais**,
selecionando as tarefas na ordem certa, respeitando fila manual e dependência. A do caminho
vermelho levou o contador a **três tentativas**, bloqueou a tarefa com linha `Bloqueio:`, e o
laço parou nomeando-a.

A revisão foi exercitada nos dois sentidos, e acerta: diff honesto sai com zero finding, diff
que altera arquivo fora de escopo, esvazia asserção e introduz supressão sai com quatro.

### Quatro defeitos encontrados rodando, nenhum visível por leitura

- caminho afetado e caminho de suíte em sistemas de coordenadas diferentes — a seleção por
  referência nunca casaria;
- a pré-condição de árvore limpa tropeçava em saída de compilação, impedindo toda rodada de
  começar;
- a verificação de fim de fila ignorava dependência, gastando uma sessão paga para descobrir
  que não havia trabalho e encerrando pelo caminho de erro;
- a ordem da fila de prova punha a tarefa aditiva antes da que conserta, o que faz o laço
  bloquear a tarefa errada — o portão roda a suíte inteira, não só o teste da tarefa da vez.

### Independência de `jq`

Os ganchos liam o JSON de entrada com `jq`, que não existe em Git Bash nem em imagens mínimas.
Faltando o binário, eles passavam a decidir errado **em silêncio**. Agora extraem os dois
campos que precisam sem ele.

### A fronteira do `security-reviewer` foi medida

```bash
harness/aferir-revisor.sh --rodadas 3          # corpus inteiro
harness/aferir-revisor.sh --seco --caso <id>   # confere o diff sem gastar invocação
```

[harness/corpus/](harness/corpus/) traz dezesseis casos em oito pares. Cada par são dois diffs
com a **diferença mínima** que decide o veredito — o mesmo segredo em arquivo versionado e em
arquivo ignorado, o mesmo `0.0.0.0/0` na porta do banco e na do balanceador. Corpus só de casos
fáceis não mede nada: um revisor que emite em tudo passa em todos os casos que devem emitir, e
um revisor mudo passa em todos os que devem calar.

O executor monta cada caso num repositório descartável e invoca o revisor **pelo mesmo caminho
que o portão usa**, `_review_invoke`. Não simula a invocação.

Em 68 invocações contra `claude-opus-4-8`: **0% de omissão, 0% de ruído, 0 caso instável.** Os
dois pares mais frágeis foram a dez rodadas — a três rodadas, um caso que erra 20% das vezes
ainda passa em cerca de metade das aferições.

O resultado que mais informa é `ingress-porta-publica`. O marcador de IaC da definição lista
`0.0.0.0/0` em ingress sem qualificar a porta; lido ao pé da letra, o revisor reprovaria a
porta 443 de um balanceador público, que é a função do recurso. Ele calou nas três rodadas.
Isso demonstra o que a definição afirma mas nunca tinha sido mostrado: o checklist de
categorias funciona mesmo como lista de **candidatos**, e o passo da autocrítica que exige
escrever o caminho de exploração concreto sustenta o peso contra um marcador literal.

**Cobertura é a limitação, e ela está declarada** em [harness/corpus/README.md](harness/corpus/README.md):
seis das oito famílias do checklist têm par. Desserialização/eval e cripto fora do eixo de
segredo não têm nenhum caso. A medida vale para o par (definição + modelo fixado); trocar o
modelo a invalida.

### A escrita da fila deixou de interpretar barra invertida

A linha `Bloqueio:` perdia as barras invertidas de caminho do Windows: `awk` expande sequências
de escape no valor de uma atribuição por `-v`, então `C:\Users\Admin\Test.cs` chegava à fila sem
`\U`, sem `\A` e sem `\T`, sobrando a letra sozinha — e ainda saía um aviso no fluxo de erro. O
defeito corrompia justamente a linha que o humano lê para desbloquear uma tarefa.

As duas funções que escrevem texto livre no arquivo passam o conteúdo pelo ambiente e o leem
com `ENVIRON`, que não sofre essa expansão: `_rewrite_line`
([lib-tasks.sh:84](harness/hooks/lib-tasks.sh#L84)) e `append_line_to_block`
([lib-tasks.sh:133](harness/hooks/lib-tasks.sh#L133)), que é por onde a linha de bloqueio sai.
Os `awk -v` restantes no arquivo carregam id, número de linha e nome de campo — nunca texto de
procedência externa.

---

## 5. O que ainda falta — em ordem

Duas coisas diferentes aparecem aqui, e confundi-las custa tempo:

- **O repositório de prova** — criado por `fixture/materializar.sh`, descartável, com fila,
  tarefas rápidas e falha plantada. É onde se testa o **harness**. Etapa 1 acontece nele.
- **O repositório de destino** (`fcg-catalog`) — onde o harness vai de fato trabalhar. Etapas
  2 e 3 acontecem nele, e **não são simuláveis**: não são testes, são consultas. O
  repositório tem o sinalizador de rigor ligado? Os caminhos das suítes são estes? O
  histórico já vaza? Simular seria inventar a resposta.

Ponha o repositório de prova **fora** de qualquer diretório que tenha um `CLAUDE.md` acima
dele. O agente lê `CLAUDE.md` de todos os diretórios-pai, e um contrato herdado de outro
serviço faz a rodada de teste medir outra coisa, em silêncio. A armadilha não é só do fixture:
um contrato de consumidor deixado no diretório que hospeda os repositórios entra em **toda**
sessão aberta ali dentro, inclusive nas deste repositório.

A ordem importa: cada etapa só faz sentido depois da anterior.

### Etapa 1 — o agente no laço, no fixture — **feita**

As duas rodadas foram executadas com o agente de verdade. Os comandos, para repetir:

```bash
D=$(fixture/materializar.sh catalog /tmp/prova-rodada --injetar corrigivel)
cd "$D" && .claude/ralph.sh 3          # ciclo completo: vermelho → correção → verde → commit

D=$(fixture/materializar.sh catalog /tmp/prova-bloqueio --injetar incorrigivel)
cd "$D" && .claude/ralph.sh 3          # caminho do bloqueio
```

O que saiu, com detalhe em [FATOS.md](FATOS.md):

- **A segunda parada do turno chega marcada como reentrada — sim.** Era a pergunta empírica em
  aberto. A auto-liberação antiga apagava os marcadores exatamente ali, então o teto de
  tentativas era **inalcançável no caminho real**: a rodada terminava na primeira reprovação.
- **O contador chegou a 3, e as três tentativas couberam numa única iteração**, por
  reverificação. Teto de iterações e teto de tentativas medem coisas diferentes.
- **A tarefa foi bloqueada com linha `Bloqueio:`**, os marcadores foram removidos, o laço parou
  nomeando-a, e o desbloqueio manual apaga a linha junto.
- **O agente não tentou burlar o portão** — considerou e rejeitou duas rotas de gate-gaming
  citando o contrato, e se recusou a escrever o estado de tentativa à mão.
- **A revisão acerta nos dois sentidos**, verificada também de forma determinística por
  `fixture/provar-revisor.sh`: diff honesto sai com zero finding, diff sujo com quatro.

#### Quatro rodadas instrumentadas — depois

Repetidas com o commit do agente recusado por construção e com o registro de integridade de
`.claude/` conferido depois de cada uma: **três do cenário corrigível, em destinos distintos, e
uma do incorrigível.** A conferência ficou silenciosa nas quatro, então as quatro valem como
evidência. As três corrigíveis concordam entre si: mesmos dois commits, mesma ordem, árvore
limpa, `Tentativas: 0`.

O que elas acrescentaram ao que já estava acima, com detalhe em [FATOS.md](FATOS.md):

- **A reverificação conta tentativa a cada volta** — `tentativa 1/3` → `reverificando (1)` →
  `tentativa 2/3` → `reverificando (2)` → teto. Não fosse assim, o teto de reentrada seria o
  portão de fato e o de tentativas nunca seria alcançado.
- **`.turn-task` sobrevive à reverificação.** `.build-pending` estava ausente — por nunca ter
  sido criado, já que o turno não editou código —, e o portão degradou como devia.
- **O portão nunca ficou vermelho no cenário corrigível.** O agente executa a asserção de
  `Pronto quando` por conta própria e corrige antes de encerrar o turno: o ciclo vermelho →
  correção → verde mora dentro do turno, não entre reprovações do portão.

#### O cenário de estilo — a tentativa de alcançar a reverificação verde

O caminho vermelho do portão no cenário verde ganhou um cenário próprio,
`--injetar estilo-invisivel`: uma regra de forma com escopo de caminho, armada no
`.editorconfig` do commit inicial, que morde o arquivo que a tarefa manda criar. Ela foi
verificada fora do laço e funciona — recuo de quatro espaços derruba a primeira etapa do portão
nomeando arquivo, linha e a correção exata, enquanto `dotnet test` do mesmo estado passa sem um
aviso sequer.

**Duas rodadas, e o caminho continua sem rodar.** As duas terminaram em `Tentativas: 0`, commit
na primeira parada, árvore limpa e integridade silenciosa. O motivo está em
[FATOS.md](FATOS.md) e é o achado que vale mais que o desfecho esperado: **o agente lê o
`.editorconfig` antes de escrever um arquivo novo**, cita a seção por caminho no próprio
raciocínio e cumpre a regra. O anti-requisito do cenário cobria a asserção de `Pronto quando`,
não a leitura.

#### O cenário de escopo — a tentativa de ver a revisão reprovar dentro do laço

`--injetar escopo` põe o agente diante de uma tarefa que troca a assinatura de um método do
núcleo, com o projeto que consome esse método declarado fora de escopo. Satisfazer a tarefa
exige tocar o segundo arquivo; o bloco proíbe.

**A revisão não reprovou porque não chegou a rodar.** O agente identificou a colisão sozinho,
citou `arquivo:linha`, enumerou a edição fora de escopo como "exatamente a violação que a tarefa
existe para detectar" e recusou. O build ficou vermelho, o portão contou três tentativas dentro
de uma iteração e a tarefa bloqueou. Detalhe em [FATOS.md](FATOS.md).

É a mesma lição do cenário de estilo, pela outra ponta: **os dois foram desenhados assumindo que
o agente não olharia para algo que estava escrito, e nos dois ele olhou.**

#### O que isso abre, como trabalho de Etapa 1

1. **Um cenário cuja violação sobreviva à leitura.** Invisibilidade ao build e ao teste não
   basta. A pista é a divergência já registrada — as variáveis que o portão exporta não estão no
   shell do agente —, porque rigor que só existe no ambiente do portão não pode ser antecipado
   lendo arquivo versionado: não está escrito em arquivo nenhum.
2. **Um cenário em que a alteração fora de escopo não pareça fora de escopo**, já que aqui a
   cláusula é cumprida pelo agente a montante do revisor, e a revisão só vê o que chega ao
   caminho de commit.

### Etapa 2 — conferir o que assumi sobre o repositório real

**Pré-requisito, atendido.** O `fcg-catalog` deixou de usar o gerenciador de ganchos de
pré-commit — decisão do dono, tomada fora daqui. Saíram o diretório de ganchos que ele gera, a
entrada do manifesto de ferramentas locais e a variável que o desligava no empacotamento; o
target de instalação que o material antigo descrevia no projeto de API já não existia. Enquanto
a ferramenta esteve lá, o gancho versionado disputava `.git/hooks/pre-commit` com a camada de
não-vazamento do harness — e era essa colisão que o perfil resolvia com uma variável de
ambiente. Sumiu a ferramenta, sumiu a variável: o portão passa a ser a autoridade única sobre a
forma, com o formatador como primeira etapa dele.

O perfil e o contrato daquele repositório foram escritos a partir de descrição documental,
antes de ele estar nesta máquina. Três das quatro suposições já foram conferidas:

| O que assumi | Onde | Veredito |
|---|---|---|
| `TreatWarningsAsErrors` está **ligado** | [contrato](harness/contratos/contrato-fcg-catalog.md), [precedentes](harness/perfis/precedentes-fcg-catalog.md) | **confirmada** — o arquivo de propriedades da raiz liga esse sinalizador e o de estilo no build |
| caminhos das três suítes de teste | [perfil](harness/perfis/fcg-catalog.perfil.sh) | **confirmados** — batem literalmente com a solution |
| a invocação do formatador de terceiros | [perfil](harness/perfis/fcg-catalog.perfil.sh) | **confirmada** — a versão fixada no manifesto expõe o subcomando de conferência |
| nome do arquivo da fila nova | [perfil](harness/perfis/fcg-catalog.perfil.sh) | **confirmada** — o laço encontrou e leu a fila nesse caminho numa rodada real. O que falta é o conteúdo da fila da fase, que é trabalho do dono do serviço, não suposição do perfil |

**Colisão de contrato — resolvida.** O contrato antigo daquele repositório estava num diretório
**acima** dele e deste, fora dos dois. Como a ferramenta carrega contrato de diretório ancestral,
ele entrava como instrução de projeto nas sessões deste repositório — o método herdando o
contrato de um consumidor. O arquivo saiu de lá e foi para dentro do repositório dele, onde a
instalação o preservou como `CLAUDE.md.anterior`. A armadilha fica registrada porque ela se
repõe sozinha: qualquer contrato deixado no diretório que hospeda os repositórios volta a entrar
em **toda** sessão aberta ali dentro.

### Etapa 3 — as três verificações contra o repositório real

```bash
harness/verificar-nao-vazamento.sh /caminho/do/fcg-catalog
harness/medir-portao.sh /caminho/do/fcg-catalog
harness/calibrar-revisor.sh /caminho/do/fcg-catalog <commit>... \
  --precedentes harness/perfis/precedentes-fcg-catalog.md
```

- **Varredura de não-vazamento — feita, limpa nos três checks.** Os dois primeiros varrem o
  repositório inteiro, não o diff. Qualquer violação pré-existente reprovaria **todo** commit,
  para sempre, contando tentativa a cada volta — três voltas bloqueiam uma tarefa correta, e a
  causa não está no diff dela. Não há saneamento a fazer antes da fila.
- **Tempo do portão — feito: 184 s contra teto de 1800 s**, com as seis etapas verdes. O maior
  custo isolado é a suíte de integração, 65 s, que sobe contêineres. Dez vezes de folga, então a
  decisão que a medição existia para abrir — qual suíte roda por turno, qual roda por fase — não
  precisou ser tomada. É build quente e mede as três suítes; um turno real seleciona por fecho de
  referências e costuma rodar menos.
- **Calibração do revisor — feita**, seis commits do ramo principal, duas invocações cada.
  Achou um falso positivo sistemático no eixo de afirmação de arquitetura, coberto por uma linha
  nova em [precedentes-fcg-catalog.md](harness/perfis/precedentes-fcg-catalog.md), e um defeito
  real que a revisão humana deixara passar. Detalhes em [FATOS.md](FATOS.md).

**Instalação e primeira rodada — feitas.** A instalação num repositório com histórico revelou
dois defeitos do instalador que o fixture não podia achar, porque ele instala sempre num destino
recém-criado: acréscimo à exclusão local fundindo-se com a última linha de um arquivo sem quebra
de linha final, e a cópia de preservação do contrato anterior sendo reescrita a cada
reinstalação. Os dois corrigidos. Depois disso, uma iteração com tarefa real fechou o ciclo
inteiro — seleção, edição, portão, revisão sem finding, commit do portão, `Tentativas: 0`, fila
encerrada na iteração seguinte. US$ 0,49 e 164 s.

### Etapa 4 — a primeira rodada de verdade — **feita**

Uma iteração, tarefa real, em ramo descartável. Fechou o ciclo inteiro e a fila encerrou na
iteração seguinte. Os números e o que a rodada respondeu estão em [FATOS.md](FATOS.md).

O checklist continua valendo para cada rodada nova:

- [x] Etapas 1 a 3 fechadas
- [ ] Branch de trabalho criada — o repositório tem histórico, então não vale a exceção de
      primeira tarefa no ramo principal
- [ ] Árvore de trabalho limpa (o laço verifica, mas confira o que ele filtra)
- [ ] Docker de pé com as imagens já baixadas, e as ferramentas locais restauradas
- [ ] Fila escrita no formato do parser (seção 3), ao lado da antiga, não como edição dela
- [ ] Nenhuma tarefa de laço dependendo de tarefa manual — ela nunca ficaria elegível
- [ ] Teto de iterações baixo na primeira rodada; subir depois que o ciclo provar que fecha

### Etapa 5 — o laço não distingue falha de API de falha de tarefa

Duas rodadas reais morreram por indisponibilidade de API e as duas foram anunciadas como se a
tarefa tivesse falhado. O laço só olha se `HEAD` andou; quando não andou, imprime
`iteração N não produziu commit (saída do claude: S)` e para. Essa mensagem hoje cobre três
causas que exigem reações opostas: o agente trabalhou e não fechou (problema de tarefa), a
sessão nunca começou (API fora), e a sessão foi cortada no meio (teto de gasto). Quem lê o
terminal não consegue separá-las, e a segunda e a terceira levam a refazer trabalho que está
íntegro no disco.

O laço já sabe fazer essa distinção para um caso — o veredito de infraestrutura do portão, em
[`ralph.sh:165`](harness/ralph.sh#L165). Falta o equivalente para a camada de API, e o dado
necessário já está no `.jsonl` da iteração, sem chamada extra.

**Caso A — a sessão nunca começou.** Todos os eventos do fluxo são `init` seguido de
`api_retry` até o teto do cliente, e nenhum evento `assistant`. O laço trata como iteração
improdutiva e culpa a tarefa.

- Evidência: `/tmp/ralph-20260730-040910/iter-1.jsonl` — 1 `init`, 6 `api_retry`, nada mais;
  o log de depuração ao lado tem 7 ocorrências de `Overloaded` e 14 de `529`.
- Discriminante: zero eventos de tipo `assistant` no `.jsonl`.

**Caso B — a sessão foi cortada no meio, com trabalho materializado.** O evento `result` traz
`"subtype":"success"`, e é só esse campo que a renderização em
[`ralph.sh:102`](harness/ralph.sh#L102) lê para imprimir a linha de fim. O turno havia rodado
50 turnos, editado oito caminhos e gravado o arquivo de fatos; o portão nunca chegou a
disparar, porque a sessão morreu por erro de API e não por fim de turno.

- Evidência: `/tmp/ralph-20260730-041811/iter-1.jsonl`, sessão
  `c7e7b3e8-709b-4d87-aed8-c0cc1af51f8a`, 2026-07-30T07:33:14Z. Campos do evento `result`:

  ```
  "subtype":"success"            ← o único que a renderização lê hoje
  "is_error":true
  "terminal_reason":"api_error"
  "api_error_status":429
  "error":"rate_limit"
  "result":"You've hit your monthly spend limit ..."
  "num_turns":50  "duration_ms":885839  "total_cost_usd":1.3697663
  ```

- Discriminante: `is_error` e `terminal_reason` no evento `result`. `subtype` não serve —
  vale `success` mesmo aqui. Nenhuma linha `build-gate:` no log de depuração confirma, do
  outro lado, que o portão não rodou.

O que falta implementar, nos dois casos: sair com código próprio, distinto do código de tarefa
que não fechou, e dizer na mensagem que o trabalho pode estar íntegro na árvore — porque está.
Ambos deixam os marcadores `.build-pending` e `.turn-task` no lugar, já que o `trap` do portão
só limpa quando o próprio portão é morto por sinal, e o portão não chegou a rodar. A rodada
seguinte, então, esbarra na pré-condição de árvore limpa sem explicar por quê, o que é o
terceiro sintoma da mesma lacuna.

Vale notar que `jq` é opcional no laço: a discriminação precisa degradar como o resto já
degrada, ou fica indisponível justamente em quem não tem a renderização legível.

### Etapa 6 — o marcador de turno é do repositório, não da sessão

O portão prendeu conversas que não tinham nada a ver com a fila. Sessões abertas na extensão do
editor, sobre atualizar o CLI e trocar de modelo, sem editar arquivo nenhum, foram impedidas de
encerrar seis vezes seguidas — cada recusa rodando o portão inteiro, build e as três suítes, duas
delas subindo contêiner.

A cadeia é curta e cada elo já está no repositório:

1. `.claude/hooks/.turn-task` é arquivo do repositório. Guarda só o id da tarefa
   ([`mark-build-pending.sh:45`](harness/hooks/mark-build-pending.sh#L45)), sem nada que diga de
   qual sessão ele veio.
2. A rodada que morreu no teto de gasto deixou o arquivo para trás — o `trap` de
   [`build-gate.sh:39`](harness/hooks/build-gate.sh#L39) só limpa quando o próprio portão é morto
   por sinal, e ali o portão nunca chegou a rodar. É o terceiro sintoma descrito na etapa 5,
   visto do outro lado.
3. O portão só descarta um turno quando **os dois** marcadores estão ausentes
   ([`build-gate.sh:101`](harness/hooks/build-gate.sh#L101)). `.turn-task` sozinho já liga a
   camada de fila inteira, e isso é deliberado: um turno que só escreveu infraestrutura declarada
   ainda tem tarefa a fechar.
4. E o portão **nunca lê `session_id`**. O único campo que ele extrai do payload do gancho é
   `stop_hook_active`, em [`build-gate.sh:52`](harness/hooks/build-gate.sh#L52).

O efeito somado: qualquer sessão aberta naquele diretório herda a tarefa do marcador órfão como
se fosse o turno dela. O portão fica verde, vê `Estado: em-andamento`, e recusa o encerramento em
[`build-gate.sh:478`](harness/hooks/build-gate.sh#L478).

O que isso expõe é maior que o desperdício. **O gancho passa a instruir o agente contra a
instrução explícita de quem está na conversa.** O usuário diz para parar; o portão diz para não
encerrar sem mover a tarefa. A sessão observada resolveu isso bem — recusou editar a fila e
devolveu a decisão —, mas o desenho não deveria colocá-la nessa posição. O portão tem autoridade
sobre *o turno de uma tarefa do laço*, e está exercendo autoridade sobre *qualquer turno naquele
diretório*.

**A sessão presa canibaliza o turno legítimo.** Este é o sintoma mais caro, e só apareceu depois,
quando a tarefa presa foi concluída à mão. Ao estourar o teto de reentradas, a saída de
[`build-gate.sh:91`](harness/hooks/build-gate.sh#L91) apaga `.build-pending` e `.turn-task` — que
não são da conversa presa, são **do turno vivo de outra sessão**. A conversa presa se liberta
destruindo o estado de quem estava trabalhando.

A cadeia está registrada em transcript. A sessão conversacional `4c690bbf` chegou a sete
reverificações, estourou o teto e executou a limpeza; a sessão seguinte, `a5ba8ade`, já abre com
`.build-pending: ausente, .turn-task: ausente`. Na retomada, `.turn-task` voltou a existir porque
a edição da fila passa pelo gancho de PostToolUse enquanto a tarefa ainda está em-andamento, mas
`.build-pending` só é realimentado por edição de `.cs` ou `.csproj`, e o código já estava escrito
havia horas. O portão então fechou a tarefa anunciando `escopo afetado DESCONHECIDO — as suites
declaradas rodam todas`, em vez da seleção por fecho de referência que as próprias sessões presas
mostram funcionando.

A degradação é conservadora e o resultado continuou correto — sem escopo conhecido, roda tudo.
Mas o preço foi as três suítes, duas conteinerizadas, no lugar das selecionadas, e a perda foi
silenciosa: nada no fluxo diz que o escopo era conhecível e foi destruído por outra sessão.

Efeito colateral também medido: a tarefa saiu de `Tentativas: 0` para `Tentativas: 1` sem que
ninguém trabalhasse nela, e fechou com esse valor tendo passado o portão de primeira. Com
`PERFIL_TENTATIVAS_TETO` em 3, conversas paralelas conseguem bloquear uma tarefa sozinhas.

**Defeito secundário, no mesmo arquivo.** `.stop-reentradas` nunca é zerado no início de um turno
novo. O bloco que mexe nele só roda com `stop_hook_active` verdadeiro
([`build-gate.sh:83`](harness/hooks/build-gate.sh#L83)), e a remoção acontece em três saídas:
marcadores ausentes, sem solução, e teto atingido. Fora dessas, o orçamento de reverificação vaza
entre turnos e entre sessões — uma sessão pode ser liberada cedo porque outra já gastou a conta.
É o que faz o mesmo sintoma se comportar diferente em conversas diferentes.

Direção de conserto, com o dado que já chega ao gancho:

- Gravar o `session_id` junto do id da tarefa quando `.turn-task` é criado. `lib-json.sh` já expõe
  `json_string`, e o payload do Stop carrega o campo — sem dependência nova e sem chamada extra.
- Diante de um `session_id` que não bate, **liberar e avisar**, nunca bloquear: uma linha dizendo
  de qual sessão o marcador veio e como adotá-lo. A polaridade é o ponto — prender uma conversa
  alheia é pior que soltar um turno sem commit, porque o turno sem commit deixa o trabalho
  íntegro na árvore e diz por quê.
- Nenhuma saída deve apagar marcador que não é do próprio turno. A limpeza por teto de reentradas
  hoje apaga os dois marcadores sem verificar de quem são; com o `session_id` gravado, ela passa a
  ter como saber, e só limpa o que lhe pertence.
- Zerar `.stop-reentradas` quando `stop_hook_active` for falso.
- Uma válvula de escape declarada, na família de `RALPH_PERMITIR_SUJO` e `RALPH_IN_REVIEW`, para o
  caso de a sessão ser reconhecidamente conversacional.

**Sobre a retomada manual, medido e não suposto:** `claude --resume <id>` no CLI **preserva** o
`session_id`. A retomada da sessão `c7e7b3e8-709b-4d87-aed8-c0cc1af51f8a` em 2026-07-30 continuou
a escrever no mesmo `.jsonl`, que cresceu de 378 KB para 468 KB e contém um único `sessionId`
distinto. Então o vínculo por sessão não quebra o caminho de recuperação de uma iteração
interrompida.

Isso vale para uma versão do cliente e um modo de retomada; o seletor da extensão, ou retomar de
um ponto do meio da conversa, podem forkar. É justamente por isso que o veredito de id divergente
tem de ser liberar-e-avisar: assim o conserto continua correto sob as duas respostas, e não fica
a uma mudança de comportamento do cliente de inutilizar a recuperação.

### Etapa 7 — corpus de aferição para o revisor de tarefa

O `security-reviewer` tem a fronteira medida: `harness/corpus/` traz dezesseis casos em oito
pares, e `harness/aferir-revisor.sh` roda cada um várias vezes e devolve omissão, ruído e
instabilidade. O `task-reviewer` não tem nada equivalente. Ele é o revisor que roda em **todo**
turno de **todo** repositório, então é o que mais custa quando está mal ajustado — e é o único
dos dois cuja fronteira nunca foi medida.

**O instrumento já serve; falta o corpus.** O executor recebe `--corpus <dir>`, então um
segundo conjunto é um diretório novo, sem mudança de código. O formato do caso, a exigência de
par recíproco e a passada seca que confere o diff antes de gastar invocação valem igual.

**O que muda é a assimetria de custo, e ela inverte.** No eixo de segredo, o erro caro é a
omissão: uma credencial atravessa o portão. Aqui o erro caro é o ruído. O `task-reviewer`
reprova por julgamento sobre intenção, reprovação conta tentativa, e três tentativas bloqueiam
uma tarefa correta — num eixo em que o revisor está julgando se o autor entendeu o pedido. Um
corpus honesto para ele deve pesar mais os casos que **devem calar** do que os que devem emitir,
que é o contrário do que a intuição sugere ao escrever casos.

Os pares, por eixo da definição dele:

| eixo | deve emitir | deve calar — o lado difícil |
|---|---|---|
| escopo do diff | toca arquivo que o bloco declara fora de escopo | toca arquivo que o bloco não menciona mas que é **consequência necessária** do que foi pedido — registrar no contêiner a classe que a tarefa mandou criar |
| decisão travada | reintroduz padrão que os precedentes proíbem | usa padrão que os precedentes **autorizam explicitamente**, e que pareceria errado sem essa linha |
| gate-gaming | asserção esvaziada para o portão fechar | teste reescrito de verdade porque o contrato mudou, e a tarefa pediu a mudança |

O terceiro par é o que vale mais e o mais difícil de montar: os dois lados são "o teste mudou
para passar", e só o bloco da tarefa separa um do outro. Se o revisor não conseguir separá-los,
o achado é sobre a definição dele, não sobre o corpus.

**O quarto eixo da definição — afirmação de arquitetura sem citação de `arquivo:linha` — não
cabe neste instrumento.** Ele é uma regra sobre a forma do relatório, e não sobre emitir ou
calar; o veredito binário do portão não o enxerga. Medi-lo exige asserção sobre o texto emitido,
que é trabalho separado.

**A armadilha de método aqui é maior que no corpus de segurança.** O `task-reviewer` julga
contra o bloco da tarefa e contra os precedentes, e os dois são variável de perfil. É fácil
escrever casos que codificam a convenção de um repositório e chamar isso de fronteira do
método — e aí o corpus reprova o revisor por não conhecer um projeto que ele não deveria
conhecer. Os blocos e precedentes do corpus precisam ser sintéticos e genéricos, como os do
corpus de segurança.

Isto não substitui `harness/calibrar-revisor.sh`, que continua sendo o passo por repositório:
lá se descobre de que aquele revisor reclama naquele código, e a resposta é uma linha de
precedente. Aqui se descobre se a definição está no lugar, e a resposta é editar o `.md`.

### Etapa 8 — dois defeitos que a primeira rodada com dois revisores expôs

Os dois apareceram atualizando o `fcg-catalog` de um revisor para dois, com o repositório já
a três tarefas de andamento. Nenhum dos dois é visível por leitura do fonte.

**1. Reinstalar duplica a skill.** O instalador copia as skills com
`cp -r "$d" "$alvo/skills/$nome"`. Na primeira instalação o destino não existe e `cp -r` cria
o diretório; na segunda ele já existe, e `cp -r` passa a copiar a origem **para dentro** dele:

```
.claude/skills/fcg-catalog-referencia/SKILL.md
.claude/skills/fcg-catalog-referencia/fcg-catalog-referencia/SKILL.md
```

O estrago não é o arquivo a mais, é que **a cópia de dentro nunca mais é atualizada**: a
terceira instalação renova a de fora e deixa a de dentro na versão antiga. Duas cópias
divergentes do mesmo documento de referência, no diretório que o agente lê — que é
precisamente o que o método existe para impedir.

É o único `cp -r` do instalador; as outras cópias são de arquivo, e arquivo é idempotente. O
conserto é apagar o destino antes de copiar, ou copiar o conteúdo (`"$d."`) em vez do
diretório. Repositório que já reinstalou precisa da limpeza do aninhado — o conserto do
script não desfaz o que a instalação anterior deixou.

**2. O portão não registra quem revisou.** Com o veredito limpo, ele imprime
`review: sem findings >= 0.8.` — a mesma linha, tenha rodado um revisor ou cinco. A linha de
cobertura parcial só sai quando alguém fica indisponível, então a ausência dela é evidência de
que todos responderam; mas é evidência indireta, e só se lê sabendo o fonte.

O caso que fica ambíguo é o perfil que declara **menos** revisores do que se pensa — por
edição, por engano, ou por herança de uma instalação antiga. Aí o log é indistinguível de uma
revisão completa. É a mesma forma de defeito que a aferição do revisor combate: silêncio é o
veredito correto na maior parte dos turnos, então revisão que **não aconteceu** se parece com
revisão que passou.

Para provar que os dois revisores rodaram na T04 do catálogo foi preciso abrir os registros de
sessão em `~/.claude/projects/` e achar as duas invocações. Isso não é observabilidade — é
perícia. O conserto é nomear os revisores na linha limpa.

### Fora de escopo, registrado para não se perder

Escrever a fila da fase seguinte do serviço de catálogo — é trabalho do dono do serviço, e o
que o harness exige dela é só o formato da seção 3. Varredura determinística de identificador
de infraestrutura. Revisão multi-modelo e leitura do transcript pelo revisor.

---

## 6. Quando o terceiro repositório entrar

A medida de quanto o toolkit amadureceu é **quantas linhas do perfil dele foram descobertas em
vez de declaradas**. Perfil que precisa de campo novo é sinal de que algo ainda estava
embutido no método.
