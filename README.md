# LoopProof

**Um agente de IA que programa sozinho, uma tarefa por vez, e um portão que não deixa entrar
no histórico do projeto nada que não tenha provado que funciona.**

### O problema

Agentes de código, como o Claude Code, já conseguem trabalhar horas sem ninguém olhando. O
problema é o que eles entregam quando ninguém confere: tarefa dada como pronta com teste
quebrado, mudança fora do que foi pedido, senha esquecida no código. Quem planeja com o
[GitHub Spec Kit](https://github.com/github/spec-kit) já tem o trabalho dividido em tarefas
pequenas e bem descritas; falta quem execute essa lista sem supervisão sem que a qualidade
caia. O LoopProof é essa peça: executa a lista e confere cada tarefa antes de ela virar
parte do projeto.

### Como funciona

```mermaid
flowchart LR
    A["Lista de tarefas<br/>do Spec Kit"] --> B["Próxima tarefa"]
    B --> C["Sessão nova do agente,<br/>só para esta tarefa"]
    C --> D{"O portão<br/>confere"}
    D -- "tudo passou" --> E["Commit"]
    D -- "algo falhou" --> C
    D -- "3 reprovações" --> F["Tarefa bloqueada,<br/>espera uma pessoa"]
    E --> B
```

1. **O time planeja como já planeja**, com o Spec Kit: especificação, plano técnico e a lista
   de tarefas.
2. **O LoopProof pega a próxima tarefa e abre uma sessão nova do agente só para ela.** Uma
   tarefa por vez, cada uma com o contexto limpo: o agente lê o plano do Spec Kit e o código
   como estão agora, e a conversa da tarefa anterior — as tentativas, os erros, as hipóteses
   descartadas — não ocupa a memória de trabalho do modelo nem puxa a decisão seguinte para o
   mesmo engano.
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

### E se o time não quiser o portão

A aba Rodar tem a opção **"Só o laço, sem o harness"**. O laço continua fazendo uma tarefa por
vez, cada uma numa sessão nova, mas ninguém confere nada depois do agente: nem build, nem
testes, nem revisores. O que sobra é a verificação que o próprio agente faz, que é instrução e
não comando executado. A janela pede confirmação antes de desligar o portão, e cada commit
leva no fim a linha `Portao: desligado`, para quem lê o histórico saber que ele não passou por
nenhuma verificação.

```mermaid
flowchart LR
    A["Lista de tarefas<br/>do Spec Kit"] --> B["Próxima tarefa"]
    B --> C["Sessão nova do agente,<br/>só para esta tarefa"]
    C --> D{"O agente marcou<br/>a tarefa como feita?"}
    D -- "sim" --> E["Commit sem conferência,<br/>marcado como sem portão"]
    D -- "não" --> C
    D -- "3 vezes sem marcar" --> F["Tarefa bloqueada,<br/>espera uma pessoa"]
    E --> B
```

Serve ao time que já confere de outro jeito, por exemplo na revisão do pull request, e quer só
a execução da lista. O time que já usa o commit automático da extensão git do Spec Kit pode
deixar que ela faça o commit, e o laço só confere que saiu um commit por tarefa.

### Por que confiar no resultado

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

### O que ele ainda não faz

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

> **Em revisão para a v2.** As seções 1 a 3 abaixo ainda misturam a v1 e a v2: a seção 1
> está sendo reescrita para começar pela janela de um clique, e a 3 ainda descreve a fila
> própria da v1, que a v2 não lê.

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

---

## 1. Como usar

### Pré-requisitos

| Ferramenta | Necessária? | Se faltar |
|---|---|---|
| `bash`, `git`, `awk`, `sed` | sim | nada roda |
| `uv` | sim | o instalador não roda, o laço não começa e o portão **retém o turno**: portão, revisão, fila e instalador são Python |
| `dotnet` | sim | o portão não tem o que executar |
| `claude` no `PATH` | sim | o laço não roda, e o portão **retém o commit**: revisor sem veredito, por qualquer motivo, não commita; no limite de uso, o laço espera a reabertura e revisa de novo |
| `gitleaks` | sim, por omissão | o portão **retém o turno**: nenhum commit fecha. Dispensá-lo é ato explícito, `PERFIL_GITLEAKS=0` com a razão escrita ao lado |
| `timeout` | recomendada | sem ela o teto de tempo da revisão vem do Python, que encerra o `bash` mas pode deixar o revisor rodando |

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
.claude/harness/ralph.sh 8                        # teto de 8 iterações
.claude/harness/ralph.sh --iniciar-em 02:00 8     # espera até as 02:00 e começa
.claude/harness/ralph.sh --espera-maxima 2h 8     # pausa no limite de uso por até 2 h (padrão 6h)
.claude/harness/ralph.sh --retomar                # continua a sessão que parou no limite de uso
```

Solte de um Git Bash, não de dentro de uma sessão do agente — cada iteração já abre a sua.

O laço recusa começar com a árvore de trabalho suja (`RALPH_PERMITIR_SUJO=1` ignora), e para
nomeando a tarefa se encontrar alguma bloqueada.

**Limite de uso do plano.** Toda sessão declara no fluxo de eventos o estado da janela de uso.
Quando ela estoura, a sessão parada não é a tarefa falhando: o trabalho está na árvore, a tarefa
segue em andamento e nenhuma tentativa é contada. Se a reabertura declarada cabe na espera
máxima, o laço dorme até ela e retoma a mesma sessão (`claude --resume`), com a mesma
configuração e o mesmo contrato; se não cabe — um limite semanal, ou `--espera-maxima 0` —, ele
encerra dizendo quando reabre, e `--retomar` continua dali depois. Estouro sem horário de
reabertura no evento encerra sem adivinhar. As esperas, inclusive a do `--iniciar-em`, são do
próprio processo: a máquina precisa ficar ligada e sem suspender até lá.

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

### Tela de operação

```bash
cd /caminho/do/repo
uv run .claude/harness/tela.py
```

Uma janela em PySide6 para quem opera, com quatro abas:

- **Rodar** — escolhe a feature e o teto de iterações e solta o laço, com a saída ao vivo. A
  feature viaja pela variável `SPECIFY_FEATURE_DIRECTORY` do Spec Kit: nada é escrito no
  repositório. A caixa "Só o laço, sem o harness" grava `PERFIL_SO_LACO`, depois de mostrar o
  que deixa de ser verificado. "Começar às" passa `--iniciar-em`; "Retomar quando o limite de
  uso reabrir" e a espera máxima passam `--espera-maxima` (desmarcada, zero); "Continuar a
  sessão parada no limite" passa `--retomar`. Enquanto o laço espera — o horário de início ou a
  reabertura do limite —, a aba conta o tempo que falta, lido do que o próprio laço anuncia.
- **Tarefas** — as tarefas da feature com o estado do laço, as sessões de cada uma e a execução
  legível de cada sessão (o que o agente fez, o que o portão e os revisores decidiram); a
  sessão em andamento se atualiza sozinha. Uma sessão pode ser aberta no Claude Code numa cópia
  (`claude --resume <sessão> --fork-session`), sem tocar na original.
- **Modelos** — o modelo do agente do laço e dos dois revisores.
- **Regras de commit** — como sai a mensagem do commit da tarefa (formato, id, tipo por seção
  ou fase, rodapés), com a prévia numa tarefa de exemplo antes de gravar; o autor e a
  assinatura; a branch dos commits, as branches protegidas e o push; o tamanho máximo do
  commit de uma tarefa; o que nunca entra no commit; quem commita no modo só o laço. Um botão
  confere a mensagem escolhida contra o gancho `commit-msg` do repositório antes de gravar.

A tela só lê e grava o perfil instalado, num bloco próprio no fim dele, que a reinstalação
conserva; editar o perfil à mão dá o mesmo resultado. O PySide6 vem declarado
no próprio script, e o `uv` o baixa uma vez (~200 MB) num ambiente isolado. O laço não depende
da tela. No Linux, o Qt 6 pode pedir a biblioteca `xcb-cursor`: a tela avisa o comando de
instalação antes de abrir.

### Abrir uma conversa num repositório instalado

Sessão que só pergunta, lê ou revisa não cumpre tarefa de fila, e o portão não tem turno a
verificar. O vínculo por sessão já cobre isso sozinho — o marcador de turno é de quem o
gravou, e o portão libera a conversa alheia com um aviso. Para a sessão que editou código e
ainda assim não quer o portão, `RALPH_SEM_PORTAO=1` libera o turno sem rodar etapa nenhuma e
sem tocar em marcador.

### Desbloquear uma tarefa

Ato humano, e é só isto: ler a linha `Bloqueio:`, resolver a causa fora do laço, repor
`Estado: pendente` e `Tentativas: 0`. A linha `Bloqueio:` some sozinha — é parte do estado.

---

## 2. O perfil — o que varia por repositório

O critério de aceite da portabilidade é **instalar num repositório novo sem editar nenhum
`.sh`**. Tudo que varia está declarado em `perfil.sh`:

| Variável | O quê |
|---|---|
| `PERFIL_NOME` | nome do perfil, usado nas mensagens do portão |
| `PERFIL_ALVO` | a solution que `{alvo}` substitui nas etapas do portão; vazio quando não há |
| `PERFIL_FILA` | caminho da fila de tarefas, relativo à raiz |
| `PERFIL_FATOS` | arquivo de fatos verificados do repositório, oferecido ao agente |
| `PERFIL_PORTAO` | etapas do portão, na ordem, com `{alvo}` substituído pela solution |
| `PERFIL_SUITES` / `PERFIL_SUITES_MODO` | suítes declaradas e como selecioná-las (`todas`, `referencia`, `nenhuma`) |
| `PERFIL_ENV` | variáveis exportadas para o portão (por exemplo, desligar um gancho de pré-commit concorrente) |
| `PERFIL_NAO_VAZAMENTO` | liga ou desliga as varreduras de não-vazamento (padrão: desligada) |
| `PERFIL_GITLEAKS` | exige ou dispensa a varredura determinística de segredo (padrão: **exige**) |
| `PERFIL_REVISORES` | quais revisores rodam no turno. **Omitir dá os dois** (`task-reviewer` e `security-reviewer`); declarar restringe |
| `PERFIL_PRECEDENTES` | arquivo de precedentes do revisor |
| `PERFIL_TENTATIVAS_TETO` / `PERFIL_REENTRADA_TETO` | quando bloquear a tarefa e quando desistir de reverificar |
| `PERFIL_MODELO_LACO` / `PERFIL_MODELO_REVISOR_SEGURANCA` / `PERFIL_MODELO_REVISOR_TAREFA` / `PERFIL_MODELO_AUDITORIA` | o modelo do agente que executa a tarefa, o de cada revisor e o dos agentes da auditoria, passados na linha de comando de cada sessão: editar vale na próxima iteração, sem reinstalar (o instalador também escreve o `model:` das definições, para quem as chama à mão). Padrão: Opus, Opus, Sonnet e Opus |
| `PERFIL_AUDITORIA` / `PERFIL_AUDITORIA_A_CADA` / `PERFIL_AUDITORIA_ESCOPO` / `PERFIL_AUDITORIA_ACHADO` | a auditoria de segurança do que várias tarefas compuseram (três agentes, um por eixo, e um consolidador). Quando: `sob-demanda` (o padrão: só pelo botão da janela), `checkpoint` (ao fim de cada fase que o Spec Kit fecha com `**Checkpoint**:`), `fim-da-feature` ou `a-cada` com o número de tarefas. O que lê: `acumulado` (o padrão: o que mudou desde a última auditoria limpa e o código que isso alcança) ou `repositorio`. Achado: `para` (o padrão) ou `segue`, com o relatório em `.claude/harness/auditoria/`. Opção desconhecida, ou `a-cada` sem número, torna o perfil inválido |
| `PERFIL_SO_LACO` | `1` roda só o laço, sem o harness: o portão inteiro sai (build, estilo, testes, vermelho esperado, procedência, segredo, revisores, conferência do `[X]`), a sessão continua sem poder commitar, e o laço commita a tarefa que ganhou o `[X]` com o rodapé `Portao: desligado`; sessão sem o `[X]` conta tentativa. O laço anuncia o modo a cada rodada e grava `portao: desligado` em cada sessão. Padrão: `0` |
| `PERFIL_SO_LACO_COMMIT` | quem commita no modo só o laço: `laco` (o padrão) ou `extensao-git`, para o time que já usa o auto-commit da extensão git do Spec Kit. No segundo, o laço deixa de exigir o auto-commit desligado, libera o script dela à sessão e confere que cada sessão deixou um commit só, com o `[X]` da tarefa; nenhum conta tentativa, mais de um é guardado como commit por fora e a rodada para |
| `PERFIL_COMMIT_FORMATO` / `PERFIL_COMMIT_MODELO` / `PERFIL_COMMIT_ID` / `PERFIL_COMMIT_TIPOS` / `PERFIL_COMMIT_RODAPES` | a mensagem do commit da tarefa: `titulo` (a descrição, o padrão), `conventional` (`tipo: descrição`, com o tipo pela primeira regra `chave=tipo` contida na seção ou na fase; padrão `Tests=test`, `Setup=chore`, `*=feat`) ou `modelo` (texto livre com `{id}`, `{titulo}`, `{feature}`, `{historia}`, `{fase}`); `PERFIL_COMMIT_ID=1` põe o id da tarefa no título; os rodapés `tarefa` e `sessao` entram como trailer (`Tarefa: T002`, `Sessao: <id>`). Formato ou rodapé desconhecido torna o perfil inválido. Antes da rodada, o laço passa a mensagem da primeira tarefa aberta pelo gancho `commit-msg` do repositório (onde o `core.hooksPath` apontar), e não começa se ele recusar |
| `PERFIL_COMMIT_AUTOR_NOME` / `PERFIL_COMMIT_AUTOR_EMAIL` / `PERFIL_COMMIT_ASSINATURA` | quem assina o commit da tarefa: vazio herda o `git config` de quem roda; declarados (os dois juntos), separam no histórico o que o laço commitou, como autor e como quem commita. Assinatura `herda` (o padrão), `nunca` ou `exigir`; com assinatura, o laço confere antes da rodada que ela funciona sem pedir senha, e não começa se não funcionar |
| `PERFIL_COMMIT_BRANCH` / `PERFIL_BRANCHES_PROTEGIDAS` / `PERFIL_PUSH` / `PERFIL_PUSH_REMOTO` | em que branch o laço commita: `atual` (o padrão), `feature` (`laco/<feature>`, retomada nas rodadas seguintes) ou `rodada` (`laco/<feature>/<carimbo>`); em branch protegida (padrões de nome, como `main` ou `release/*`; vazio por omissão) a rodada não começa. O push é `nunca` (o padrão) ou `fim-da-rodada`, para o remoto declarado (`origin`), qualquer que seja o fim da rodada, e nunca para branch protegida |
| `PERFIL_COMMIT_MAX_ARQUIVOS` / `PERFIL_COMMIT_MAX_LINHAS` | tamanho máximo do commit de uma tarefa, em arquivos e em linhas acrescentadas mais removidas; acima disso o portão retém e conta tentativa, com a lista do que entrou. `0` é sem teto, o padrão |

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

`PERFIL_REVISORES` erra para o mesmo lado, e por motivo próprio: **revisar de menos por omissão
é a direção errada de errar**, então quem quiser menos declara menos e a decisão fica escrita.
Nome que não corresponda a uma definição instalada é recusado pelo instalador, e o portão, se o
perfil for editado depois, segura o commit dizendo o nome que não achou: nenhum commit sai sem o
veredito de todos os revisores do perfil.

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
