# Precedentes do repositório — `fcg-notifications-fn`

Padrões que parecem violação mas são decisões conscientes deste repositório. O revisor
nunca os reporta como finding. Esta lista é editada à mão pelo humano; o revisor não
escreve nela.

- **Log de e-mail e nome do usuário nos handlers**: deliberado — a demonstração mostra o
  e-mail no agregador de logs da nuvem. Não é vazamento de dado pessoal neste projeto.
- **Recurso e ação curinga no bloco de interface de rede da política de execução**: a
  política não admite recurso específico para essas ações. Aceito.
- **Broker acessível publicamente**: fallback provado e consciente, não má-configuração
  acidental.
- **Tabela de estado de inbox presente mas ociosa** num serviço que só publica:
  padronização consciente, não código morto.
- **`TreatWarningsAsErrors` desligado**: de propósito — os pacotes da nuvem emitem avisos
  originados dentro das próprias bibliotecas, sem correção possível deste lado. Não é o
  gate-gaming do eixo 3. Diff que o **liga** aqui é que merece atenção.
