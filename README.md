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
| `PERFIL_NAO_VAZAMENTO` | liga ou desliga as varreduras de não-vazamento |
| `PERFIL_PRECEDENTES` | arquivo de precedentes do revisor |
| `PERFIL_TENTATIVAS_TETO` / `PERFIL_REENTRADA_TETO` | quando bloquear a tarefa e quando desistir de reverificar |

Se um `.sh` precisar de edição para instalar em algum repositório, o que forçou a edição ainda
é perfil disfarçado de método, e vira item de trabalho.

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
3. **A linha `Bloqueio:` perde as barras invertidas de caminho do Windows.** Defeito
   pré-existente na escrita da fila, que passa o conteúdo por `awk -v` e tem os escapes
   interpretados. Atinge o repositório real, e corrompe justamente a linha que o humano lê para
   desbloquear uma tarefa.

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

### Fora de escopo, registrado para não se perder

Escrever a fila da fase seguinte do serviço de catálogo — é trabalho do dono do serviço, e o
que o harness exige dela é só o formato da seção 3. Varredura determinística de identificador
de infraestrutura. Revisão multi-modelo e leitura do transcript pelo revisor.

---

## 6. Quando o terceiro repositório entrar

A medida de quanto o toolkit amadureceu é **quantas linhas do perfil dele foram descobertas em
vez de declaradas**. Perfil que precisa de campo novo é sinal de que algo ainda estava
embutido no método.
