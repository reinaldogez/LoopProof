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
4. O artefato de tarefas nomeado no contrato do repositório — a fila de trabalho e o estado
   de cada tarefa.
5. Sob demanda, quando a tarefa exigir: os artefatos de planejamento nomeados no contrato do
   repositório.

Não reescrever de memória o que essas fontes já dizem. Consultá-las.

## Seleção da tarefa

Antes de escolher: se alguma tarefa com `Fila: loop` estiver com `Estado: em-andamento`,
ela é a tarefa desta iteração. Retomá-la de onde está, sem escolher outra e sem refazer
o que já está no disco. As regras de escolha abaixo valem apenas quando nenhuma tarefa
está em-andamento.

A cada iteração, executar exatamente uma tarefa, escolhida assim:

1. Elegível é a tarefa com `Fila: loop`, `Estado: pendente`, e todas as tarefas
   de `Depende de` com `Estado: concluída`.
2. Entre as elegíveis, a primeira na ordem do arquivo.
3. Marcar `Estado: em-andamento` antes de começar; `Estado: concluída` ao terminar.
4. Tarefas com `Fila: manual` nunca são executadas nem alteradas. Se não houver
   nenhuma elegível, encerrar sem editar nada.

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

Nenhuma das duas é detectável pelo compilador. São responsabilidade de quem escreve.

## Gate de conclusão de tarefa

Os comandos do portão estão declarados no contrato do repositório. Eles são executados pelo
gate ao fim de todo turno que tocou arquivo, e o turno é recusado enquanto algum estiver
vermelho. As asserções específicas que a tarefa declara em `Pronto quando` **não** são
executadas pelo gate: execute cada uma você mesmo antes de marcar a tarefa como concluída, e
reporte a saída. Não pedir aprovação humana antes de editar.

O gate pode devolver uma tarefa de `concluída` para `em-andamento` quando recusa o commit —
índice vazio, vazamento estrutural, segredo no índice, finding de revisão, ou falha do próprio
commit. Isso não é alguém desfazendo o trabalho: leia a mensagem no fluxo de erro, corrija a
causa, conclua de novo.

Cada reprovação por veredito de código conta uma tentativa na tarefa. Na terceira, a tarefa é
marcada `bloqueada`, ganha uma linha `Bloqueio:` com o resumo da causa, e o turno é liberado.
Isto vale igual para build, estilo, teste, vazamento, segredo e revisão: um só teto, um só
significado.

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

Tarefa `bloqueada` não volta sozinha. O laço para na primeira iteração que a encontra, e anuncia
o identificador dela. O desbloqueio é do humano, e é exatamente isto:

1. Ler a linha `Bloqueio:` do bloco da tarefa e resolver a causa fora do laço.
2. Repor `Estado: pendente` e `Tentativas: 0` no bloco.

A linha `Bloqueio:` **não** precisa ser apagada à mão: ela é parte do estado e some sozinha
quando `Estado` deixa de ser `bloqueada`. Apagar campo e esquecer a linha era o que fazia toda
rodada seguinte morrer na primeira iteração.

## Handoff

Ao concluir uma tarefa, acrescentar ao arquivo de fatos do repositório apenas o que a próxima
tarefa erraria sem saber: fato do repositório custoso de redescobrir, desvio do que o plano
previa, restrição externa encontrada, ou dívida deixada para uma tarefa nomeada. Citar o fato
técnico, nunca a procedência.
