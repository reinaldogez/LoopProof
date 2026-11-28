---

description: "Task list template for feature implementation"
---

# Tasks: Relatório de operações

**Input**: Design documents from `/specs/002-relatorio/`

**Prerequisites**: plan.md (required), spec.md (required for user stories)

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)

## Phase 1: User Story 1 - Contar operações (Priority: P1) 🎯 MVP

**Goal**: `Relatorio.Operacoes` devolve quantos métodos públicos `Calculadora` tem.

### Implementation for User Story 1

- [ ] T001 [US1] Criar `Relatorio.Operacoes` em src/Prova.Nucleo/Relatorio.cs, com um caso em tests/Prova.Tests.Unit/RelatorioTests.cs

**Checkpoint**: User Story 1 should be fully functional and testable independently
