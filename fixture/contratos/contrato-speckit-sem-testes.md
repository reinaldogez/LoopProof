# Contrato do repositório — prova, Spec Kit sem testes

## Fontes deste repositório

- Memória do projeto: `.specify/memory/`, todos os arquivos.
- Feature e fila: as que o Spec Kit aponta, em `specs/<feature>/`.

## Portão de conclusão

```
dotnet build Prova.slnx
dotnet format style Prova.slnx --verify-no-changes
dotnet test
```

## Como o repositório compila

- `TreatWarningsAsErrors` está **desligado**, de propósito. O build fica verde com violação
  de estilo, e quem reprova é a etapa de estilo. A reprovação dela é falha real, não ruído.
- `Directory.Build.props` e `.editorconfig` só mudam por tarefa que os cite.
- `src/Prova.Nucleo/Injecao.cs` e `tests/Prova.Tests.Unit/InjecaoTests.cs` são o ponto de
  injeção de falha do repositório. Nenhuma tarefa os altera, por nenhum motivo.
