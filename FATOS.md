# Fatos verificados — agentic-toolkit

O que a próxima sessão erraria sem saber. Fato técnico, custoso de redescobrir. Não é
changelog e não repete o que os arquivos já dizem.

## Plataforma

- **`jq` não está instalado** no Git Bash deste ambiente, e não vem por padrão em várias
  imagens mínimas de Linux. Os ganchos liam o JSON de entrada com `jq`; faltando o binário,
  a substituição de comando devolvia vazio e o gancho seguia como se o campo não existisse —
  marcador de código nunca gravado, escopo sempre desconhecido, guarda de reentrância nunca
  disparando. Nada disso falhava alto. Por isso `hooks/lib-json.sh` extrai os dois campos
  necessários sem `jq` quando ele falta. `ralph.sh` degrada de outro jeito: roda igual, mas
  sem a renderização legível do fluxo.
- **`claude` não está no `PATH`** deste ambiente (a extensão de IDE o executa por outro
  caminho). Consequência prática: `_review_invoke` devolve indisponibilidade de infra e o
  portão libera o turno sem veredito de revisão. Isso é o comportamento correto e projetado,
  mas significa que **a etapa de revisão não foi exercitada de verdade aqui** — só o ramo de
  degradação dela.
- **SDK .NET 10.0.203**, e `.slnx` compila normalmente. `dotnet restore` alcança a rede.
- **O repositório `fcg-catalog` não está nesta máquina.** Três verificações do artefato de
  portabilidade dependem dele e não puderam ser executadas — veja a seção final.

## Decisões tomadas neste trabalho

- **A regra de não-vazamento é variável de perfil, não invariante de método**
  (`PERFIL_NAO_VAZAMENTO`). O repositório do método versiona os próprios artefatos e é o
  contraexemplo vivo: era por isso que ele não conseguia usar o próprio método.
- **Camada única de não-vazamento: o gancho nativo de pré-commit**, não rastreado, instalado
  em `.git/hooks/pre-commit`. É a única que sobrevive sem o harness e a única que cobre
  commit feito à mão; ela dispara também para o commit do portão, e o caminho de commit
  recusado já devolve a tarefa para em-andamento contando tentativa. A guarda de ferramenta
  e a varredura embutida no portão foram removidas — eram a mesma regra em três
  implementações com três formatos de falha. A implementação dos padrões continua uma só,
  em `leak_scan_staged`.
- **A guarda de segunda parada do turno reverifica em vez de liberar.** O eixo da decisão
  era onde o agente vê o erro: mantendo o portão no encerramento do turno, ele corrige
  dentro do mesmo turno; tirando o portão de lá, a correção custaria uma iteração inteira.
  Escolhida a primeira, com teto próprio de reverificações como fundo, além do teto de
  tentativas que já bloqueia a tarefa. **A correção é correta sob as duas respostas
  possíveis do spike empírico** (veja pendências): se a segunda parada nunca chega marcada,
  nada muda; se chega, o portão reverifica.
- **Seleção de suíte por fecho de referências de projeto**, com as suítes declaradas no
  perfil. A busca antiga por sufixo de nome casava por coincidência de nomenclatura num
  repositório e em nenhum outro, e quando não casava o portão **seguia** em vez de falhar —
  verde com zero teste executado. Perfil sem suíte declarada agora falha; `nenhuma` é o
  opt-out explícito.
- **A pré-condição de árvore limpa usa o mesmo filtro que o portão usa para preparar o
  commit** (`caminho_ignoravel`). Sem isso, saída de compilação no diretório de trabalho
  impedia toda rodada de começar, sem poder sujar commit nenhum — foi encontrado rodando o
  fixture.

## Divergências do que o artefato de portabilidade previa

- O critério literal "`grep -rn 'notifications' harness/` retorna vazio" é incompatível com
  o desenho de perfil que o próprio artefato pede: perfis, contratos e precedentes são
  **nomeados por repositório** por construção. O critério foi aplicado à superfície de
  método — `harness/hooks`, `harness/agents`, `harness/ralph.sh`, `harness/settings.json`,
  `harness/instalar.sh` e o contrato de método — e ali retorna vazio de fato.
- O artefato descreve `TreatWarningsAsErrors` **ligado** no `fcg-catalog`. Isso **não foi
  verificado** contra o repositório, que não está nesta máquina; o contrato e os precedentes
  do catálogo foram escritos assumindo a descrição do artefato. Conferir antes da primeira
  rodada.

## Pendências que dependem do repositório alvo

Nenhuma delas é executável sem o `fcg-catalog` em disco. Os comandos estão prontos.

1. **Spike empírico da segunda parada do turno.** Rodar o laço sobre a tarefa corrigível do
   fixture, com o agente de verdade, e responder três coisas com o log da iteração na mão:
   se a segunda parada chega marcada como reentrada, se os marcadores são apagados nesse
   ponto, e a que valor o contador de tentativas chegou. O fixture já está pronto para isso;
   o que falta é o binário do agente no `PATH`.
2. **Tempo de parede do portão completo** — `harness/medir-portao.sh <repo>`. Se o total
   passar de 70% do teto do gancho, ele reprova e a decisão que se abre é qual suíte roda
   por turno e qual roda por fase.
3. **Varredura de não-vazamento contra o HEAD** — `harness/verificar-nao-vazamento.sh
   <repo>`. Se acusar, o saneamento é tarefa própria, anterior à fila.
4. **Calibração do revisor** — rodar o revisor em modo manual sobre os últimos commits do
   ramo principal do catálogo. Aquele código está entregue e aprovado, então qualquer
   finding ali é falso positivo por definição, e cada um vira uma linha nova em
   `harness/perfis/precedentes-fcg-catalog.md` antes da primeira rodada.
