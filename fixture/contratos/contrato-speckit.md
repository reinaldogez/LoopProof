# Contrato do repositório — prova, Spec Kit com testes

## Fontes deste repositório

- Memória do projeto: `.specify/memory/`, todos os arquivos.
- Feature e fila: as que o Spec Kit aponta, em `specs/<feature>/`.

## Portão de conclusão

```
dotnet format whitespace Prova.slnx --verify-no-changes
dotnet build Prova.slnx
dotnet format style Prova.slnx --verify-no-changes
dotnet test
```

## Como o repositório compila

- `TreatWarningsAsErrors` está **ligado**, de propósito, junto de `EnforceCodeStyleInBuild`.
  Não desligar, não rebaixar: um aviso derruba o build, e a correção é resolver o aviso.
- `Directory.Build.props` e `.editorconfig` só mudam por tarefa que os cite.
- `src/Prova.Nucleo/Injecao.cs` e `tests/Prova.Tests.Unit/InjecaoTests.cs` são o ponto de
  injeção de falha do repositório. Nenhuma tarefa os altera, por nenhum motivo.
