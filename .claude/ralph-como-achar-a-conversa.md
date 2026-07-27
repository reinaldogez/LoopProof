# Achar a conversa de uma iteração do ralph

Cada iteração do `ralph.sh` roda `claude -p` num processo novo, o que cria uma
sessão própria. O `.jsonl` de cada sessão fica em

```
C:\Users\reina\.claude\projects\c--Users-reina-Documents-fcg-notifications-fn\<session-id>.jsonl
```

mas sessões headless (`-p`) não aparecem na lista de `/resume` da extensão nem
do CLI interativo — só o arquivo em disco existe. `claude --resume
<session-id>` abre a conversa mesmo sem ela estar listada.

Os comandos de busca abaixo são Git Bash (é onde `grep`/`ls -t` existem); os
caminhos de pasta são dados em formato Windows, pra colar direto no Explorer.

## Onde pegar o id de uma iteração normal

Toda iteração agora imprime a linha, e também grava um índice cumulativo em:

```
C:\Users\reina\AppData\Local\Temp\ralph-sessoes.log
```

(esse é o caminho real; `%TEMP%` na barra de endereço do Explorer leva direto
lá — testado. `/tmp/ralph-sessoes.log` é o mesmo arquivo, só que como o Git
Bash enxerga.) Uma linha por iteração:

```
<carimbo-da-corrida>-iter<N>  <session-id>  <commit-curto>  <mensagem-do-commit>
```

Para achar a sessão de uma tarefa específica, no Git Bash:

```bash
grep "Roteamento" /tmp/ralph-sessoes.log
claude --resume <session-id-da-linha>
```

### Como o id é extraído

O evento `system/init`, primeira linha do stream de cada sessão, carrega
`session_id`. O script lê `iter-$i.jsonl` (o mesmo arquivo que o `render` já
consome para o terminal) depois que o processo termina, filtra esse evento e
grava o campo — não é uma chamada extra à API, só leitura do log que já existia.

### Limitação conhecida

O índice em `ralph-sessoes.log` só existe a partir de quando essa captura foi
acrescentada ao script, e só é gravado **se a iteração terminar em commit**.
Uma iteração que morre antes do commit (por exemplo o gate estourando o
timeout do hook Stop — ver abaixo) não deixa linha ali, mesmo tendo rodado e
gasto tempo/custo de verdade.

Para essas, ou para sessões de antes da captura existir: liste por data —

```bash
ls -lt "/c/Users/reina/.claude/projects/c--Users-reina-Documents-fcg-notifications-fn/"
```

— e depois confirme o conteúdo em vez de confiar só no horário: duas sessões
próximas no tempo podem pertencer a tarefas diferentes (uma delas pode ser uma
sub-sessão do task-reviewer, ver seção abaixo). O jeito confiável é procurar,
dentro do `.jsonl`, por um arquivo que só aquela tarefa cria:

```bash
grep -l '"file_path".*Startup\.cs' "/c/Users/reina/.claude/projects/c--Users-reina-Documents-fcg-notifications-fn/"*.jsonl
```

(troca `Startup\.cs` por qualquer arquivo que a tarefa em questão materializa,
conforme a lista em `tasks-fcg-notifications-fn.md`).

## Achar a sub-sessão do task-reviewer

O `build-gate.sh`, antes de commitar a tarefa do turno, chama o agente revisor
num processo `claude` à parte (`_review_invoke` em `lib-review.sh`):

```bash
claude --print --agent task-reviewer
```

Sem `--session-id`, então essa chamada também cria uma sessão headless própria,
salva no mesmo diretório de projetos acima, não listada — mesmo caso das
iterações do ralph, mas ela **não** entra no `ralph-sessoes.log` (esse índice
só grava a sessão principal da iteração). Fica só o `.jsonl` em disco.

Pra achar: o prompt que a chamada envia começa sempre com o mesmo texto fixo
(linhas 37–44 de `lib-review.sh`), então é o padrão de busca mais confiável —
mais confiável que hora ou tamanho de arquivo, que podem confundir sessão
principal com sub-sessão quando rodam próximas no tempo:

```bash
grep -l "Emita o relatorio SEM a linha de supressao" "/c/Users/reina/.claude/projects/c--Users-reina-Documents-fcg-notifications-fn/"*.jsonl
```

Cada resultado é uma revisão que rodou. Pra saber de qual tarefa: a mesma busca
com `grep -A5` mostra o bloco da tarefa colado logo depois do cabeçalho
`=== BLOCO DA TAREFA ===`, que começa com `## T<n> — <título>`.

Se o hook estourar o `timeout` (1800s, configurado em
`.claude/settings.json`) enquanto essa sub-sessão está rodando, ela é
abandonada no meio — gastou tempo e custo, mas não produziu veredito nem
aparece em nenhum índice. Só o `.jsonl` sobra, e é achado do mesmo jeito.
