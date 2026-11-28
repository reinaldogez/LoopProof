# Precedentes do repositório de prova — perfil Spec Kit com testes

- **`TreatWarningsAsErrors` ligado** — deliberado neste perfil. Diff que o desliga é finding.
- **`Injecao.cs` e `InjecaoTests.cs`** existem para plantar falha. Nenhuma tarefa os cita, então
  estão fora do escopo de toda tarefa. Não são código morto nem teste frágil.
- **Teste vermelho numa tarefa de teste** é o que o Spec Kit pede: os testes de uma história são
  escritos primeiro e falham até a implementação. Não é finding.
