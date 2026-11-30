# LoopProof — contrato do repositório

Este repositório **é o método**, não um serviço. Aqui não há fila de trabalho, não há tarefa a
selecionar, não há `.specify/` e não há gate automático. Uma sessão aberta na raiz não deve
procurar tarefa nem ler artefato de planejamento de nenhum serviço.

## Para quem isto é escrito

**O harness serve muitos repositórios, ao longo do tempo.** Não é ferramenta de um serviço com
capacidade de rodar em outros; é o contrário — é método, e os repositórios que passam por ele
são consumidores intercambiáveis. Os dois primeiros ficaram com a v1, na tag `v1.0.0`; a v2
nasce para quem planeja com o GitHub Spec Kit, e o próximo consumidor é só o primeiro deles. O
segundo, o quinto e o décimo já são parte do problema, mesmo sem nome ainda — inclusive em
versões do Spec Kit, integrações de agente e convenções de time que nenhum dos dois perfis do
fixture tem.

Isso não é preferência de estilo; é o que decide questões concretas, todo dia:

- **Nenhuma decisão se justifica por "é assim que o repositório X faz".** A pergunta é sempre
  se a decisão vale para um repositório que ainda não existe. Quando não vale, ela não é
  método — é perfil, e desce para o arquivo de perfil.
- **Nome de repositório, caminho de fila, convenção de suíte e comando de portão vivem em
  exatamente três lugares:** o arquivo de perfil, o contrato daquele repositório e o arquivo de
  precedentes dele. Nunca num `.sh`, nunca no contrato de método, nunca num comentário.
- **Acomodar um repositório generalizando o harness em volta dele é o erro caro.** Variável de
  perfil acrescentada para contornar dependência evitável é maturidade falsa: às vezes a saída
  certa é apagar o que criou a colisão no repositório consumidor, não crescer o método.
- **O fixture tem dois perfis por isso.** Um perfil só não prova abstração nenhuma: ele prova
  que o harness roda naquele caso. Dois perfis divergentes provam que o que varia está
  declarado. Os dois são consumidores do Spec Kit e divergem também no que o repositório traz
  — testes pedidos ou não, implementação como skill ou como comando, fila nova ou em andamento,
  contrato do time na raiz ou não. Quando o próximo repositório entrar, a medida de maturidade
  é **quantas linhas do
  perfil dele foram descobertas em vez de declaradas** — perfil que precisa de campo novo é
  sinal de que algo ainda estava embutido no método.

Vale também para a leitura de uma sessão: pedido que começa com o nome de um repositório é
pedido sobre um consumidor. O trabalho continua sendo em `harness/`.

## O que vive aqui

| Caminho | O quê |
|---|---|
| `harness/` | o produto — ganchos, bibliotecas, laço, revisor, contratos, perfis, instalador |
| `pyproject.toml` | o `harness/` como o pacote `loopproof`, que o `uvx` roda sem clone |
| `fixture/` | o repositório de prova: molde descartável onde o harness é verificado antes de tocar num repo real |
| `exemplos/` | artefatos de planejamento de serviços já executados — **referência histórica, nunca fila ativa** |

## Duas regras que parecem uma

O harness separa duas regras que já viveram juntas:

- **Arquivo de planejamento no commit (não-vazamento).** Existe onde o planejamento é excluído
  do controle de versão, porque é entregável avaliado. É variável de perfil
  (`PERFIL_NAO_VAZAMENTO`, com os nomes em `PERFIL_NOMES_PLANEJAMENTO`) e mora no pre-commit.
  **Desligada em todo consumidor Spec Kit**, que versiona `specs/`, `.specify/` e o
  `CLAUDE.md` do time.
- **Comentário que cita procedência.** Invariante de método, ligada em todo consumidor: o
  portão recusa o commit cujo comentário acrescentado cite `T012`, `FR-003`, `SC-002`, `US1` ou
  um arquivo do planejamento. Mora no portão, e não no pre-commit, para não recusar o commit
  que uma pessoa do time faz à mão.

**Este repositório é o contraexemplo das duas como gancho:** ele versiona `harness/`,
`fixture/` e este próprio arquivo de propósito, e não tem perfil instalado na raiz. O
invariante de comentário continua valendo aqui (ver abaixo), como responsabilidade de quem
escreve.

Consequência prática: nenhum gancho do harness está registrado para este repositório. Não há
`Stop` que compile, não há guarda de pré-commit, não há contagem de tentativa. `git commit`
funciona sem intervenção.

## Como se trabalha aqui

O trabalho é em `bash` e Python. Não há `.NET`, não há solution, não há portão de build.

- **Uma mudança, um commit**, com título descritivo da mudança técnica.
- **Nada se conserta direto num repositório consumidor.** Conserto que nasce lá produz duas
  cópias divergentes do harness e joga fora a razão de o toolkit existir. A unidade de trabalho é
  sempre `harness/`; o repositório consumidor é teste de aceite.
- **O critério de aceite da portabilidade é um só:** instalar o harness num repositório novo sem
  editar nenhum `.sh`. Só o arquivo de perfil e os dois contratos. Se algum `.sh` precisar de
  edição, o que forçou a edição ainda é perfil disfarçado de método, e vira item de trabalho.
  **Hoje o portão só sabe compilar e testar .NET**, por escolha de ordem (firmar .NET antes de
  abrir outra stack): sem solution ele libera o turno sem verificar nada, o teste é
  `dotnet test` fixo, e a seleção e o vermelho esperado leem `.csproj` e `.cs`. A lista com o
  lugar de cada ponto está em `FATOS.md`, seção "O portão sabe compilar e testar só .NET".
  Consumidor de outra stack ainda não é suportado.
- **A prova barata é o fixture.** Antes de instalar num repositório real, `fixture/verificar.sh`
  atravessa os ramos de decisão do gate sob os dois perfis, em minutos e quantas vezes for
  preciso. Verificar em produção foi como os defeitos anteriores escaparam.
- **A prova vai em três níveis, pelo que a mudança toca.** Sempre `ruff` e o `pytest` do que foi
  tocado; quando o assunto tem cenário no fixture, só esses (`fixture/verificar.sh "" "" -k
  <assunto>`); a prova inteira (`fixture/provar.sh <pasta-nova>`, uns dez minutos) só para o
  que todo cenário usa — `casca.py`, `perfil.py`, `portao.py`, `lib-*.sh`, `ralph.sh`,
  `settings.json`, os dublês, a materialização — e ao fechar uma etapa, rodando em segundo
  plano, sem segurar commit nem push.
- **A janela se prova como o cliente a abre:** pelo `uvx` do repositório no GitHub e por um
  PowerShell, não só a partir do clone pelo Git Bash. Fora do Git Bash o caminho de busca, o
  `bash` achado e o cache do `uv` são outros, e foi lá que a janela quebrou quatro vezes.

## Invariantes de todo arquivo versionado

Valem aqui como valem no método:

1. **Comentários nunca em caixa alta.** O texto de um comentário usa capitalização normal de
   frase. Isto não restringe identificadores legítimos.
2. **Comentários nunca citam procedência de planejamento.** Um comentário explica a razão
   técnica, nunca de onde a decisão veio — nada de nome de documento, decisão numerada ou
   identificador de tarefa.

## Shell e Python

Os `.sh` do harness rodam sob `bash` em Linux, macOS e Git Bash no Windows. Nenhum recurso
exclusivo de uma dessas plataformas. Dependência externa é declarada e verificada em
`harness/hooks/build-gate.sh` (o `uv`), em `harness/hooks/segredo.py` (o `gitleaks`), em
`harness/hooks/revisao.py` (o binário do agente) e no cabeçalho de `harness/ralph.sh` — não se
acrescenta dependência nova sem degradação explícita para o caso de ela faltar.

**Python entra pelo que lida com dado estruturado** — leitura da fila, estado do laço, JSON —
e pelas ferramentas de quem opera o laço. O bash continua sendo a casca dos ganchos e do laço,
e o que já existe em bash só é portado com o fixture verde antes e depois da troca.

- **Python é chamado por `uv run`, nunca por `python`, `python3` ou `py` direto.** O nome do
  interpretador muda de plataforma para plataforma, e um deles, no Windows, é um atalho que
  responde à busca e falha ao ser executado. O `uv` resolve o interpretador, e não é
  dependência nova para o consumidor: o Spec Kit já o exige.
- **O que roda no portão e nos ganchos usa só a biblioteca padrão.** Nada ali pode depender de
  baixar pacote na hora do turno. Biblioteca de terceiros só em ferramenta de quem opera, e
  declarada no próprio script, para o `uv` resolver.
- **Todo código Python é legível e pythônico.** PEP 8, *type hints* em toda assinatura,
  `pathlib` para caminho, `dataclass` para dado com forma, função pequena com nome que diz o
  que faz, e a biblioteca padrão antes de qualquer pacote. Formatação e lint por `ruff`
  (`uvx ruff format` e `uvx ruff check`), sem exceção desligada sem a razão escrita ao lado.
- **Testes de Python são `pytest`, em `harness/tests/`.** Eles não substituem o fixture: o
  fixture continua sendo a prova de ponta a ponta. A travessia do fixture também é `pytest`,
  em `fixture/travessia/`, um teste por cenário, e dirige o portão e o laço por fora, pelos
  scripts instalados, como um consumidor os chamaria.
- **Faltar `uv` segue a mesma regra das outras dependências:** o portão retém, porque o laço
  commita sozinho; o instalador e as ferramentas de quem opera avisam.

**Dependência de ambiente não é artefato.** O instalador copia artefato; ele não instala binário
na máquina de ninguém. Binário externo é exigido, documentado com o comando de instalação por
sistema, e verificado em tempo de execução — nunca instalado por uma árvore de detecção de
gerenciador de pacote, que é justamente a espécie de galho que cresce a cada consumidor novo.
Duas exceções estreitas, e só pela janela de quem instala:

- **Binário estático pequeno pode ser baixado para dentro da instalação** (`.claude/harness/bin/`),
  numa versão fixa declarada no harness e com o resumo de cada arquivo da release escrito no
  código, conferido antes de gravar; resumo que não confere não grava nada. Não toca no sistema,
  não pede administrador, e todo consumidor roda a mesma versão. Hoje é só o `gitleaks`, e o
  portão procura ali antes do caminho de busca.
- **O comando de instalação do sistema só roda num terminal que a pessoa vê e confirma.** O
  harness nunca chama gerenciador de pacote por conta própria.

Faltar continua retendo no portão, baixado ou não.

A degradação escolhida é parte da declaração, e ela varia por **quem lê o aviso**, não por
gosto. Onde há humano na frente do resultado, faltar pode degradar para aviso visível. Onde o
que segue é um laço que commita sozinho, faltar retém: aviso que ninguém lê é o mesmo que não
verificar. As duas posturas convivem hoje — o instalador e as ferramentas de quem opera avisam;
o binário do agente na revisão, o `gitleaks` e o `uv` no portão retêm o commit — e cada uma está
escrita ao lado da razão.
