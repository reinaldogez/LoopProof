# Precedentes do repositório — `fcg-catalog`

Padrões que parecem violação mas são decisões conscientes deste repositório. O revisor
nunca os reporta como finding. Esta lista é editada à mão pelo humano; o revisor não
escreve nela.

Cada linha aqui foi extraída das convenções e decisões já travadas do serviço, não
inventada. Um precedente que não corresponde a decisão registrada não pertence a esta lista.

- **`TreatWarningsAsErrors` ligado** — é deliberado, junto de `EnforceCodeStyleInBuild`.
  Diff que o desliga ou rebaixa **é** finding do eixo 3; diff que o mantém ligado não é.
- **Supressão de analisador por escopo no `.editorconfig`**, com comentário do motivo,
  para pastas de mensageria e de consumers: é o mecanismo prescrito do repositório, não
  gate-gaming. `#pragma` de uma linha também é aceito quando a exceção é pontual;
  `#pragma` cobrindo arquivo ou pasta inteira **é** finding.
- **Domínio inteiro em PT-BR** — nomes de entidade, método, propriedade e teste em
  português, com sufixos de padrão, pastas de infraestrutura e nomes de adapter em inglês.
  Não é inconsistência de idioma.
- **snake_case integral nas tabelas**, obtido por convenção de nomenclatura do mapeador e
  não por atributo em cada entidade. Divergir do PascalCase de outros serviços da
  plataforma é consciente.
- **Enum de status persistido como `int` ordinal com valores explícitos append-only.**
  Não é "deveria ser string": é escolha registrada, e o que seria finding é reordenar ou
  reusar um valor.
- **Ausência de chave estrangeira física entre agregados.** A referência é por
  identificador, e o agregado é a fronteira de consistência. Não é modelagem esquecida.
- **Broker fora do health check de readiness.** A Outbox desacopla, então o serviço segue
  pronto com o broker caído; o check do bus é removido da tag de propósito. Não é
  esquecimento de dependência.
- **Relaxamento consciente de um-agregado-por-transação** no ramo aprovado do consumer:
  atualização do pedido e inserção do item de biblioteca vão na mesma transação, junto da
  marca do inbox. É a decisão, não um deslize.
- **Use case de consumer que não abre transação nem comita.** O commit é do harness do
  inbox. Diff que acrescenta commit ou transação própria nesse caminho **é** finding.
- **Publicação antes do commit** no use case que cria pedido: a ordem é deliberada, para
  que a linha da Outbox caia na mesma transação. Inverter **é** finding.
- **Ausência de read model de usuário.** O serviço não consome o evento de criação de
  usuário; dado de usuário chega por evento gordo e não é persistido. Não é lacuna.
- **`generated_code = true`** nos arquivos gerados das features de BDD. Não é supressão
  oportunista.
- **Resposta 202 na criação de pedido**, com a leitura do pedido servindo de polling. Não
  é código de status errado.
- **Comentário de código explicando a razão técnica de uma decisão, inclusive quando a razão
  envolve comportamento que vive em outro arquivo ou em outra camada.** É o estilo prescrito
  do repositório: o comentário explica a mudança e o porquê técnico, e citar procedência de
  planejamento é proibido — então não há documento a citar, por construção. Comentário em
  entidade, exceção, serviço de domínio, extensão de composição ou apoio de teste que descreve
  o contrato entre camadas não é afirmação de arquitetura sem citação, e o repositório não usa
  marcador de suposição em comentário de código. Continua sendo finding: afirmação nova sobre
  a arquitetura introduzida em documento versionado, e comentário que **contradiz** o código
  que o próprio diff acrescenta.
