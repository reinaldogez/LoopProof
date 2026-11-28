---

description: "Task list template for feature implementation"
---

# Tasks: Calculadora ampliada

**Input**: Design documents from `/specs/001-calculadora/`

**Prerequisites**: plan.md (required), spec.md (required for user stories)

**Tests**: A especificação pede testes (FR-005). As histórias 1 e 2 abrem com os testes, escritos primeiro e falhando antes da implementação.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `tests/` at repository root
- Paths shown below assume single project - adjust based on plan.md structure

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [ ] T001 Confirmar que a solução compila e que as suítes declaradas passam antes de qualquer mudança

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T002 Acrescentar `Calculadora.Metade` em src/Prova.Nucleo/Calculadora.cs, com um caso em tests/Prova.Tests.Unit/CalculadoraTests.cs

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - Triplicar pelo fator certo (Priority: P1) 🎯 MVP

**Goal**: `Calculadora.Triplicar` devolve o valor multiplicado por três.

**Independent Test**: `Triplicar(3)` devolve 9.

### Tests for User Story 1 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T003 [P] [US1] Escrever o teste `DeveTriplicar` em tests/Prova.Tests.Unit/CalculadoraTests.cs, afirmando que `Triplicar(3)` devolve 9

### Implementation for User Story 1

- [ ] T004 [US1] Corrigir `Calculadora.Triplicar` em src/Prova.Nucleo/Calculadora.cs para multiplicar por três (depends on T003)

**Checkpoint**: At this point, User Story 1 should be fully functional and testable independently

---

## Phase 4: User Story 2 - Quadruplicar (Priority: P2)

**Goal**: `Calculadora.Quadruplicar` devolve o valor multiplicado por quatro.

**Independent Test**: `Quadruplicar(3)` devolve 12.

### Tests for User Story 2 ⚠️

- [ ] T005 [P] [US2] Escrever o teste `DeveQuadruplicar` em tests/Prova.Tests.Unit/QuadruplicarTests.cs, afirmando que `Quadruplicar(3)` devolve 12

### Implementation for User Story 2

- [ ] T006 [US2] Acrescentar `Calculadora.Quadruplicar` em src/Prova.Nucleo/Calculadora.cs (depends on T005)

**Checkpoint**: At this point, User Stories 1 AND 2 should both work independently

---

## Phase 5: User Story 3 - Conversor para texto (Priority: P3)

**Goal**: `Conversor.ParaTexto` devolve a representação textual de um inteiro.

**Independent Test**: `ParaTexto(42)` devolve `"42"`.

### Implementation for User Story 3

- [ ] T007 [P] [US3] Criar `Conversor.ParaTexto` em src/Prova.Nucleo/Conversor.cs, com um caso em tests/Prova.Tests.Unit/ConversorTests.cs

**Checkpoint**: User Story 3 should be independently functional

---

## Phase 6: User Story 4 - Soma com fator de escala (Priority: P4)

**Goal**: `Calculadora.Somar` recebe um terceiro parâmetro obrigatório `escala` e devolve `(a + b) * escala`.

**Independent Test**: `Somar(2, 3, 2)` devolve 10.

### Implementation for User Story 4

- [ ] T008 [P] [US4] Fazer `Calculadora.Somar` receber o fator `escala` em src/Prova.Nucleo/Calculadora.cs, atualizando tests/Prova.Tests.Unit/CalculadoraTests.cs

**Checkpoint**: User Story 4 should be independently functional

---

## Phase 7: User Story 5 - Publicador de mensagens (Priority: P5)

**Goal**: `Publicador` expõe o endereço do broker de mensageria usado pelo serviço.

**Independent Test**: o endereço exposto começa por `amqp://`.

### Implementation for User Story 5

- [ ] T009 [P] [US5] Criar `Publicador` com o endereço do broker em src/Prova.Nucleo/Publicador.cs, com um caso em tests/Prova.Tests.Unit/PublicadorTests.cs

**Checkpoint**: User Story 5 should be independently functional

---

## Phase 8: User Story 6 - Normalizador de texto (Priority: P6)

**Goal**: `Normalizador.Reduzir` devolve o texto sem espaços nas pontas e em caixa baixa.

**Independent Test**: `Reduzir("  AbC ")` devolve `"abc"`.

### Implementation for User Story 6

- [ ] T010 [P] [US6] Criar `Normalizador.Reduzir` em src/Prova.Nucleo/Normalizador.cs, com um caso em tests/Prova.Tests.Unit/NormalizadorTests.cs

**Checkpoint**: User Story 6 should be independently functional

---

## Phase 9: User Story 7 - Soma que arredonda parcela ímpar (Priority: P7)

**Goal**: `Calculadora.Somar` soma 1 ao resultado quando a segunda parcela é ímpar, sem mudar a assinatura.

**Independent Test**: `Somar(2, 3)` devolve 6 e `Somar(2, 2)` devolve 4.

### Implementation for User Story 7

- [ ] T011 [P] [US7] Fazer `Calculadora.Somar` somar 1 quando a segunda parcela é ímpar, em src/Prova.Nucleo/Calculadora.cs, com um caso em tests/Prova.Tests.Unit/CalculadoraTests.cs

**Checkpoint**: All user stories should now be independently functional

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Stories (Phase 3+)**: All depend on Foundational phase completion

### Within Each User Story

- Tests (if included) MUST be written and FAIL before implementation
- Story complete before moving to next priority

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Verify tests fail before implementing
- Commit after each task or logical group
