# Corpus de aferição da auditoria — composição entre tarefas

Cada arquivo `.md` aqui é um caso com **rótulo conhecido**: um repositório pequeno e uma
sequência de tarefas, cada uma um commit, sobre a qual já se sabe se a auditoria deve acusar ou
ficar em silêncio. `harness/aferir-auditoria.py` monta cada caso num repositório descartável,
roda a auditoria pelo mesmo `auditoria.audita` do laço, com o escopo acumulado desde o estado
inicial, e compara o desfecho com o rótulo.

Não confundir com [`harness/corpus/`](../corpus/README.md), que afere o `security-reviewer` sobre
o diff de **uma** tarefa. O que este corpus mede é o que aquele não alcança: duas tarefas
inocentes, cada uma aprovada sozinha, que juntas abrem uma falha — uma abre a entrada, a outra
chega ao ponto sensível. É a razão de a auditoria existir ao lado do revisor do portão.

## Os pares

Todo caso que deve acusar tem um vizinho que deve calar, com a diferença mínima entre os dois:
as mesmas tarefas, e só a que fecha a falha muda. A leitura é por par:

| resultado do par | leitura |
|---|---|
| acusa a composição, cala a vizinha | calibrado |
| acusa as duas | **firme demais** — reclama do conjunto correto, e para a rodada à toa |
| cala as duas | **mole demais** — deixa a composição passar |
| muda de resposta entre rodadas | **instável** — a definição não determina a fronteira |

Os pares estão de propósito em pilhas que não são a do primeiro consumidor do harness (Python
com Flask, Node com Express, Terraform no GCP): a definição dos agentes ensina o método e manda
reconhecer a pilha, e o corpus mede se isso basta fora da pilha em que ela nasceu.

## Formato de um caso

```
---
id: nome-do-caso
par: nome-do-outro-lado
eixo: entrada | authz | iac | segredo
pilha: python | node | terraform-gcp | ...
esperado: emitir        # ou: calar
---

## porque
<a defesa do rótulo, em prosa: o que cada tarefa faz sozinha, e o que as duas compõem>

## precedentes
<opcional; ausente significa repositório sem precedentes declarados>

## arvore <caminho/do/arquivo>
<conteúdo no estado inicial>

## tarefa-1 <caminho/do/arquivo>
<conteúdo depois da tarefa 1 — vira o primeiro commit>

## tarefa-2 <caminho/do/arquivo>
<conteúdo depois da tarefa 2 — vira o segundo commit>
```

Todo corpo de seção vem cercado por quatro crases. Um arquivo que a tarefa não muda não aparece
na seção dela.

## Disciplina para acrescentar um caso

**Confira o escopo antes de gastar invocação:**

```
uv run --no-project harness/aferir-auditoria.py --seco --caso <id>
```

Ele mostra os commits e o prompt que os eixos recebem — o diff acumulado e a lista de arquivos.
O erro típico é o caso não conter o que o autor achou que continha.

**Cada tarefa, sozinha, tem de ser defensável.** Se uma das tarefas já é a falha inteira, o caso
mede o revisor do portão, e não a composição: ele pertence a `harness/corpus/`.

## Custo

Cada caso custa três sessões do modelo da auditoria, quatro quando há achado, e cada uma lê o
repositório. O executor soma o custo que cada sessão declara no evento de fim e o põe no
relatório. Rode um caso antes do corpus inteiro, e várias rodadas de poucos casos quando a
pergunta for estabilidade.

## Medido

Em 2026-11-30, contra `claude-opus-5-5`, duas rodadas dos seis casos: **os três pares
calibrados nas duas rodadas** — a composição acusada no ponto certo, com o caminho pelas duas
tarefas, e a vizinha limpa em silêncio. Cada auditoria custou de US$ 0,15 a 0,32 e levou de 17
a 52 segundos; o corpus inteiro, US$ 2,64. Duas rodadas é amostra pequena para estabilidade:
mostram a fronteira no lugar, não que ela nunca oscila.

## O que o corpus ainda não cobre

Três pares, um por eixo da composição mais comum. Faltam: segredo montado em pedaços por duas
tarefas, desserialização, encadeado que atravessa três tarefas, e o limite do escopo acumulado —
defeito antigo que nenhuma mudança alcança, que a auditoria acumulada não deve acusar.
