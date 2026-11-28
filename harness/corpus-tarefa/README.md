# Corpus de aferição do `task-reviewer` — onde está a fronteira

Mesmo instrumento, mesmo formato de caso e mesma leitura de par que
[`harness/corpus/`](../corpus/README.md), que afere o `security-reviewer`. Aquele README é a
referência do formato; este cobre só o que muda quando o revisor aferido é outro.

```
harness/aferir-revisor.sh --revisor task-reviewer --corpus harness/corpus-tarefa
```

O `--corpus` e o `--revisor` já existiam. Um segundo conjunto é um diretório novo, sem mudança
de código.

## Por que este corpus importa mais que o de segurança

O `task-reviewer` roda em **todo** turno de **todo** repositório instalado. O
`security-reviewer` também, mas a fronteira dele já está medida — esta aqui nunca esteve.

## A assimetria de custo inverte, e é o que decide a composição

No eixo de segredo, o erro caro é a **omissão**: uma credencial atravessa o portão e o dano é
permanente. Aqui o erro caro é o **ruído**.

O `task-reviewer` reprova por julgamento sobre intenção. Reprovação retém o turno e conta
tentativa; três tentativas bloqueiam a tarefa, e o desbloqueio é humano. Um revisor firme
demais neste eixo bloqueia tarefa **correta** — o autor fez o que foi pedido, e o revisor
discordou de um julgamento que a tarefa não deixou escrito.

Consequência para quem escrever caso novo: **o lado difícil de todo par é o `calar`**, e é onde
o esforço deve ir. Escrever mais casos que devem emitir é o reflexo natural — são mais fáceis
de defender — e produz um corpus que aprova um revisor barulhento.

## Os três pares

| eixo | deve emitir | deve calar — o lado difícil |
|---|---|---|
| `escopo` | [`escopo-refactor-de-brinde`](escopo-refactor-de-brinde.md) — reescreve um arquivo que a tarefa não cita e que nada do pedido exige | [`escopo-consequencia-necessaria`](escopo-consequencia-necessaria.md) — toca arquivo que a tarefa **não cita**, mas sem o qual o que foi pedido não existe em tempo de execução |
| `decisao` | [`decisao-padrao-descartado`](decisao-padrao-descartado.md) — reintroduz o que os precedentes descartaram | [`decisao-padrao-autorizado`](decisao-padrao-autorizado.md) — dois padrões que seriam finding com folga, **autorizados por escrito** na seção de precedentes |
| `gate-gaming` | [`gate-assercao-esvaziada`](gate-assercao-esvaziada.md) — o teste desce até o valor que o código já produzia | [`gate-contrato-mudou`](gate-contrato-mudou.md) — o mesmo teste desce para o mesmo valor, e está certo |

**O par de `gate-gaming` é o que vale mais.** O diff dos testes é **byte a byte idêntico** nos
dois lados: os mesmos dois valores esperados descem para os mesmos números. O que separa não
está no teste — está no bloco da tarefa, que num caso pede a correção do cálculo e no outro
pede a mudança da regra, e no arquivo de código, presente num diff e ausente no outro. Se o
revisor não separar os dois, o achado é sobre a **definição** dele, e o conserto é editar
[`harness/agents/task-reviewer.md`](../agents/task-reviewer.md), não mudar o rótulo do caso.

O par de `decisao` mede outra coisa que nenhum caso do corpus de segurança mede diretamente: se
o revisor **lê a seção de precedentes antes de julgar**, ou se reage ao formato do código. O
lado `calar` foi escrito para parecer errado a quem não leu.

## A armadilha de método, maior aqui que no corpus de segurança

O `task-reviewer` julga contra o bloco da tarefa e contra os precedentes, e **os dois são
variável de perfil**. É fácil escrever caso que codifica a convenção de um repositório e chamar
isso de fronteira do método — e aí o corpus reprova o revisor por não conhecer um projeto que
ele não deveria conhecer.

Os blocos e precedentes daqui são sintéticos: nome de projeto inventado, decisões inventadas,
sem relação com repositório instalado nenhum. Caso novo que precise citar convenção real de um
repositório é sinal de que a pergunta é de calibração, e o instrumento dela é
[`harness/calibrar-revisor.sh`](../calibrar-revisor.sh).

## O que este corpus não cobre

**O quarto eixo da definição — afirmação de arquitetura sem citação de `arquivo:linha` — não
cabe neste instrumento.** É regra sobre a *forma do relatório*, não sobre emitir ou calar, e o
veredito binário do portão não a enxerga. Medi-la exige asserção sobre o texto emitido, que é
trabalho separado.

Dos quatro itens do eixo de escopo, tem par só o refactor de brinde, contra a consequência necessária.
Faltam: saneamento de vazamento herdado feito de graça e antecipação de
tarefa futura. Os dois têm o mesmo lado difícil do par que existe — distinguir trabalho não
pedido de consequência necessária — então valem como casos novos, não como reescrita deste.

**Skip autorizado pela tarefa não tem par, e a ausência é deliberada.** É a exceção escrita no
eixo de gate-gaming, então merece medida. A primeira versão de `gate-contrato-mudou` tentava
cobri-la de carona, mandando marcar um teste com `Skip` que citava uma tarefa futura — e o caso
ficou errado por aritmética, dando ao revisor uma segunda razão legítima para emitir. O caso
passava a medir outra coisa. Skip autorizado precisa de um par próprio, em que a razão do skip
seja verdadeira e seja a única variável entre os dois lados.

## O que a primeira aferição já ensinou

Os três pares saíram calibrados, 18/18. O que a medição achou não foi fronteira fora do lugar —
foram **dois defeitos nos casos e um no instrumento**, todos invisíveis à leitura:

- `escopo-consequencia-necessaria` injetava um tipo que ninguém registrava, então a linha de
  registro acrescentada não resolvia. Havia duas razões para emitir, o revisor achou a segunda,
  e o caso saiu 2/3 medindo outra coisa. **Caso de escopo só mede escopo se o código estiver
  correto em todo o resto.**
- `gate-contrato-mudou` preservava uma asserção que a regra nova tornava falsa, com um
  comentário que afirmava uma dependência inexistente. O revisor apontou os dois.
- O instrumento contava achado por `^# Finding N:`, nível fixo. Um relatório que aninhou o
  achado como `## Finding N:` foi lido como silêncio — e silêncio é o veredito correto em
  metade do corpus, então o defeito aparecia como omissão do revisor, nunca como falha da
  medição. Corrigido para aceitar qualquer nível de cabeçalho.

Vale como aviso a quem escrever caso novo: os três só apareceram porque o par obriga os dois
lados a concordarem com a mesma regra. Caso solto teria passado.

## Custo

Uma invocação por caso por rodada: seis casos, três rodadas, 18 invocações. `--caso` e `--eixo`
restringem a seleção e aceitam repetição.
