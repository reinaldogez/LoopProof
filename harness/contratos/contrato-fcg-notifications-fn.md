# Contrato do repositório — `fcg-notifications-fn`

## Fontes deste repositório

- Fatos verificados: `.specify/repo-facts.md`
- Fila de trabalho: `.specify/tasks-fcg-notifications-fn.md`
- Sob demanda: `.specify/fcg-notifications-fn-plan.md`, `.specify/fcg-notifications-fn-spec.md`,
  `.specify/system-delta.md`, `.specify/research-fase3.md`

## Exclusão estrutural

Nenhum arquivo versionado pode ter nome que denuncie a existência da camada de planejamento, nem
citá-la em conteúdo. A exclusão é sempre estrutural, pela via de exclusão local do controle de
versão, nunca por um arquivo de ignore rastreado, e nunca por menção nominal em comentário. O
contrato e os artefatos de planejamento não são versionados.

## Portão de conclusão

```
dotnet build
dotnet format style --verify-no-changes
dotnet test
```

## Como o repositório compila

- Estilo é verificado, não sugerido. `EnforceCodeStyleInBuild` está ligado, mas as regras do
  `.editorconfig` têm severidade de aviso e `TreatWarningsAsErrors` está desligado: portanto
  `dotnet build` fica **verde** com violação de estilo, e quem reprova é
  `dotnet format style --verify-no-changes`. A reprovação dele é falha real, não ruído.
- `TreatWarningsAsErrors` está desligado **de propósito** e não se reintroduz. Os pacotes da
  nuvem emitem avisos originados dentro das próprias bibliotecas, sem correção possível deste
  lado; tratá-los como erro quebra o build sem saída.
- O formatador roda no build local e formata os arquivos. Não desligar, não trocar por
  verificação, não rodar com exclusão de caminho.
- `Directory.Build.props`, `.editorconfig` e `nuget.config` só são alterados por tarefa que os
  nomeie. Se o build exigir mudança em um deles fora dessas tarefas, pare e registre em vez
  de ajustar.
