# Achar a conversa de uma iteração do laço

Cada iteração do `ralph.sh` roda o agente em modo headless num processo novo, o que cria uma
sessão própria. O `.jsonl` de cada sessão fica no diretório de projetos do agente, num
subdiretório derivado do caminho do repositório — por exemplo, um repositório em
`C:\Users\<voce>\Documents\<repo>` vira

```
C:\Users\<voce>\.claude\projects\c--Users-<voce>-Documents-<repo>\<session-id>.jsonl
```

Sessões headless não aparecem na lista de retomada da extensão nem do CLI interativo — só o
arquivo em disco existe. Retomar pelo id funciona mesmo sem ela estar listada:

```bash
claude --resume <session-id>
```

Os comandos abaixo são de Git Bash, que é onde `grep` e `ls -t` existem.

## Onde pegar o id de uma iteração normal

Toda iteração imprime a linha e também grava um índice cumulativo em
`$TMPDIR/ralph-sessoes.log` (no Windows, o mesmo arquivo que o Explorer alcança por `%TEMP%`).
Uma linha por iteração:

```
<carimbo-da-corrida>-iter<N>  <session-id>  <commit-curto>  <mensagem-do-commit>
```

Para achar a sessão de uma tarefa específica, busque pelo título dela — que é a mensagem do
commit:

```bash
grep "<trecho do título da tarefa>" "$TMPDIR/ralph-sessoes.log"
claude --resume <session-id-da-linha>
```

### Como o id é extraído

O evento de inicialização, primeira linha do fluxo de cada sessão, carrega o identificador
da sessão. O script lê o `.jsonl` da iteração depois que o processo termina, filtra esse
evento e grava o campo — não é uma chamada extra à API, só leitura do log que já existia.
Sem `jq` instalado, a extração cai numa leitura textual do mesmo campo, e a renderização
legível do fluxo no terminal fica desligada: o transcript continua inteiro no arquivo de log.

### Limitação conhecida

O índice só é gravado **se a iteração terminar em commit**. Uma iteração que morre antes do
commit — por exemplo o portão estourando o teto de tempo do gancho — não deixa linha ali,
mesmo tendo rodado e gasto tempo e custo de verdade.

Para essas, liste por data no diretório de projetos e depois confirme o conteúdo, em vez de
confiar só no horário: duas sessões próximas no tempo podem pertencer a tarefas diferentes, e
uma delas pode ser a sub-sessão do revisor. O jeito confiável é procurar, dentro do `.jsonl`,
por um arquivo que só aquela tarefa cria:

```bash
grep -l '"file_path".*<arquivo que só aquela tarefa materializa>' <dir-de-projetos>/*.jsonl
```

## Achar a sub-sessão do revisor

O portão, antes de commitar a tarefa do turno, chama cada revisor declarado no perfil num
processo à parte — **uma sub-sessão por revisor**, não uma por turno:

```bash
claude --print --agent <nome do revisor>
```

Sem identificador de sessão fixado, então essa chamada também cria uma sessão headless
própria, salva no mesmo diretório, não listada — mesmo caso das iterações do laço, mas ela
**não** entra no índice de sessões, que só grava a sessão principal da iteração. Fica só o
`.jsonl` em disco.

Para achar: o prompt que a chamada envia começa sempre com o mesmo texto fixo, então é o
padrão de busca mais confiável — mais que hora ou tamanho de arquivo, que confundem sessão
principal com sub-sessão quando rodam próximas no tempo:

```bash
grep -l "Emita o relatorio SEM a linha de supressao" <dir-de-projetos>/*.jsonl
```

Cada resultado é uma revisão que rodou. O texto é o mesmo para todos os revisores — é o prompt
do portão, não a definição do agente —, então um turno com dois revisores devolve dois
resultados, e achar só um é sinal de que o outro nem chegou a rodar. Para saber de qual tarefa:
a mesma busca com `grep -A5` mostra o bloco da tarefa colado logo depois do cabeçalho
`=== BLOCO DA TAREFA ===`.

Se o gancho estourar o teto de tempo enquanto essa sub-sessão está rodando, ela é abandonada
no meio — gastou tempo e custo, mas não produziu veredito nem aparece em nenhum índice. Só o
`.jsonl` sobra, e é achado do mesmo jeito.
