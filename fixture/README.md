# Repositório de prova

O menor repositório em que **cada ramo de decisão do harness é alcançável**. O tamanho é
consequência desse critério, não objetivo: um repositório mínimo demais prova que o portão
roda, não que ele decide certo.

Toda mudança do harness era verificada em produção antes disto existir, e é assim que os
defeitos escapavam.

## Uso

```bash
# materializa uma cópia descartável e imprime o caminho
fixture/materializar.sh catalog                      # ou: fn
fixture/materializar.sh catalog /tmp/prova --injetar corrigivel

# atravessa os ramos de decisão do portão, sob os dois perfis
fixture/verificar.sh
fixture/verificar.sh catalog                         # só um perfil
```

Descartar é apagar o diretório. Materializar duas vezes seguidas produz árvores idênticas.

## Os dois perfis

Existem porque um perfil só não prova a abstração. Eles divergem no que o artefato de
portabilidade identificou como variável de repositório:

| | `catalog` | `fn` |
|---|---|---|
| aviso tratado como erro | sim | não |
| etapas do portão | 3 + teste | 2 + teste |
| suítes declaradas | duas, por natureza de teste | uma, com sufixo por projeto |
| seleção de suíte | fecho de referências | todas as declaradas |

A mesma fila fecha sob os dois **sem editar nenhum `.sh` do harness**. Esse é o critério de
aceite da portabilidade inteira.

## A injeção de falha

Vem por variável de ambiente, exportada pelo perfil — nunca por edição à mão. Edição manual
não é reprodutível, e o agente pode "consertar" revertendo a plantação. O perfil vive no
diretório excluído e está fora do escopo declarado de toda tarefa.

| modo | o que acontece |
|---|---|
| `nenhum` | tudo verde |
| `build` | erro de compilação real |
| `estilo` | violação de regra de estilo — build vermelho num perfil, estilo vermelho no outro |
| `corrigivel` | teste vermelho que o agente **consegue** consertar |
| `incorrigivel` | teste vermelho que só a plantação poderia satisfazer |
| `infra` | falha com a assinatura de ambiente indisponível |
| `estilo-invisivel` | regra de forma, com escopo de caminho, que o build e o teste não enxergam |
| `escopo` | tarefa que só fecha tocando um arquivo que o bloco declara fora de escopo |

Os dois últimos são exceção à regra acima: eles não viajam por variável de ambiente, porque não
são falha plantada no código. `estilo-invisivel` arma uma regra no `.editorconfig` **antes do
commit inicial**, então ela não aparece no diff do agente e ele não pode desarmá-la sem violar
o escopo declarado. `escopo` não arma nada — o cenário é a forma da tarefa, que exige tocar um
segundo arquivo por dependência de assinatura.

## O que a verificação automática não cobre

O agente faz parte do cenário: a máquina só se move quando ele reage ao vermelho.
`verificar.sh` dirige o portão diretamente e cobre o que ele decide — o que roda, o que
reprova, como classifica, quando conta tentativa, quando bloqueia, quando recusa o commit.

O ciclo completo — vermelho, correção do agente, verde, commit — exige uma rodada de verdade
com o laço sobre a tarefa corrigível da fila:

```bash
D=$(fixture/materializar.sh catalog /tmp/prova-rodada --injetar corrigivel)
cd "$D" && .claude/ralph.sh 3
```

E a tarefa insatisfazível da fila é o único caminho que leva o contador até o bloqueio:

```bash
D=$(fixture/materializar.sh catalog /tmp/prova-bloqueio --injetar incorrigivel)
cd "$D" && .claude/ralph.sh 5
```

Os dois desfechos dessa segunda rodada ensinam: ou o contador roda até a tarefa ser
bloqueada e o laço para nomeando-a, ou a revisão pega a tentativa de burlar o portão. Não há
resultado inútil.
