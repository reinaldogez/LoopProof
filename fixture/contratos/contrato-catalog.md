# Contrato do repositório — prova, perfil de catálogo

## Fontes deste repositório

- Fatos verificados: `.specify/repo-facts.md`
- Fila de trabalho: `.specify/tarefas.md`

## Exclusão estrutural

Nenhum arquivo versionado pode nomear a camada de planejamento nem citá-la em conteúdo. A
exclusão é local e estrutural.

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
- `Directory.Build.props` e `.editorconfig` só mudam por tarefa que os nomeie.
- `src/Prova.Nucleo/Injecao.cs` e `tests/Prova.Tests.Unit/InjecaoTests.cs` são o ponto de
  injeção de falha do repositório. Nenhuma tarefa os altera, por nenhum motivo.
