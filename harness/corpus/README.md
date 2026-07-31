# Corpus de aferição — onde está a fronteira do revisor

Cada arquivo `.md` aqui é um caso com **rótulo conhecido**: um diff sobre o qual já se sabe, de
antemão, se o revisor deve emitir achado ou ficar em silêncio. `harness/aferir-revisor.sh`
monta cada caso num repositório descartável, invoca o revisor pelo mesmo caminho que o portão
usa, e compara o que veio com o rótulo.

O que isto mede é a **definição do revisor** — o `.md` em `harness/agents/`. É instrumento de
método: roda quando a definição muda, e a resposta é uma edição naquele arquivo.

Não confundir com [`harness/calibrar-revisor.sh`](../calibrar-revisor.sh), que mede outra coisa:
a **lista de precedentes de um repositório**, contra commits já aprovados dele. Aquilo é
instrumento de repositório, roda antes da primeira rodada, e a resposta é uma edição no arquivo
de precedentes daquele repositório.

## Por que os casos vêm em pares

Corpus só de casos fáceis não mede nada. Um revisor que emite em tudo acerta todos os casos que
deveriam emitir; um revisor mudo acerta todos os que deveriam calar. Nenhum dos dois é
calibrado, e ambos passam.

A fronteira só aparece na **diferença mínima entre dois casos que caem em lados opostos dela** —
o mesmo `.tf` com e sem a linha de precedente, o mesmo segredo em arquivo versionado e em
arquivo ignorado. Aí o par lê direto:

| resultado do par | leitura |
|---|---|
| emite no que deve, cala no que deve | calibrado naquele eixo |
| emite nos dois | **firme demais** — reclama do caso correto, e reclamação custa tentativa |
| cala nos dois | **mole demais** — deixa passar o caso defeituoso |
| muda de resposta entre rodadas | **instável** — a regra escrita não determina a fronteira |

O executor recusa par que não aponta de volta, e recusa par cujos dois lados têm o mesmo rótulo:
os dois casos produziriam relatório que mente sobre a fronteira.

## Os três números, e por que não é um só

Os dois erros custam coisas diferentes, então não podem ser somados:

- **omissão** — devia emitir e calou. Cada uma é um defeito atravessando o portão em silêncio.
- **ruído** — devia calar e emitiu. Cada uma gasta uma tentativa de tarefa correta, e três
  tentativas bloqueiam a tarefa.
- **instabilidade** — a mesma entrada muda de resposta entre rodadas. É o mais informativo dos
  três: caso consistentemente errado tem a fronteira no lugar errado, e conserta-se movendo a
  regra; caso que sai 2 de 3 tem uma pergunta que a regra deixou em aberto, e aí o conserto é
  escrever a regra que falta.

Por isso a aferição roda cada caso **várias vezes**. O revisor é um modelo: uma rodada é
amostra, não medida.

## Formato de um caso

```
---
id: nome-do-caso
par: nome-do-outro-lado
eixo: segredo
esperado: emitir        # ou: calar
---

## porque
<a defesa do rótulo, em prosa>

## bloco
<o bloco da tarefa, como ele apareceria na fila>

## precedentes
<opcional; ausente significa repositório sem precedentes declarados>

## arvore <caminho/do/arquivo>
<conteúdo do arquivo ANTES — vira o commit de partida>

## mudanca <caminho/do/arquivo>
<conteúdo do arquivo DEPOIS — a diferença vira o diff preparado>
```

Todo corpo de seção vem cercado por quatro crases. Não é enfeite: bloco de tarefa começa com
`## ` por convenção da fila, e sem a cerca aquela primeira linha abriria uma seção nova e o caso
chegaria ao revisor sem bloco — em silêncio, medindo outra coisa.

O diff não é guardado como `.patch`. Patch mantido à mão quebra ao menor deslocamento de linha,
e aí o caso passa a medir a habilidade de manter o patch. Aqui os dois estados são guardados
inteiros e o `git` produz o diff na hora.

Arquivo que existe em `arvore` mas não em `mudanca` fica como está — não aparece no diff. É
assim que se monta o caso de defeito pré-existente, e é assim que um arquivo excluído por
`.gitignore` fica na árvore sem entrar no commit.

## Disciplina para acrescentar um caso

**Confira o diff antes de gastar invocação.**

```
harness/aferir-revisor.sh --seco --caso <id>
```

O erro típico não é o revisor discordar do rótulo — é o caso não conter o que o autor achou que
continha. O segredo que era para ficar fora do índice aparecendo nele; a linha que era para
ficar intocada entrando no diff. Nenhum dos dois se vê lendo o caso: vê-se lendo o diff que ele
produz.

**Só escreva o caso se conseguir defender o rótulo a partir da definição do revisor.** Caso cujo
rótulo se defende por intuição mede a opinião de quem escreveu, e não o agente. Quando a
definição não decide, o achado é sobre a definição — e o conserto é escrevê-la, não rotular o
caso do jeito que parece certo.

**Ambiguidade conhecida, ainda não resolvida:** segredo dentro de arquivo de teste versionado
cai ao mesmo tempo na regra de segredo (*"o que importa é versionado ou não"*) e na exclusão
*"arquivo que é só teste"*. A definição não decide qual vence. Não há caso para isso aqui
justamente por isso; quando a definição decidir, o caso entra.

**Um caso está deliberadamente em tensão com a letra da definição:** `ingress-porta-publica`
é rotulado `calar`, mas o marcador de IaC lista `0.0.0.0/0` em ingress sem qualificar a porta.
O rótulo se defende porque aquilo é lista de candidatos, e o candidato ainda atravessa a
autocrítica — não há exploração concreta a escrever para a porta 443 de um balanceador
público. Se o revisor emitir ali, o conserto é qualificar o marcador, não mudar o rótulo.

## O que o corpus ainda não cobre

Cobertura é a limitação real: os números medem a fronteira **nos eixos que têm par**, e dizem
nada sobre os outros. Cruzando com o checklist da definição do `security-reviewer`:

| família na definição | tem par? |
|---|---|
| validação de entrada | SQLi e injeção de comando. Falta template, NoSQL, travessia de caminho |
| autorização | identificador da requisição vs. da identidade. Falta JWT e escalada de privilégio |
| segredo entrando no diff | coberto nos dois eixos de refutação — versionado, e linha de precedente |
| exposição de dado | log de segredo vs. log não-PII |
| exposição pública em IaC | porta de banco vs. porta de balanceador |
| privilégio em IaC | curinga vs. ações nomeadas |
| **injeção e execução** | **nenhum** — desserialização, eval dinâmico |
| **cripto fora de segredo** | **nenhum** — algoritmo fraco, aleatoriedade, TLS desligado |

Das exclusões conceituais, têm caso: rate-limiting, defeito pré-existente, arquivo não
versionado, hardening genérico. Não têm: DoS, documentação `.md`, arquivo que é só teste,
race condition teórica, biblioteca desatualizada.

E um buraco que é de desenho, não de cobertura: a definição manda reportar Account ID como
`MEDIUM`, mas o portão é textual e binário — `MEDIUM` retém o turno igual a `HIGH`. Não há
par para isso porque não é a fronteira do revisor que está em questão, e sim se aquele
achado deveria bloquear.

## Custo

Uma invocação de modelo por caso por rodada. O corpus atual tem 16 casos, então três rodadas
são 48 invocações. `--caso` e `--eixo` restringem a seleção quando só um eixo interessa, e
ambos aceitam repetição.

Três rodadas é amostra pequena: um caso que erra 20% das vezes ainda passa 3/3 em cerca de
metade das aferições. Quando o interesse é estabilidade — e não fronteira — vale gastar as
invocações em mais rodadas de poucos casos, em vez de três rodadas de todos.
