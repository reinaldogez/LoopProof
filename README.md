# LoopProof

**Um agente de IA que programa sozinho, uma tarefa por vez, e um portão que não deixa entrar
no histórico do projeto nada que não tenha provado que funciona.**

## Sumário

**Para entender o projeto** — sem precisar programar, em poucos minutos de leitura:

- [O problema](#o-problema)
- [Como funciona](#como-funciona)
- [E se o time não quiser o portão](#e-se-o-time-não-quiser-o-portão)
- [Por que confiar no resultado](#por-que-confiar-no-resultado)
- [O que ele ainda não faz](#o-que-ele-ainda-não-faz)

**Por dentro** — como o portão e a auditoria decidem, e quem são os agentes:

- [O portão por dentro](#o-portão-por-dentro)
- [A auditoria de segurança](#a-auditoria-de-segurança)
- [Os agentes, um por um](#os-agentes-um-por-um): o que implementa, os dois revisores, os três
  eixos da auditoria, o consolidador e [o arquivo de precedentes](#o-arquivo-de-precedentes)

**Para usar** — quem vai instalar num repositório e rodar o laço:

- [O que precisa existir antes](#o-que-precisa-existir-antes)
- [Instalar e soltar a primeira rodada](#instalar-e-soltar-a-primeira-rodada)
- [O perfil versionado, para o time revisar](#o-perfil-versionado-para-o-time-revisar)
- [O que fica no repositório, e como tirar](#o-que-fica-no-repositório-e-como-tirar)
- [Em que branch o laço commita](#em-que-branch-o-laço-commita)
- [Trabalho à mão junto do laço](#trabalho-à-mão-junto-do-laço)
- [Rodar pelo terminal](#rodar-pelo-terminal)
- [A janela, aba por aba](#a-janela-aba-por-aba)
- [Desbloquear uma tarefa](#desbloquear-uma-tarefa)
- [O perfil: o que varia por repositório](#2-o-perfil--o-que-varia-por-repositório)
- [A fila: o `tasks.md` do Spec Kit](#3-a-fila-o-tasksmd-do-spec-kit)

**Para quem mantém o LoopProof:**

- [O que há neste repositório](#em-detalhe)
- [Histórico da v1](#4-histórico-da-v1)
- [Quando o próximo repositório entrar](#5-quando-o-próximo-repositório-entrar)

## O problema

Agentes de código, como o Claude Code, já conseguem trabalhar horas sem ninguém olhando. O
problema é o que eles entregam quando ninguém confere: tarefa dada como pronta com teste
quebrado, mudança fora do que foi pedido, senha esquecida no código. Quem planeja com o
[GitHub Spec Kit](https://github.com/github/spec-kit) já tem o trabalho dividido em tarefas
pequenas e bem descritas; falta quem execute essa lista sem supervisão sem que a qualidade
caia. O LoopProof é essa peça: executa a lista e confere cada tarefa antes de ela virar
parte do projeto.

## Como funciona

```mermaid
flowchart LR
    A["Lista de tarefas<br/>do Spec Kit"] --> B["Próxima tarefa"]
    B --> C["Sessão nova do Claude Code:<br/>/speckit-implement só desta tarefa"]
    C --> D{"O portão<br/>confere"}
    D -- "tudo passou" --> E["Commit"]
    D -- "algo falhou" --> C
    D -- "3 reprovações" --> F["Tarefa bloqueada,<br/>espera uma pessoa"]
    E --> B
```

1. **O time planeja como já planeja**, com o Spec Kit: especificação, plano técnico e a lista
   de tarefas.
2. **O LoopProof pega a próxima tarefa e manda o próprio Spec Kit implementá-la.** Ele abre
   uma sessão nova do Claude Code que chama o `/speckit-implement`, o mesmo comando que o time
   usaria à mão, restrito a essa tarefa só. Cada tarefa começa com o contexto limpo: o
   implement lê o plano e o código como estão agora, e a conversa da tarefa anterior — as
   tentativas, os erros, as hipóteses descartadas — não ocupa a memória de trabalho do modelo
   nem puxa a decisão seguinte para o mesmo engano.
3. **Quando o agente diz que terminou, um portão automático confere o trabalho:** compila,
   confere o estilo do código, roda os testes, procura senha ou chave esquecida, mede o tamanho
   da mudança e pede a dois revisores — outros agentes de IA, com outra função — que leiam o
   que mudou: um compara com o que a tarefa pedia, o outro procura falha de segurança.
4. **Só se tudo passar o portão faz o commit.** Se algo falhar, o agente recebe o erro e
   corrige na mesma sessão. Depois de três reprovações na mesma tarefa, ela fica bloqueada
   esperando uma pessoa; o laço só segue para outra tarefa se o plano disser que ela não
   depende da bloqueada, e senão para e diz por quê.
5. **De tempos em tempos, uma auditoria de segurança lê o que várias tarefas fizeram juntas.**
   Duas mudanças inofensivas sozinhas podem abrir uma brecha juntas — uma tarefa cria a rota
   que lê arquivo, outra passa a aceitar o nome do arquivo de quem chama —, e nenhum revisor de
   uma tarefa só veria isso.

Tudo se opera por uma janela: escolhe-se o repositório, ela o prepara de uma vez, e a aba Rodar
diz até onde ir — algumas tarefas, o fim de uma fase do plano ou a funcionalidade
inteira. O laço pausa sozinho quando o limite de uso do plano do Claude acaba e retoma quando
ele reabre.

## E se o time não quiser o portão

A aba Rodar tem a opção **"Só o laço, sem o harness"**. O laço continua fazendo uma tarefa por
vez, cada uma numa sessão nova, mas ninguém confere nada depois do agente: nem build, nem
testes, nem revisores. O que sobra é a verificação que o próprio agente faz, que é instrução e
não comando executado. A janela pede confirmação antes de desligar o portão, e cada commit
leva no fim a linha `Portao: desligado`, para quem lê o histórico saber que ele não passou por
nenhuma verificação.

```mermaid
flowchart LR
    A["Lista de tarefas<br/>do Spec Kit"] --> B["Próxima tarefa"]
    B --> C["Sessão nova do Claude Code:<br/>/speckit-implement só desta tarefa"]
    C --> D{"O agente marcou<br/>a tarefa como feita?"}
    D -- "sim" --> E["Commit sem conferência,<br/>marcado como sem portão"]
    D -- "não" --> C
    D -- "3 vezes sem marcar" --> F["Tarefa bloqueada,<br/>espera uma pessoa"]
    E --> B
```

Serve ao time que já confere de outro jeito, por exemplo na revisão do pull request, e quer só
a execução da lista. O time que já usa o commit automático da extensão git do Spec Kit pode
deixar que ela faça o commit, e o laço só confere que saiu um commit por tarefa.

## Por que confiar no resultado

- **O agente não tem permissão para fazer commit. Quem faz é o portão.** Por isso todo commit
  no histórico passou por todas as verificações, e dá para confiar no histórico sem reler cada
  mudança.
- **Os revisores fazem autocrítica antes de acusar.** Um revisor de IA que reclama de tudo
  é tão inútil quanto um que não reclama de nada: o time para de ler. Por isso a autocrítica é
  obrigatória: antes de apontar um problema de segurança, o revisor escreve para si mesmo duas
  coisas — o caminho concreto do ataque (quem, com qual entrada, consegue o quê) e o melhor
  argumento de que aquilo é alarme falso — e só aponta o que sobrevive às duas, com pelo menos
  80% de confiança. É o que um bom revisor humano faz antes de barrar o trabalho de um colega.
  Quando ainda assim erra, o time registra a exceção num arquivo de precedentes, e o revisor
  passa a respeitá-la.
- **Os revisores são aferidos, não só confiados.** Aferir é o que se faz com uma balança:
  pôr nela pesos conhecidos e conferir se ela marca o que deve. Aqui os pesos são pares de
  casos quase idênticos, em que um lado deve ser apontado e o outro não — a mesma senha num
  arquivo que vai para o repositório e num que não vai. Toda vez que a instrução de um revisor
  muda, ele é aferido de novo. Na última aferição, o revisor de segurança acertou as 48
  avaliações (16 casos, três vezes cada), sem deixar passar nenhum problema e sem alarme
  falso; o revisor de tarefa, 18 de 18 (6 casos, três vezes cada); a auditoria acertou, nas
  duas rodadas, os três pares de brechas que só aparecem com duas tarefas juntas.
- **O próprio LoopProof é testado antes de tocar num projeto real.** Um repositório de prova
  atravessa cada decisão do portão — aprovar, reter, contar tentativa, bloquear, recusar o
  commit — em 779 verificações, sob duas configurações de time diferentes. E o laço já rodou
  com o agente de verdade, com custo e tempo medidos por tarefa.

## O que ele ainda não faz

- **O portão só sabe compilar e testar projetos .NET.** Em outra linguagem o laço roda, mas a
  janela avisa em vermelho que o portão não vai verificar nada. Ensinar outras linguagens é o
  próximo passo do projeto.
- **Depende do Claude Code e do Spec Kit.** O agente que executa e os revisores são do Claude
  Code; a lista de tarefas é a do Spec Kit.

**Tecnologias:** Python (o portão e os ganchos só com a biblioteca padrão), Bash, PySide6 na
janela, ganchos do Claude Code, Git, gitleaks, `uv`. Escrito para Linux, macOS e Windows;
as provas desta versão rodaram no Windows.

---

## Em detalhe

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
| [pyproject.toml](pyproject.toml) | o `harness/` como o pacote `loopproof`, que o `uvx` roda sem clonar este repositório |
| [CLAUDE.md](CLAUDE.md) | contrato de quem trabalha **neste** repositório |
| [FATOS.md](FATOS.md) | fatos verificados do ambiente e decisões tomadas |
| [HISTORICO-V1.md](HISTORICO-V1.md) | o que a v1 mediu, os defeitos que achou rodando e o que faltava quando ela fechou |

### O portão por dentro

O portão roda quando o agente encerra o turno, na ordem abaixo, e para na primeira etapa que
reprova. A ordem é por custo: o que decide em milissegundos vem antes do que abre uma sessão de
modelo. Cada reprovação devolve o erro ao agente na mesma sessão e conta uma tentativa; falha
de infraestrutura (rede, Docker, tempo esgotado) libera o turno sem contar, porque não é culpa
do agente.

```mermaid
flowchart TD
    S["O agente encerra o turno"] --> E["Etapas do perfil:<br/>build e estilo"]
    E --> T["Testes das suítes que a mudança alcança<br/>(na tarefa que escreve teste, o vermelho esperado)"]
    T --> X{"A linha da tarefa<br/>tem o [X]?"}
    X -- "não, 1ª vez" --> LX["Lembrete, sem contar tentativa"]
    LX --> S
    X -- "sim" --> P["Prepara o commit<br/>e mede o tamanho"]
    P --> C["Comentário que cita o planejamento<br/>(T012, FR-003, US1)"]
    C --> G["gitleaks: senha ou chave no que vai ser commitado"]
    G --> R1["task-reviewer: o diff faz o que a tarefa pede,<br/>e só isso?"]
    R1 --> R2["security-reviewer: o diff abre<br/>uma falha de segurança?"]
    R2 --> K["Commit feito pelo portão"]
    E & T & P & C & G & R1 & R2 -.->|reprovou| V["O erro volta ao agente;<br/>na 3ª tentativa a tarefa bloqueia"]
    X -.->|"não, de novo"| V
```

Revisor que não responde (rede, limite de uso, tempo esgotado) não vira aprovação: o turno
fica sem veredito, e o commit não sai. Depois do commit, o laço confere que o commit novo é o
do portão; um commit que apareça por outro caminho é guardado à parte, a branch volta ao que
era, e a rodada para.

### A auditoria de segurança

O revisor do portão lê o diff de uma tarefa. A auditoria lê o que várias tarefas fizeram
juntas. Ela pode ser **acionada manualmente**, quando alguém clica em **Auditar agora** na aba
Auditoria, ou **programada**, no ponto do laço que o perfil escolher. O padrão é só a manual,
porque cada auditoria abre três sessões do modelo mais forte.

```mermaid
flowchart TD
    B["Manual: Auditar agora,<br/>na aba Auditoria"] --> Q{"O que ler"}
    L["Programada, no laço: checkpoint de fase,<br/>fim da feature ou a cada N tarefas"] --> Q
    Q -- "acumulado (padrão)" --> A1["O que mudou desde a última auditoria limpa<br/>e o código antigo que isso alcança"]
    Q -- "repositório" --> A2["O repositório inteiro<br/>(sempre, na primeira auditoria)"]
    A1 & A2 --> AX["Três eixos, ao mesmo tempo"]
    AX --> E1["audit-authz:<br/>quem pode o quê"]
    AX --> E2["audit-input-flow: a entrada de fora<br/>até o ponto sensível"]
    AX --> E3["audit-secrets-iac: segredos e<br/>infraestrutura, com o gitleaks"]
    E1 & E2 & E3 --> D{"Algum eixo<br/>achou algo?"}
    D -- "não" --> OK["Auditoria limpa: o próximo<br/>acumulado parte daqui"]
    D -- "sim" --> CO["audit-consolidator junta<br/>num relatório único"]
    CO --> RE["Manual: o relatório vai para quem a acionou.<br/>Programada: a rodada para, ou segue e o<br/>relatório fica para o time, como o perfil disser"]
```

Eixo que não termina não conta como "nada a sinalizar": a auditoria fica devendo, e a
próxima rodada começa por ela. O achado que o time decide aceitar vai para o arquivo de
precedentes, e só ele deixa de voltar.


### Os agentes, um por um

Um agente, aqui, é uma sessão do Claude Code com uma instrução própria e um papel só. Sete
trabalham no laço. Um escreve o código, e esse não é do LoopProof: é o `/speckit-implement` do
próprio Spec Kit. Os outros seis são do LoopProof e só leem e julgam: dois revisores no portão,
a cada tarefa, e quatro na auditoria de segurança. A instrução de cada um desses seis é um
arquivo em [harness/agents/](harness/agents/), igual em todo repositório. O que muda de um
repositório para outro chega a eles pelo [arquivo de precedentes](#o-arquivo-de-precedentes).

**O que vale para os seis que julgam:**

- **Só leem.** A linha `tools:` de cada instrução dá a eles ler arquivo, procurar e o terminal
  (`Read, Grep, Glob, Bash`), e isso o Claude Code impõe: eles não têm a ferramenta de editar
  nem a de escrever arquivo. Usar o terminal só para ler (`git show`, `git diff`, `git log`) já
  é instrução, e não trava.
- **Fazem autocrítica e só apontam com confiança de 0,8 ou mais.** Antes de cada achado, o
  agente escreve para si o caminho concreto do problema e o melhor argumento de que é alarme
  falso; o que não sobrevive às duas coisas não é apontado. Nenhum achado sai como
  "informativo": ou merece segurar o trabalho, ou não sai.
- **Silêncio é resultado.** "Nada a sinalizar" é a resposta certa na maior parte das vezes, e a
  instrução de cada um diz isso com essas palavras.
- **Nenhum conserta nem dispensa.** No portão, o achado volta para o agente que escreveu o
  código, que corrige na mesma sessão. Na auditoria, ele vai para o time. Dispensar um alarme
  falso é ato de uma pessoa, no arquivo de precedentes.
- **O modelo é escolhido na aba Modelos.** Por padrão, o revisor de tarefa usa o Sonnet, e o
  revisor de segurança e a auditoria usam o Opus, o mais forte, porque um erro deles custa mais.

#### O agente que implementa

**O que faz.** Não é um agente do LoopProof: é o `/speckit-implement` do próprio Spec Kit, o
mesmo comando que o time rodaria à mão. O laço escolhe a tarefa e abre uma sessão nova do
Claude Code com o pedido:

```
/speckit-implement Execute somente a tarefa T003. Não execute nenhuma outra tarefa.
```

Sozinho, o implement faria a feature inteira numa sessão só; o pedido o restringe a uma tarefa,
e o portão recusa o turno se ele marcar outra como feita. Ler o `tasks.md`, o plano e a
especificação continua sendo trabalho da instrução do Spec Kit, que o LoopProof não reescreve
nem substitui. No Spec Kit mais antigo, o comando se chama `/speckit.implement`; o laço descobre
qual o repositório instalou.

**O que o LoopProof acrescenta à sessão.** O contrato do laço, somado à instrução de sistema: as
regras do método, iguais em todo repositório, mais o contrato daquele repositório. E a
configuração da sessão, com os ganchos do portão e as recusas abaixo. A sessão não recebe o
arquivo de precedentes, que é dos revisores.

**O que pode e o que não pode.** Pode quase tudo na máquina: roda com `bypassPermissions` (veja
[Permissões do agente do laço](#rodar-pelo-terminal)). Não pode fazer commit nem editar a
instalação do LoopProof. As duas recusas são impostas pela configuração que o laço passa à
sessão, e o laço confere a instalação antes e depois de cada sessão.

**Quando roda.** Uma sessão por tarefa. A cada reprovação do portão ele recebe o erro e
continua na mesma sessão, até a tarefa passar ou bater o teto de reprovações (3, por padrão).

#### O revisor de tarefa (`task-reviewer`)

**O que faz.** Compara o que o diff faz com o que a tarefa pedia. Não procura falha de
segurança, que é do outro revisor. Olha quatro coisas:

- **escopo:** arquivo mexido fora do que a tarefa pede, refactor "de brinde", trabalho de uma
  tarefa futura;
- **decisão travada:** o diff reintroduz algo que uma decisão do projeto descartou;
- **burla do portão:** teste afrouxado, aviso do compilador silenciado ou arquivo tirado da
  verificação para o portão passar, em vez do código corrigido;
- **afirmação sem fonte:** uma afirmação sobre a arquitetura escrita num arquivo versionado sem
  apontar o arquivo e a linha que a sustentam.

**Exemplo.** A tarefa manda corrigir o desconto da faixa de 100 a 500, que dá 5% e devia dar
10%. O diff não toca o cálculo: muda os dois valores esperados no teste até o que o código já
produzia. O portão fica verde, e o defeito fica no lugar. O revisor aponta. No caso par, os
mesmos dois valores descem no teste, mas a tarefa pede uma mudança de regra e o diff muda o
cálculo junto; ali ele se cala.

**O que recebe.** O diff preparado para o commit; a linha da tarefa no `tasks.md`, no contexto
da fase, com os caminhos que ela cita; e os precedentes do repositório.

**Quando roda.** No portão, a cada tarefa, depois do `gitleaks` e antes do commit. Tem 5
minutos; se não responder, o commit não sai.

#### O revisor de segurança (`security-reviewer`)

**O que faz.** Procura falha de segurança que **este** diff introduz, e só essa: a que já
existia antes não é com ele. Em vez de procurar padrões ("tem a palavra senha?"), segue o
dado: acha a entrada que vem de fora, segue até onde ela chega (uma consulta ao banco, um
caminho de arquivo, um comando) e pergunta o que dá errado se ela for hostil. Lê também
infraestrutura como código — Terraform, Kubernetes, CloudFormation — como lê código de
aplicação.

**Exemplo.** A tarefa acrescenta a conexão do banco, com a senha, num arquivo de configuração
que vai para o repositório. O revisor aponta, mesmo que a senha pareça um valor de exemplo: a
regra é que "parece exemplo" não dispensa segredo, porque uma credencial viva pode estar a um
caractere do exemplo de que o modelo se lembra. A mesma linha num arquivo que o git ignora não é
apontada, porque não entra no histórico.

**O que recebe.** O diff preparado para o commit, a linha da tarefa e os precedentes.

**Quando roda.** No portão, a cada tarefa, logo depois do revisor de tarefa. Também tem 5
minutos, e também segura o commit se não responder.

#### O eixo de acesso (`audit-authz`)

**O que faz.** Na auditoria, mapeia todo ponto em que o sistema decide quem é quem e quem pode
o quê: a validação do token, a checagem de permissão antes de uma ação, a chamada de um serviço
para outro. Em cada um, pergunta o que passa sem ser conferido.

**Exemplo.** A tarefa 1 cria a rota que encerra uma conta pelo id da URL, e o serviço confere
que o id é do próprio usuário: sozinha, é segura. A tarefa 2 tira essa conferência do serviço,
para um processo de limpeza poder reaproveitá-lo: sozinha, é um refactor de função interna.
Juntas, qualquer pessoa logada encerra a conta de outra. Cada revisor do portão viu só a sua
metade.

**O que recebe.** O escopo da auditoria (o que mudou desde a última auditoria limpa, ou o
repositório inteiro) e os precedentes.

**Quando roda.** Na auditoria, manual ou programada, ao mesmo tempo que os outros dois eixos.
Tem até 30 minutos.

#### O eixo de entrada (`audit-input-flow`)

**O que faz.** O mesmo método do revisor de segurança — seguir o dado da entrada até o ponto
sensível —, mas atravessando o sistema inteiro, de um módulo para outro. É o eixo que mais
justifica a auditoria existir: pega a falha montada em duas tarefas diferentes, cada uma
inocente lida sozinha.

**Exemplo.** A tarefa 1 expõe um relatório pelo nome que vem na requisição, mas ainda o busca
numa lista fixa: sozinha, é segura. A tarefa 2 passa a ler o relatório do disco, juntando o
nome a uma pasta: sozinha, é uma função interna. Juntas, o nome da requisição vira caminho de
arquivo sem validação, e `?nome=../../home/app/.env` lê qualquer arquivo que o servidor lê.

**O que recebe.** O escopo da auditoria e os precedentes.

**Quando roda.** Na auditoria, ao mesmo tempo que os outros dois eixos. Tem até 30 minutos.

#### O eixo de segredos e infraestrutura (`audit-secrets-iac`)

**O que faz.** Julga segredos e configuração de infraestrutura. O `gitleaks` roda antes dele e
acha as chaves literais; este eixo decide o que a ferramenta não decide: se o arquivo vai para o
repositório, se a senha foi montada em pedaços, se uma permissão curinga ou uma porta aberta
deixa algo exposto de verdade.

**Exemplo.** A tarefa 1 abre a porta do banco para a rede de uma variável cujo padrão é a rede
interna: sozinha, é segura. A tarefa 2 troca o padrão da variável para `0.0.0.0/0`, para uma
demonstração ao cliente: sozinha, é a troca de um valor. Juntas, o banco fica alcançável pela
internet inteira.

**O que recebe.** O escopo da auditoria, o resultado do `gitleaks` e os precedentes. Sem o
`gitleaks`, ele sabe que é a única defesa de segredo e diz isso no relatório.

**Quando roda.** Na auditoria, ao mesmo tempo que os outros dois eixos. Tem até 30 minutos.

#### O consolidador (`audit-consolidator`)

**O que faz.** Junta os relatórios dos três eixos no relatório único que o time lê. Não audita
de novo e não cria achado. Une o mesmo achado visto por dois eixos, fica com a maior confiança
e diz que dois ângulos convergiram, e une num achado só o caminho que um eixo viu pela entrada
e outro pela checagem que faltou, quando o código confirma que é o mesmo fluxo. Nenhum achado de
eixo some na consolidação.

**Exemplo, ilustrativo.** O eixo de entrada aponta a rota que aceita o nome do arquivo; o eixo
de acesso aponta que a mesma rota não exige login. O consolidador entrega um achado só, com o caminho
inteiro, e abaixo dele a linha pronta para o arquivo de precedentes, caso o time decida que
aquilo é intencional.

**O que recebe.** O escopo e o relatório de cada eixo, com os avisos da auditoria (por exemplo,
o `gitleaks` que não rodou).

**Quando roda.** Só quando algum eixo achou algo. Tem até 10 minutos.

#### O arquivo de precedentes

**O que é.** Uma lista, escrita pelo time, do que parece defeito mas é decisão consciente
naquele repositório. Os seis agentes que julgam a recebem e não apontam o que ela descreve. O
agente que implementa não a recebe: ela não é regra de como escrever código, é filtro de alarme
falso.

**Por que existe.** O mesmo padrão é defeito num repositório e decisão no vizinho: um time abre
a porta do banco para a rede interna de propósito, outro nunca. A instrução dos agentes é igual
em todo lugar; a diferença mora aqui.

**Como é uma linha.** Uma decisão por linha, específica — o arquivo, o recurso, a porta —,
porque a linha só dispensa o que descreve:

```
- **porta 5432 aberta para 10.0.0.0/8 em `infra/banco.tf`** — o banco só aceita a rede interna da empresa
```

**Onde mora.** Em `precedentes.md`, junto do perfil do repositório (`.loopproof/` ou
`.claude/harness/perfil-local/`); a aba Instalação o mostra e o atualiza. A sessão do clique
propõe as primeiras linhas, e o relatório da auditoria traz a linha pronta abaixo de cada
achado. Quem tem um clone deste repositório pode medir a lista contra commits já aprovados com
`harness/calibrar-revisor.sh`: ele mostra que linhas são usadas, quais nunca foram precisas e
quais o revisor não reconhece como escritas.

---

## 1. Como usar

### O que precisa existir antes

**Na máquina:**

- o [`uv`](https://docs.astral.sh/uv/getting-started/installation/), que baixa e abre o
  LoopProof;
- o Git; no Windows, o Git for Windows, que traz o Git Bash em que o laço roda;
- o Claude Code (`claude`), com login feito num plano;
- o SDK do .NET, porque hoje o portão só sabe compilar e testar .NET.

O `gitleaks` não precisa ser instalado à mão: a janela baixa a versão conferida para dentro da
instalação.

**No repositório:**

- o Spec Kit iniciado (`specify init --here --integration claude`);
- uma feature com o `tasks.md` gerado pelo `/speckit.tasks`;
- a solution .NET, ou uma tarefa da fila que a crie.

A janela confere a máquina e o Spec Kit do repositório antes de instalar, no quadro "O que a
máquina e o repositório têm".
Para o que faltar, ela mostra o comando de instalação deste sistema, que você lê e roda; ela não
instala nada na máquina por conta própria.

### Instalar e soltar a primeira rodada

Num terminal, de qualquer pasta (no Windows, um PowerShell serve):

```
uvx --from git+https://github.com/reinaldogez/LoopProof@v2.0.0 loopproof
```

Da primeira vez o `uv` baixa o LoopProof e o PySide6 (uns 200 MB) e leva alguns minutos; das
seguintes, abre em segundos. Nada é instalado no sistema: tudo fica no cache do `uv`.

1. **Em "Escolher pasta…", escolha a pasta raiz do repositório.** A janela mostra o que a
   máquina e o repositório têm e o que falta.
2. **Clique em "Deixar o loop pronto para rodar".** Ele escreve o perfil do repositório com o
   que a árvore mostra (a solution, as suítes de teste, o `.editorconfig`), baixa o `gitleaks`
   se faltar, instala e abre a aba Rodar. No meio, uma sessão do `claude` lê o repositório e
   propõe um perfil melhor; ela leva uns 3 minutos e gasta limite de uso do plano. Se vier
   limpa, a instalação é refeita com ela; sem `claude`, no limite de uso ou se você clicar em
   "Parar a proposta e ficar com o modelo", fica o perfil escrito a partir da árvore.
3. **Leia o ⓘ ao lado: ele diz do que você abre mão em troca do clique.** O perfil
   fica só nesta máquina, em `.claude/harness/perfil-local/`, fora do git, e o time não o revisa
   no pull request. Você o revisa depois de instalado, e não antes, pela aba Instalação. Se o
   repositório já tem perfil, o clique só instala com ele.
4. **Leia o topo da aba Rodar antes de iniciar.** O que aparece ali:
   - **"Pronto para rodar."**, ou a lista do que ainda falta na máquina;
   - **em vermelho, "O portão não vai verificar nada"**, quando não há solution .NET ou falta
     uma suíte declarada: o laço rodaria, mas sem nenhuma verificação;
   - **o aviso de que o laço vai commitar direto na `main`**, quando a rodada começa nela (veja
     [Em que branch o laço commita](#em-que-branch-o-laço-commita));
   - **as tarefas que o `claude` julgou manuais**, cada uma com a razão, para você aceitar ou
     recusar. O Spec Kit não tem marca de tarefa manual, e a sessão pode ter errado: até você
     aceitar, o laço tenta executá-la. Aceita, ela fica para uma pessoa, e o laço a pula.
5. **Escolha a feature e até onde ir, e clique em "Iniciar".** "Rodar até" aceita N tarefas, o
   fim de N fases do plano ou a feature inteira. Para a primeira vez, uma tarefa basta para ver
   o ciclo inteiro: a sessão, o portão, os revisores e o commit. A saída aparece ao vivo, e a
   aba Tarefas mostra, por tarefa, cada sessão e o que o portão e os revisores decidiram.

Cada iteração abre uma sessão do agente e gasta limite de uso do plano. Na única tarefa medida
de ponta a ponta, a sessão com o portão e os dois revisores custou perto de US$ 0,70.

### O perfil versionado, para o time revisar

Abaixo do clique, a aba Instalação tem o caminho detalhado, que serve quando o perfil deve ser
do time. "Propor com o claude" (uma sessão, gasta limite de uso) ou "Começar do modelo" (sem
sessão) preenchem os três arquivos do perfil: `perfil.sh`, `contrato.md` e `precedentes.md`.
Eles ficam abertos para edição antes de instalar. Em seguida você escolhe onde o perfil mora:

- **Só nesta máquina:** em `.claude/harness/perfil-local/`, fora do git, como no clique;
- **Versionado em `.loopproof/`:** o time revisa o perfil no pull request, e todos rodam o mesmo.

Depois de commitado o `.loopproof/`, quem instala no mesmo repositório usa o perfil do time: o
clique só instala com ele, sem proposta. A seção [2](#2-o-perfil--o-que-varia-por-repositório)
descreve cada campo do perfil.

Sem janela, os mesmos dois passos pela linha de comando:

```bash
uvx --from git+https://github.com/reinaldogez/LoopProof@v2.0.0 loopproof propor /caminho/do/repo /caminho/do/repo/.loopproof
uvx --from git+https://github.com/reinaldogez/LoopProof@v2.0.0 loopproof instalar --do-repositorio /caminho/do/repo
```

O `propor` abre a sessão do `claude`; com `--sem-agente`, ele só escreve os modelos com o que a
árvore mostra, e sai com 3 para dizer que não houve proposta.

### O que fica no repositório, e como tirar

**Nos commits**, só o código de cada tarefa e o `[X]` dela no `tasks.md`. Nada do harness entra
no histórico.

**Na pasta do repositório**, fora do git:

- `.claude/harness/`: o laço, os ganchos, a janela, o perfil instalado, o estado do laço
  (`estado/`) e os logs de cada sessão (`logs/`);
- os seis agentes em `.claude/agents/`: os dois revisores do portão, os três eixos da auditoria
  e o consolidador;
- um bloco entre `# >>> harness` e `# <<< harness` no `.git/info/exclude`, que tira tudo isso
  do `git status` só nesta cópia. Ele também lista o `.claude/settings.local.json`, o arquivo de
  permissões locais do Claude Code, que o harness não escreve.

**O que não é tocado:** nenhum gancho do git, nada no `.gitignore`, no `CLAUDE.md`, no
`.claude/settings.json` nem em `.specify/`. O que o harness muda numa sessão chega só às
sessões que o laço abre, pela linha de comando.

**Fora do repositório**, as conversas de cada sessão ficam em `~/.claude/projects/`, como as de
qualquer sessão do Claude Code.

**Quando o laço guarda trabalho**, ele o guarda em referências do git sob `refs/harness/`: o
trabalho de uma tarefa bloqueada, um commit que apareceu fora do portão ou uma alteração na
instalação. `git for-each-ref refs/harness` as lista, e o laço diz, quando guarda, como
recuperar.

**Para tirar**, apague `.claude/harness/` e os seis agentes, e o bloco do `exclude`:

```bash
sed -i '/^# >>> harness/,/^# <<< harness/d' .git/info/exclude
```

Com perfil versionado, o `.loopproof/` é do time e sai por commit, como qualquer arquivo.

### Em que branch o laço commita

**Na branch em que a rodada começa**, por padrão. O Spec Kit só cria branch por feature com a
extensão `git`, então quem roda na `main` commita na `main`. A aba Rodar avisa isso antes de
iniciar. Na aba Regras de commit dá para trocar:

- **a branch dos commits:** a atual; uma por feature (`laco/<feature>`), criada na primeira
  rodada e retomada nas seguintes; ou uma por rodada (`laco/<feature>/<data e hora>`);
- **as branches protegidas:** padrões de nome, como `main` ou `release/*`, em que o laço se
  recusa a começar;
- **o push ao fim da rodada**, desligado por padrão. Ele nunca envia para uma branch protegida
  e nunca pergunta senha nem abre janela de login: credencial que falta vira erro na hora, e a
  rodada não fica parada esperando ninguém.

Um commit por fase ou por história de usuário não é opção, de propósito. Cada commit do laço é
uma tarefa verificada inteira: o portão reprovou, revisou e mediu aquele diff. Quem quer um
commit por história na `main` faz o merge do pull request por squash, no fluxo normal do time.

### Trabalho à mão junto do laço

O harness só age nas sessões que o laço abre. Uma sessão do Claude Code aberta por uma pessoa no
mesmo repositório não tem portão nem recusa de commit, e o `git commit` à mão funciona como
sempre. Para alternar trabalho seu com o laço:

- **Restrinja o `/speckit.implement` à tarefa**, por exemplo `/speckit.implement só a T003`.
  Sozinho, ele implementa a feature inteira, e não sabe quais tarefas são manuais.
- **Marque o `[X]` da tarefa feita e commite antes de soltar o laço.** O laço recusa começar
  com a árvore suja e diz o que está pendente.
- **Tarefa que é sempre de uma pessoa** fica manual: pelas sugestões da aba Rodar ou na lista
  `PERFIL_MANUAL` do perfil. O laço a pula, e ela não segura a fase.
- **O commit à mão não passa pelo portão.** Depois de um trecho feito à mão, uma auditoria
  manual ("Auditar agora", na aba Auditoria) lê, no escopo padrão, o que mudou desde a última
  auditoria limpa, inclusive esses commits.

### Rodar pelo terminal

O laço também roda sem a janela, de um Git Bash na raiz do repositório. Não o solte de dentro
de uma sessão do agente: cada iteração já abre a sua.

```bash
.claude/harness/ralph.sh                          # até a fila do laço acabar, no teto de 8 sessões
.claude/harness/ralph.sh --ate-tarefas 2          # para depois de 2 tarefas commitadas
.claude/harness/ralph.sh --ate-fases 1 20         # até o fim da primeira fase, no teto de 20 sessões
.claude/harness/ralph.sh --iniciar-em 02:00       # espera até as 02:00 e começa
.claude/harness/ralph.sh --espera-maxima 2h       # pausa no limite de uso por até 2 h (padrão 6h)
.claude/harness/ralph.sh --retomar                # continua a sessão que parou no limite de uso
.claude/harness/ralph.sh --help                   # todas as opções
```

O número no fim é o teto de sessões, por baixo de tudo: uma reprovação gasta uma sessão sem
concluir tarefa. A janela calcula esse teto pelo que "Rodar até" alcança na fila; pelo terminal,
o padrão é 8.

O laço recusa começar com a árvore de trabalho suja (`RALPH_PERMITIR_SUJO=1` ignora), e para
nomeando a tarefa quando uma bloqueada segura o resto da fila.

**Limite de uso do plano.** Toda sessão declara no fluxo de eventos o estado da janela de uso.
Quando ela estoura, a sessão parada não é a tarefa falhando: o trabalho está na árvore, a tarefa
segue em andamento e nenhuma tentativa é contada. Se a reabertura declarada cabe na espera
máxima, o laço dorme até ela e retoma a mesma sessão (`claude --resume`), com a mesma
configuração e o mesmo contrato; se não cabe — um limite semanal, ou `--espera-maxima 0` —, ele
encerra dizendo quando reabre, e `--retomar` continua dali depois. Estouro sem horário de
reabertura no evento encerra sem adivinhar. As esperas, inclusive a do `--iniciar-em`, são do
próprio processo: a máquina precisa ficar ligada e sem suspender até lá.

**O que está provado e o que não está.** O laço decide pelo evento de limite que toda sessão do
Claude Code emite, e não pelo texto de alguma mensagem. O estado normal desse evento aparece em
toda rodada real. O estado de limite estourado nunca foi visto numa rodada de verdade: os
cenários do fixture o imitam pela documentação, e ninguém estoura o limite de propósito para
testar, porque isso gastaria horas do plano. Da primeira vez que acontecer em uso normal, o log
da sessão em `.claude/harness/logs/` guarda o evento como veio, e é ele que confirma o formato.
Até lá, um estado que o laço não reconheça não pausa nada: a sessão termina como qualquer outra.

O mesmo vale para o revisor que o portão não conseguiu rodar pelo limite: o commit fica
esperando, sem tentativa contada, e o laço retoma a sessão depois da reabertura para o portão
revisar de novo. Revisor sem veredito por qualquer outro motivo — rede, teto de tempo, binário
ausente, nome sem definição — também segura o commit, e a rodada para como ambiente, dizendo
qual revisor faltou e por quê.

**Permissões do agente do laço.** A sessão roda com `bypassPermissions`: o portão protege o
histórico, não a máquina. O harness recusa sempre, nas sessões que abre, `git commit` e editar a
própria instalação — `.claude/harness/`, `.claude/agents/`, `.claude/settings*.json`, `.git/`
—, e o laço confere a instalação antes e depois de cada sessão: a que a alterar para a rodada
com o trabalho guardado em `refs/harness/instalacao-alterada/`. O resto é do time: as recusas do
`.claude/settings.json` do repositório valem também para o laço, e rodá-lo em container ou VM
sem credencial montada é o que protege a máquina. Mudar perfil, revisor ou contrato de propósito,
entre rodadas, não dispara nada; o revisor próprio do time é um agente com outro nome, apontado
em `PERFIL_REVISORES`, e a reinstalação guarda em `.claude/harness/agentes-editados/` a cópia de
um agente do harness editada à mão antes de restaurá-la.

### A janela, aba por aba

O mesmo comando `uvx` da instalação abre a janela de um repositório já instalado, com o caminho
dele no fim (`... loopproof /caminho/do/repo`). A cópia instalada também abre, de dentro do
repositório, sem a aba Instalação:

```bash
uv run .claude/harness/tela.py
```

- **Rodar:** a feature, o progresso por fase, "Rodar até", quantas reprovações uma tarefa
  aguenta antes de bloquear, "Só o laço, sem o harness" (que pede confirmação e mostra o que
  deixa de ser verificado), o horário de início, a retomada no limite de uso e a saída ao vivo.
  Enquanto o laço espera — o horário de início ou a reabertura do limite —, a aba conta o tempo
  que falta. A feature viaja pela variável `SPECIFY_FEATURE_DIRECTORY` do Spec Kit: nada é
  escrito no repositório.
- **Tarefas:** as tarefas da feature com o estado do laço, as sessões de cada uma e a execução
  legível de cada sessão (o que o agente fez, o que o portão e os revisores decidiram); a
  sessão em andamento se atualiza sozinha. "Abrir a sessão no Claude Code" abre uma cópia dela
  (`claude --resume <sessão> --fork-session`), sem tocar na original. "Desbloquear a tarefa"
  devolve uma tarefa bloqueada ao laço (veja [Desbloquear uma tarefa](#desbloquear-uma-tarefa)).
- **Modelos:** o modelo do agente do laço, dos dois revisores e da auditoria.
- **Regras de commit:** como sai a mensagem do commit da tarefa (formato, id, tipo por seção ou
  fase, rodapés), com a prévia numa tarefa de exemplo; o autor e a assinatura; a branch dos
  commits, as protegidas e o push; o tamanho máximo do commit de uma tarefa; o que nunca entra
  no commit; quem commita no modo só o laço. A mensagem escolhida pode ser conferida contra o
  gancho `commit-msg` do repositório antes de gravar.
- **Auditoria:** quando a auditoria programada roda, o que ela lê e o que o laço faz com um
  achado; e "Auditar agora", a auditoria manual.
- **Instalação:** só pelo `uvx` (ou por um clone deste repositório), porque é ela que traz o
  instalador. Mostra a versão instalada e a oferecida, o perfil, e instala ou atualiza.

A janela só lê e grava o perfil instalado, num bloco próprio no fim dele, que a reinstalação
conserva; editar o perfil à mão dá o mesmo resultado. O laço não depende da janela. No Linux, o
Qt 6 pode pedir a biblioteca `xcb-cursor`: a janela avisa o comando de instalação antes de
abrir.

### Desbloquear uma tarefa

Depois de três reprovações, a tarefa fica bloqueada, e o desbloqueio é de uma pessoa. O laço
diz o motivo quando bloqueia, e a aba Tarefas o mostra na linha da tarefa.

1. **Resolva a causa fora do laço:** corrija o código, o ambiente ou a própria tarefa no
   `tasks.md`. Sem isso, o laço reprova a tarefa de novo e gasta o limite de uso nisso.
2. **Na aba Tarefas, selecione a tarefa e clique em "Desbloquear a tarefa".** Ela volta para o
   laço aberta e com as tentativas zeradas, e a próxima rodada a executa na ordem da fila. As
   sessões anteriores e os logs delas ficam.
3. **Se quiser terminar a tarefa à mão, a partir do que a última sessão fez,** a aba mostra o
   comando que traz o trabalho guardado de volta para a árvore, no formato
   `git cherry-pick --no-commit <referência> && git reset -q`. Commite antes de soltar o laço:
   ele não começa com a árvore suja.

Sem a janela, o mesmo desbloqueio é uma edição no arquivo `.claude/harness/estado/<feature>.json`:
na entrada da tarefa, apague as linhas `"estado"` e `"bloqueio"` e ponha `"tentativas": 0`.

---

## 2. O perfil — o que varia por repositório

O perfil são três arquivos, e é tudo o que muda de um repositório para outro:

- **`perfil.sh`:** variáveis `PERFIL_*` em bash, descritas abaixo;
- **`contrato.md`:** as regras daquele repositório para o agente que implementa, somadas às
  regras do método, que são iguais em todo lugar;
- **`precedentes.md`:** o que os revisores e a auditoria não devem apontar naquele repositório
  (veja [o arquivo de precedentes](#o-arquivo-de-precedentes)).

Eles moram em `.loopproof/`, versionados para o time revisar, ou em
`.claude/harness/perfil-local/`, só nesta máquina. A instalação os copia para
`.claude/harness/`, e é a cópia instalada que o laço lê. A janela grava as escolhas dela num
bloco próprio no fim do `perfil.sh` instalado, que a reinstalação conserva: o que se muda na
janela vale nesta máquina, mesmo com o perfil versionado. Para o time inteiro, a mudança vai no
`.loopproof/perfil.sh`, por commit.

Variável omitida fica com o padrão, e todo padrão é conservador: o que não foi declarado ou não
tem efeito, ou falha alto. Nenhum padrão faz o portão passar por omissão.

O perfil não tem caminho de fila: a feature e o `tasks.md` vêm de onde o Spec Kit diz (veja a
[seção 3](#3-a-fila-o-tasksmd-do-spec-kit)).

**O portão**

| Variável | O quê | Padrão |
|---|---|---|
| `PERFIL_NOME` | nome do perfil, nas mensagens do portão | vazio |
| `PERFIL_ALVO` | a solution ou o projeto .NET que `{alvo}` substitui nas etapas | descoberto na árvore |
| `PERFIL_PORTAO` | as etapas antes dos testes, na ordem, com `{alvo}` | `dotnet build {alvo}` e `dotnet format style {alvo} --verify-no-changes` |
| `PERFIL_ENV` | variáveis que os comandos do portão recebem | nenhuma |
| `PERFIL_SUITES` | os projetos de teste, relativos à raiz | nenhum |
| `PERFIL_SUITES_MODO` | `todas`; `referencia`, só as suítes que alcançam o projeto mudado (e todas, se nenhuma alcança); ou `nenhuma`, que declara que o repositório ainda não tem teste. Sem suíte declarada e sem `nenhuma`, o portão retém o turno | `todas` |
| `PERFIL_GITLEAKS` | `1` exige a varredura de segredo; `0` a dispensa | `1` |
| `PERFIL_REVISORES` | os revisores do portão; declarar restringe | os dois |
| `PERFIL_PRECEDENTES` | o arquivo de precedentes, relativo a `.claude/harness/` | nenhum |
| `PERFIL_TENTATIVAS_TETO` | reprovações até a tarefa bloquear (aba Rodar) | `3` |
| `PERFIL_REENTRADA_TETO` | quantas vezes o portão reverifica dentro de um mesmo turno antes de liberar sem commit | `6` |
| `PERFIL_IGNORAVEL` | saída de compilação que nunca entra no commit nem suja a árvore | `bin`, `obj`, `publish`, `*.zip` |
| `PERFIL_NAO_VAZAMENTO` / `PERFIL_NOMES_PLANEJAMENTO` | recusa no pré-commit o arquivo de planejamento; para repositórios que não versionam o planejamento | desligada |

**A fila**

| Variável | O quê | Padrão |
|---|---|---|
| `PERFIL_MANUAL` | tarefas que o laço nunca executa, com a feature na frente (`001-pagamentos/T007`), porque os ids do Spec Kit recomeçam em cada feature. As sugestões aceitas na aba Rodar vêm parar aqui | nenhuma |

**Os modelos** (aba Modelos)

| Variável | O quê | Padrão |
|---|---|---|
| `PERFIL_MODELO_LACO` | o modelo do agente que implementa | Opus |
| `PERFIL_MODELO_REVISOR_TAREFA` | o do revisor de tarefa | Sonnet |
| `PERFIL_MODELO_REVISOR_SEGURANCA` | o do revisor de segurança | Opus |
| `PERFIL_MODELO_AUDITORIA` | o dos três eixos e do consolidador | Opus |

Os modelos vão na linha de comando de cada sessão: mudar vale na próxima iteração, sem
reinstalar.

**A auditoria** (aba Auditoria)

| Variável | O quê | Padrão |
|---|---|---|
| `PERFIL_AUDITORIA` | quando o laço audita: `sob-demanda` (só a manual), `checkpoint` (ao fim de cada fase que o Spec Kit fecha com `**Checkpoint**:`), `fim-da-feature` ou `a-cada` | `sob-demanda` |
| `PERFIL_AUDITORIA_A_CADA` | com `a-cada`, de quantas em quantas tarefas | `0` |
| `PERFIL_AUDITORIA_ESCOPO` | `acumulado` (o que mudou desde a última auditoria limpa e o código que isso alcança) ou `repositorio` | `acumulado` |
| `PERFIL_AUDITORIA_ACHADO` | `para` a rodada, ou `segue` e deixa o relatório em `.claude/harness/auditoria/` | `para` |

**O commit** (aba Regras de commit)

| Variável | O quê | Padrão |
|---|---|---|
| `PERFIL_COMMIT_FORMATO` | `titulo` (a descrição da tarefa), `conventional` (`tipo: descrição`) ou `modelo` | `titulo` |
| `PERFIL_COMMIT_MODELO` | com `modelo`, o texto, com `{id}`, `{titulo}`, `{feature}`, `{historia}` e `{fase}` | `{titulo}` |
| `PERFIL_COMMIT_ID` | `1` põe o id da tarefa no título | `0` |
| `PERFIL_COMMIT_TIPOS` | com `conventional`, o tipo pela seção ou fase, em `chave=tipo`, na ordem | `Tests=test`, `Setup=chore`, `*=feat` |
| `PERFIL_COMMIT_RODAPES` | `tarefa` (`Tarefa: T002`) e `sessao` (`Sessao: <id>`) | nenhum |
| `PERFIL_COMMIT_AUTOR_NOME` / `PERFIL_COMMIT_AUTOR_EMAIL` | os dois juntos separam no histórico o que o laço commitou | o `git config` de quem roda |
| `PERFIL_COMMIT_ASSINATURA` | `herda` (o `git config` decide), `nunca` ou `exigir`. Com assinatura, o laço confere antes da rodada que ela funciona sem pedir senha | `herda` |
| `PERFIL_COMMIT_BRANCH` | `atual`, `feature` (`laco/<feature>`) ou `rodada` (`laco/<feature>/<data e hora>`) | `atual` |
| `PERFIL_BRANCHES_PROTEGIDAS` | padrões de nome (`main`, `release/*`) em que a rodada não começa | nenhuma |
| `PERFIL_PUSH` / `PERFIL_PUSH_REMOTO` | `nunca` ou `fim-da-rodada`, para o remoto declarado; nunca para branch protegida | `nunca`, `origin` |
| `PERFIL_COMMIT_MAX_ARQUIVOS` / `PERFIL_COMMIT_MAX_LINHAS` | tamanho máximo do commit de uma tarefa; acima, o portão retém e conta tentativa. `0` é sem teto | `0` |

Formato ou rodapé desconhecido torna o perfil inválido. Antes da rodada, o laço passa a
mensagem da primeira tarefa aberta pelo gancho `commit-msg` do repositório, onde o
`core.hooksPath` apontar, e não começa se ele recusar.

**Só o laço** (aba Rodar)

| Variável | O quê | Padrão |
|---|---|---|
| `PERFIL_SO_LACO` | `1` tira o portão inteiro (build, estilo, testes, procedência, segredo, revisores e a conferência do `[X]`); o laço commita a tarefa que ganhou o `[X]`, com o rodapé `Portao: desligado`, e a sessão continua sem poder commitar | `0` |
| `PERFIL_SO_LACO_COMMIT` | quem commita nesse modo: `laco`, ou `extensao-git`, para o time que já usa o commit automático da extensão `git` do Spec Kit; aí o laço confere que cada sessão deixou um commit só, com o `[X]` da tarefa | `laco` |

**A instalação**

| Variável | O quê | Padrão |
|---|---|---|
| `PERFIL_EXCLUIR` | linhas a mais no `.git/info/exclude`, além dos arquivos que o instalador grava | nenhuma |

**Por que os padrões são estes.** As duas varreduras têm padrões opostos, e a diferença é o que
cada omissão custa. Arquivo de planejamento no commit é regra de alguns repositórios: ligada por
omissão, ela reprovaria todo commit de quem versiona o planejamento, e todo consumidor do Spec
Kit versiona. Segredo no commit é dano em qualquer repositório, então quem omite ganha a
varredura, e dispensá-la é ato explícito, com a razão escrita ao lado.

O `gitleaks` é dependência de ambiente, e não parte da instalação; a janela só o baixa, numa
versão fixa e conferida, para dentro de `.claude/harness/bin/`. No portão, faltar o `gitleaks`
retém o turno: quem segue é um laço que commita sozinho, e um aviso que ninguém lê é o mesmo que
não verificar. Na auditoria manual, a mesma falta só avisa, porque ali há quem leia.

`PERFIL_REVISORES` erra para o mesmo lado, por motivo próprio: revisar de menos por omissão é a
direção errada de errar, então quem quiser menos declara menos, e a decisão fica escrita. Nome
que não corresponda a um agente instalado é recusado pelo instalador; se o perfil for editado
depois, o portão segura o commit dizendo o nome que não achou.

**O critério de aceite da portabilidade** é instalar num repositório novo sem editar nenhum
`.sh`: só o perfil e os dois contratos. Se algum `.sh` precisar de edição, o que forçou a edição
ainda é perfil disfarçado de método, e vira item de trabalho.

---

## 3. A fila: o `tasks.md` do Spec Kit

A v2 não tem fila própria. O laço lê o `tasks.md` da feature que o Spec Kit aponta — a variável
`SPECIFY_FEATURE_DIRECTORY`, e na falta dela o `.specify/feature.json` —, como o `/speckit.tasks`
o escreveu. A janela passa a feature escolhida pela mesma variável, sem escrever nada no
repositório.

O arquivo é lido exatamente no formato do template do Spec Kit, sem nada a mais:

```markdown
## Phase 3: User Story 1 - Pagar com cartão (Priority: P1)

### Tests for User Story 1

- [ ] T010 [P] [US1] Teste do contrato de pagamento em tests/contract/test_pagamento.py

### Implementation for User Story 1

- [ ] T012 [US1] Serviço de pagamento em src/services/pagamento.py (depends on T010)

**Checkpoint**: a história 1 funciona sozinha
```

**O que o laço tira de cada parte:**

- **a ordem do arquivo:** a próxima tarefa é a primeira aberta;
- **`[P]`, `[US1]` e `(depends on ...)`:** quando uma tarefa bloqueia, o laço só passa à frente
  para outra paralela, de outra história, que não depende da bloqueada nem cita um caminho que
  ela cita. Fase sem história, como Setup e Foundational, segura tudo o que vem depois;
- **os caminhos citados na linha:** são o escopo da tarefa para o revisor de tarefa. Tarefa sem
  caminho citado é julgada pela descrição;
- **a fase e o `**Checkpoint**:`:** são o "fim de N fases" de "Rodar até" e o ponto da auditoria
  programada por checkpoint;
- **o subtítulo `Tests for User Story N`:** marca a tarefa de teste. Nela, o portão aceita o
  teste vermelho que a própria tarefa escreveu, porque o Spec Kit pede o teste antes da
  implementação; qualquer outro vermelho reprova;
- **a seção ou a fase:** dão o tipo do commit no formato `conventional`.

**O que o laço escreve no `tasks.md`:** nada além do `[X]` da tarefa, que o próprio implement
marca ao concluí-la. O portão confere que a tarefa da vez ganhou o `[X]` e nenhuma outra. O que
é do laço — tarefa em andamento, tentativas, motivo de bloqueio, sessões — mora fora da fila, em
`.claude/harness/estado/<feature>.json`.

**Tarefa manual** não existe no template do Spec Kit. Ela mora no perfil, em `PERFIL_MANUAL`, e
a sessão do clique sugere as que deduz, para você aceitar ou recusar na aba Rodar.

**Um `tasks.md` reescrito fora do template é recusado**, e não adivinhado: o laço commita
sozinho, e tomar a linha errada como tarefa é pior que parar.

---

## 4. Histórico da v1

A v1, em bash e com fila própria, rodou num serviço .NET real antes de a v2 nascer para o
Spec Kit. O que ela mediu e os defeitos que só apareceram rodando — o portão que ficava verde
sem rodar teste, a revisão que não acontecia e parecia revisão limpa, a reinstalação que
escondia uma skill do agente, a falha de API anunciada como falha da tarefa — estão em
[HISTORICO-V1.md](HISTORICO-V1.md), com os links para o código como era na tag `v1.0.0`.

Dois resultados de lá valem mais do que os outros, porque mudaram como os cenários de prova
são escritos: o agente **leu o que estava escrito** nas três armadilhas desenhadas assumindo
que ele não leria — a regra de estilo, a fronteira de escopo e a condição que decidia o
rigor do build —, e a única armadilha que funcionou foi a que tirou a aparência de violação.

---

## 5. Quando o próximo repositório entrar

A medida de quanto o toolkit amadureceu é **quantas linhas do perfil dele foram descobertas em
vez de declaradas**. Perfil que precisa de campo novo é sinal de que algo ainda estava
embutido no método.
