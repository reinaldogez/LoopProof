# Contrato do repositório

Este arquivo é lido automaticamente a cada iteração. Ele fixa invariantes que valem para todo código deste repositório e a ordem de leitura das fontes de contexto.

## Ordem de leitura das fontes

A cada iteração, ler nesta ordem:

1. `.specify/repo-facts.md` — fatos verificados do repositório. **Tem precedência sobre o plano quando discordam.**
2. Se `.review-pending` existir ao lado dos marcadores do harness: são os findings da revisão da sua tarefa atual, que reprovaram o último turno. Corrija-os antes de prosseguir — a tarefa permanece em-andamento até a revisão passar. Um finding que você julgue improcedente não se resolve suprimindo à mão: só o humano dispensa falso positivo. Se não conseguir satisfazê-lo, o mecanismo de tentativas fecha a tarefa como bloqueada, como em qualquer gate.
3. O artefato de tarefas `.specify/tasks-fcg-notifications-fn.md` — a fila de trabalho e o estado de cada tarefa.
4. Sob demanda, quando a tarefa exigir: o plan do serviço `.specify/fcg-notifications-fn-plan.md`, a especificação do serviço `.specify/fcg-notifications-fn-spec.md`, o documento de deltas do sistema `.specify/system-delta.md` , o documento de pesquisa `.specify/research-fase3.md` .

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

Estas duas regras valem para todo arquivo de código — código-fonte, infraestrutura declarada, definições de automação, arquivos de contêiner:

1. **Comentários nunca em caixa alta.** O texto de um comentário usa capitalização normal de frase. Isto não restringe identificadores legítimos do código, como constantes, enumerações e siglas.

2. **Comentários nunca citam procedência de planejamento.** Um comentário explica a razão técnica, nunca de onde a decisão veio. É proibido citar, em comentário, nome de documento de planejamento, decisão numerada, hipótese identificada, número de seção ou identificador de tarefa. Exemplo do que não fazer: um comentário que diga "conforme a decisão tal" ou "ver seção tal". Exemplo do que fazer: um comentário que diga a razão técnica direta, como "relança para que o consumidor reentregue a mensagem".

Nenhuma das duas é detectável pelo compilador. São responsabilidade de quem escreve.

## Exclusão estrutural

Nenhum arquivo versionado pode ter nome que denuncie a existência da camada de planejamento. A exclusão é sempre estrutural, pela via de exclusão local do controle de versão, nunca por um arquivo de ignore rastreado, e nunca por menção nominal em comentário. Este próprio arquivo e os artefatos de planejamento não são versionados.

## Gate de conclusão de tarefa

Uma tarefa de código só está concluída quando estes três comandos passam:

```
dotnet build
dotnet format style --verify-no-changes
dotnet test
```

Os três são executados pelo gate ao fim de todo turno que tocou arquivo, e o turno é recusado
enquanto algum estiver vermelho. As asserções específicas que a tarefa declara em `Pronto quando`
**não** são executadas pelo gate: execute cada uma você mesmo antes de marcar a tarefa como
concluída, e reporte a saída. Não pedir aprovação humana antes de editar.

O gate pode devolver uma tarefa de `concluída` para `em-andamento` quando recusa o commit —
índice vazio, vazamento estrutural, ou falha do próprio commit. Isso não é alguém desfazendo o
trabalho: leia a mensagem no fluxo de erro, corrija a causa, conclua de novo.


## Como o repositório compila

- Estilo é verificado, não sugerido. `EnforceCodeStyleInBuild` está ligado, mas as regras do
  `.editorconfig` têm severidade de aviso e `TreatWarningsAsErrors` está desligado: portanto
  `dotnet build` fica **verde** com violação de estilo, e quem reprova é
  `dotnet format style --verify-no-changes`. A reprovação dele é falha real, não ruído.
- `TreatWarningsAsErrors` está desligado **de propósito** e não se reintroduz. Os pacotes da
  nuvem emitem avisos originados dentro das próprias bibliotecas, sem correção possível deste
  lado; tratá-los como erro quebra o build sem saída.
- O formatador roda no build local e formata os arquivos. Não desligar, não trocar por
  verificação, não rodar com exclusão de caminho.
- **Não suprimir diagnóstico para o portão passar.** Nem `#pragma warning disable`, nem
  `NoWarn`, nem `SuppressMessage`, nem rebaixar severidade no `.editorconfig`, nem excluir
  arquivo da verificação. Diagnóstico sem correção possível é fato a registrar em
  `repo-facts.md`, não algo a silenciar.
- **Teste ignorado só existe onde a tarefa autoriza**, com razão técnica no atributo. Nunca
  marcar ignorado, remover asserção ou afrouxar comparação para o turno fechar verde.
- `Directory.Build.props`, `.editorconfig` e `nuget.config` só são alterados por tarefa que os
  nomeie. Se o build exigir mudança em um deles fora dessas tarefas, pare e registre em vez
  de ajustar.

O princípio por trás de todos os itens: sob portão vermelho, a saída mais rápida é sempre
satisfazer o portão em vez de resolver o problema. Suprimir aviso, marcar ignorado e afrouxar
asserção passam no portão e derrotam a razão de ele existir.

## Handoff

Ao concluir uma tarefa, acrescentar a `repo-facts.md` apenas o que a próxima tarefa erraria sem saber: fato do repositório custoso de redescobrir, desvio do que o plano previa, restrição externa encontrada, ou dívida deixada para uma tarefa nomeada. Citar o fato técnico, nunca a procedência.
