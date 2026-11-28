# Achar a conversa de uma iteração do laço

Cada iteração do `ralph.sh` roda o agente em modo headless num processo novo, com uma sessão
própria. O id da sessão é gerado pelo laço antes de abri-la e passado ao agente por
`--session-id`; o mesmo id vai para o marcador de turno, para o estado da tarefa e para o nome
dos logs.

## Onde está o que aconteceu com uma tarefa

No estado do laço, `.claude/harness/estado/<feature>.json`. Cada tarefa tem a lista das
sessões que o laço abriu para ela, em ordem:

```json
"T003": {
  "estado": "em-andamento",
  "tentativas": 1,
  "sessoes": [
    {"sessao": "<id>", "inicio": "...", "fim": "...", "desfecho": "sem-commit",
     "log_fluxo": ".claude/harness/logs/<feature>/T003/<carimbo>-<id>.jsonl",
     "log_ganchos": ".claude/harness/logs/<feature>/T003/<carimbo>-<id>.log"},
    {"sessao": "<id>", "...": "...", "desfecho": "commit", "commit": "1a2b3c4"}
  ]
}
```

`desfecho` é um de `commit`, `sem-commit`, `bloqueada`, `infra-portao`, `api-sem-inicio` e
`api-cortada`. Uma sessão sem `fim` é a que o laço abriu e não viu voltar — o processo do laço
morreu no meio, por exemplo.

A sessão `bloqueada` que deixou trabalho na árvore tem também `trabalho_guardado`: a referência
do git, `refs/harness/bloqueadas/<feature>/<Txxx>/<sessão>`, onde o laço guardou esse trabalho
antes de limpar a árvore e seguir para a próxima tarefa. Para ver, `git show <referência>`;
para recuperar, `git cherry-pick --no-commit <referência>` e `git reset -q`.

Os dois logs ficam dentro do diretório do harness, que o controle de versão exclui e que
ninguém limpa: o laço não apaga, e a limpeza de diretório temporário do sistema não alcança.

- `.jsonl` — o fluxo de eventos da sessão, como o agente o emitiu.
- `.log` — o arquivo de depuração do agente, onde está a saída dos ganchos: o que o portão
  rodou, reprovou e commitou.

A rodada também grava uma linha por iteração em `$TMPDIR/ralph-sessoes.log`, com o id da
sessão e o desfecho. É o resumo da rodada no terminal de quem a soltou; o registro que dura é
o estado.

## Retomar a conversa

A transcrição da sessão fica no diretório de projetos do agente, num subdiretório derivado do
caminho do repositório — por exemplo, um repositório em `C:\Users\<voce>\Documents\<repo>` vira

```
C:\Users\<voce>\.claude\projects\c--Users-<voce>-Documents-<repo>\<session-id>.jsonl
```

Sessões headless não aparecem na lista de retomada da extensão nem do CLI interativo, e o
agente apaga a transcrição depois do período de limpeza dele (`cleanupPeriodDays`, 30 dias por
padrão). Enquanto ela existir, retomar pelo id funciona mesmo sem ela estar listada:

```bash
claude --resume <session-id>
```

Depois disso, o `.jsonl` do diretório de logs do harness continua com o fluxo inteiro.

Os comandos abaixo são de Git Bash, que é onde `grep` e `ls -t` existem.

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
