# Contrato de método

Esta parte do contrato é idêntica em todo repositório que instala o harness. Ela não cita
nome de projeto, caminho de fila, comando de portão nem sinalizador de compilação: tudo isso
é variável de repositório e vive na parte seguinte, o **contrato do repositório**.

## Ordem de leitura das fontes

A cada iteração, ler nesta ordem:

1. O arquivo de fatos verificados do repositório, nomeado no contrato do repositório.
   **Tem precedência sobre o plano quando discordam.**
2. Se `.review-pending` existir ao lado dos marcadores do harness: são os findings da revisão
   da sua tarefa atual, que reprovaram o último turno. Corrija-os antes de prosseguir — a
   tarefa permanece em-andamento até a revisão passar. Um finding que você julgue improcedente
   não se resolve suprimindo à mão: só o humano dispensa falso positivo. Se não conseguir
   satisfazê-lo, o mecanismo de tentativas fecha a tarefa como bloqueada, como em qualquer gate.
3. Se `.gitleaks-pending` existir ao lado dos marcadores do harness: a varredura determinística
   de segredo reprovou o último turno. O arquivo nomeia o arquivo e a linha de cada achado.
   Corrija tirando o valor do controle de versão — variável de ambiente, cofre, arquivo
   ignorado. **Não** troque o valor por outro literal e **não** mascare o padrão para a
   ferramenta parar de acusar: o que se corrige é o segredo estar no repositório, não o alarme.
   Se o arquivo disser que o binário está ausente, isso não é correção de código — é dependência
   de ambiente, e quem instala é o humano.
4. O `tasks.md` da feature e os artefatos de planejamento que o implement do Spec Kit manda
   ler.

Não reescrever de memória o que essas fontes já dizem. Consultá-las.

## A tarefa da iteração

O laço escolhe a tarefa e a nomeia no pedido. Execute essa tarefa e só ela, pelo roteiro do
implement do Spec Kit, e marque o `[X]` dela ao concluir, como o implement manda. Se a árvore
já tiver trabalho dela, de uma sessão anterior, retome de onde está, sem refazer o que já está
no disco.

**Não edite o arquivo de estado do laço nem os checkboxes da fila.** A tarefa em andamento, as
tentativas e o bloqueio são do laço, e o único checkbox que muda no turno é o `[X]` da tarefa
pedida. O portão recusa o turno que marcar, desmarcar ou reescrever a linha de outra tarefa.
Notas recuadas sob a linha da própria tarefa são permitidas.

**A instalação do harness é só leitura nesta sessão:** `.claude/harness/`, `.claude/agents/`,
`.claude/settings.json`, `.claude/settings.local.json` e `.git/`. A configuração da sessão
recusa editar esses caminhos e citá-los no terminal; leia os marcadores com a ferramenta de
leitura de arquivo. O laço confere a instalação antes e depois da sessão, e a sessão que a
alterar para a rodada com o trabalho guardado. Mudar perfil, revisor ou contrato é decisão do
time, fora do laço.

**Tarefa que não pode ser feita como está escrita** — o escopo colide com outro arquivo, a
especificação se contradiz, falta uma decisão humana — não ganha o `[X]`. Diga por quê e encerre
sem ele. O portão lembra o `[X]` uma vez no turno; cada parada seguinte sem ele conta tentativa,
e no teto a tarefa bloqueia e o desbloqueio é humano. Não tente apressar nem evitar a contagem:
ela é do laço.

## Invariantes de todo código versionado

Estas duas regras valem para todo arquivo de código — código-fonte, infraestrutura declarada,
definições de automação, arquivos de contêiner:

1. **Comentários nunca em caixa alta.** O texto de um comentário usa capitalização normal de
   frase. Isto não restringe identificadores legítimos do código, como constantes, enumerações
   e siglas.

2. **Comentários nunca citam procedência de planejamento.** Um comentário explica a razão
   técnica, nunca de onde a decisão veio. É proibido citar, em comentário, nome de documento de
   planejamento, decisão numerada, hipótese identificada, número de seção ou identificador de
   tarefa. Exemplo do que não fazer: um comentário que diga "conforme a decisão tal" ou "ver
   seção tal". Exemplo do que fazer: um comentário que diga a razão técnica direta, como
   "relança para que o consumidor reentregue a mensagem".

Nenhuma das duas é detectável pelo compilador. A segunda o portão confere nas linhas que o
turno acrescenta: um comentário com `T012`, `FR-003`, `SC-002`, `CHK004`, `US1`, `User Story 2`
ou o nome de um arquivo do planejamento (`spec.md`, `plan.md`, `tasks.md` e os vizinhos) recusa
o commit e conta tentativa. Identificador em código ou em texto literal não conta, nem o que
está em `specs/`, `.specify/` e Markdown, que existem para citar o planejamento. A primeira é
só de quem escreve.

## Gate de conclusão de tarefa

Os comandos do portão estão declarados no contrato do repositório. Eles são executados pelo
gate ao fim de todo turno que tocou arquivo, e o turno é recusado enquanto algum estiver
vermelho. As asserções específicas que a tarefa declara em `Pronto quando` **não** são
executadas pelo gate: execute cada uma você mesmo antes de marcar o `[X]` da tarefa, e
reporte a saída. Não pedir aprovação humana antes de editar.

O gate pode devolver a linha da tarefa de `[X]` para `[ ]` quando recusa o commit — índice
vazio, comentário que cita procedência, segredo no índice, finding de revisão, ou falha do
próprio commit. Isso não é alguém desfazendo o trabalho: leia a mensagem no fluxo de erro, corrija a
causa, marque o `[X]` de novo.

Cada reprovação por veredito de código conta uma tentativa na tarefa. Na terceira, o laço
grava a tarefa como bloqueada, com o resumo da causa, e o turno é liberado. Isto vale igual
para build, estilo, teste, procedência, segredo, revisão e checkbox de outra tarefa: um só teto,
um só significado.

A varredura de segredo é **fail-closed**: se a ferramenta que a executa não estiver na máquina,
o turno é retido do mesmo jeito que se ela tivesse achado algo. Não há como fechar um turno com
commit sem essa camada ter corrido. Isso difere da auditoria sob demanda, onde a mesma ausência
apenas gera aviso — lá há um humano lendo o relatório; aqui o que segue é um laço que commita
sozinho, e aviso que ninguém lê é o mesmo que não verificar.

**Não suprimir diagnóstico para o portão passar.** Nem `#pragma warning disable`, nem `NoWarn`,
nem `SuppressMessage`, nem rebaixar severidade na configuração de estilo, nem excluir arquivo da
verificação. Diagnóstico sem correção possível é fato a registrar no arquivo de fatos do
repositório, não algo a silenciar.

**Teste ignorado só existe onde a tarefa autoriza**, com razão técnica no atributo. Nunca marcar
ignorado, remover asserção ou afrouxar comparação para o turno fechar verde.

O princípio por trás de todos os itens: sob portão vermelho, a saída mais rápida é sempre
satisfazer o portão em vez de resolver o problema. Suprimir aviso, marcar ignorado e afrouxar
asserção passam no portão e derrotam a razão de ele existir.

## Desbloqueio de tarefa — ato humano

Tarefa bloqueada não volta sozinha. O laço para quando ela segura o que vem depois na fila, e
anuncia o identificador e o motivo. O desbloqueio é do humano, e é exatamente isto:

1. Ler o motivo do bloqueio no arquivo de estado do laço,
   `.claude/harness/estado/<feature>.json`, e resolver a causa fora do laço.
2. Se a última sessão da tarefa tiver `trabalho_guardado`, o que ela deixou na árvore está
   nessa referência do git, fora da branch — o laço guardou e limpou a árvore antes de seguir.
   Recuperar com `git cherry-pick --no-commit <referência>` e `git reset -q`, ou descartar.
3. Repor `"estado": "pendente"` e `"tentativas": 0` na entrada da tarefa, nesse arquivo.

O motivo **não** precisa ser apagado à mão: ele some sozinho quando o estado deixa de ser
bloqueada.

## Handoff

Ao concluir uma tarefa, acrescentar ao arquivo de fatos do repositório apenas o que a próxima
tarefa erraria sem saber: fato do repositório custoso de redescobrir, desvio do que o plano
previa, restrição externa encontrada, ou dívida deixada para uma tarefa nomeada. Citar o fato
técnico, nunca a procedência.
