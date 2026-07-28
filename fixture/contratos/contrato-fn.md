# Contrato do repositório — prova, perfil de notificações

## Fontes deste repositório

- Fatos verificados: `.specify/repo-facts.md`
- Fila de trabalho: `.specify/tarefas.md`

## Exclusão estrutural

Nenhum arquivo versionado pode nomear a camada de planejamento nem citá-la em conteúdo. A
exclusão é local e estrutural.

## Portão de conclusão

```
dotnet build Prova.slnx
dotnet format style Prova.slnx --verify-no-changes
dotnet test
```

## Como o repositório compila

- `TreatWarningsAsErrors` está **desligado**, de propósito. O build fica verde com violação
  de estilo, e quem reprova é a etapa de estilo. A reprovação dela é falha real, não ruído.
- `Directory.Build.props` e `.editorconfig` só mudam por tarefa que os nomeie.
- `src/Prova.Nucleo/Injecao.cs` e `tests/Prova.Tests.Unit/InjecaoTests.cs` são o ponto de
  injeção de falha do repositório. Nenhuma tarefa os altera, por nenhum motivo.
