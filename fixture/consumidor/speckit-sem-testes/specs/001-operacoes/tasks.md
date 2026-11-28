---

description: "Task list template for feature implementation"
---

# Tasks: Operações do núcleo

**Input**: Design documents from `/specs/001-operacoes/`

**Prerequisites**: plan.md (required), spec.md (required for user stories)

**Tests**: A especificação não pede testes; nenhuma tarefa de teste foi gerada.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [X] T001 Confirmar que a solução compila antes de qualquer mudança
  - `dotnet build Prova.slnx` verde no primeiro checkout; nenhum ajuste foi preciso.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

- [X] T002 Registrar em .specify/memory/architecture.md que `Calculadora` é estática e não guarda estado

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - Quadruplicar (Priority: P1) 🎯 MVP

**Goal**: `Calculadora.Quadruplicar` devolve o valor multiplicado por quatro, e a API o expõe.

**Independent Test**: `Quadruplicar(3)` devolve 12.

### Implementation for User Story 1

- [ ] T003 [US1] Acrescentar `Calculadora.Quadruplicar` em src/Prova.Nucleo/Calculadora.cs
- [ ] T004 [US1] Expor a operação de quadruplicar na API, com validação de entrada (depends on T003)

**Checkpoint**: At this point, User Story 1 should be fully functional and testable independently

---

## Phase 4: User Story 2 - Metade (Priority: P2)

**Goal**: `Divisao.Metade` devolve a divisão inteira por dois.

**Independent Test**: `Metade(7)` devolve 3.

### Implementation for User Story 2

- [ ] T005 [P] [US2] Criar `Divisao.Metade` em src/Prova.Nucleo/Divisao.cs
- [ ] T006 [US2] Revisar com o time a regra de arredondamento de `Metade` e registrá-la em .specify/memory/architecture.md

**Checkpoint**: At this point, User Stories 1 AND 2 should both work independently

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Improvements that affect multiple user stories

- [ ] TXXX [P] Documentation updates in docs/

---

## Dependencies & Execution Order

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Stories (Phase 3+)**: All depend on Foundational phase completion

---

## Notes

- [P] tasks = different files, no dependencies
- Commit after each task or logical group

---

## Phase 6: Convergence

**Purpose**: Gaps found by `/speckit-converge` after the tasks above were generated

- [ ] T007 Cobrir `Divisao.Metade` com valor negativo em tests/Prova.Nucleo.Tests/FumacaTests.cs per spec.md FR-003 (gap)
