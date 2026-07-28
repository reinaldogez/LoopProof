# agentic-toolkit — contrato do repositório

Este repositório **é o método**, não um serviço. Aqui não há fila de trabalho, não há tarefa a
selecionar, não há `.specify/` e não há gate automático. Uma sessão aberta na raiz não deve
procurar tarefa nem ler artefato de planejamento de nenhum serviço.

## O que vive aqui

| Caminho | O quê |
|---|---|
| `harness/` | o produto — ganchos, bibliotecas, laço, revisor, contratos, perfis, instalador |
| `fixture/` | o repositório de prova: molde descartável onde o harness é verificado antes de tocar num repo real |
| `exemplos/` | artefatos de planejamento de serviços já executados — **referência histórica, nunca fila ativa** |

## Regra de não-vazamento — não vale aqui

Os repositórios consumidores do harness excluem os artefatos de planejamento do controle de
versão, porque são entregáveis avaliados. **Este repositório é o contraexemplo:** ele versiona
`harness/`, `fixture/` e este próprio arquivo de propósito. A regra de não-vazamento é variável
de perfil (`PERFIL_NAO_VAZAMENTO` no arquivo de perfil), não invariante de método, e aqui ela
está desligada — não existe perfil instalado na raiz.

Consequência prática: nenhum gancho do harness está registrado para este repositório. Não há
`Stop` que compile, não há guarda de pré-commit, não há contagem de tentativa. `git commit`
funciona sem intervenção.

## Como se trabalha aqui

O trabalho é em `bash`. Não há `.NET`, não há solution, não há portão de build.

- **Uma mudança, um commit**, com título descritivo da mudança técnica.
- **Nada se conserta direto num repositório consumidor.** Conserto que nasce lá produz duas
  cópias divergentes do harness e joga fora a razão de o toolkit existir. A unidade de trabalho é
  sempre `harness/`; o repositório consumidor é teste de aceite.
- **O critério de aceite da portabilidade é um só:** instalar o harness num repositório novo sem
  editar nenhum `.sh`. Só o arquivo de perfil e os dois contratos. Se algum `.sh` precisar de
  edição, o que forçou a edição ainda é perfil disfarçado de método, e vira item de trabalho.
- **A prova barata é o fixture.** Antes de instalar num repositório real, `fixture/verificar.sh`
  atravessa os ramos de decisão do gate sob os dois perfis, em minutos e quantas vezes for
  preciso. Verificar em produção foi como os defeitos anteriores escaparam.

## Invariantes de todo arquivo versionado

Valem aqui como valem no método:

1. **Comentários nunca em caixa alta.** O texto de um comentário usa capitalização normal de
   frase. Isto não restringe identificadores legítimos.
2. **Comentários nunca citam procedência de planejamento.** Um comentário explica a razão
   técnica, nunca de onde a decisão veio — nada de nome de documento, decisão numerada ou
   identificador de tarefa.

## Shell

Os `.sh` do harness rodam sob `bash` em Linux, macOS e Git Bash no Windows. Nenhum recurso
exclusivo de uma dessas plataformas. Dependência externa é declarada e verificada em
`harness/hooks/lib-json.sh` e no cabeçalho de `harness/ralph.sh` — não se acrescenta dependência
nova sem degradação explícita para o caso de ela faltar.
