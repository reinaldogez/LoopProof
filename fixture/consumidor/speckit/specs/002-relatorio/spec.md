# Feature Specification: Relatório de operações

**Feature Branch**: `002-relatorio`
**Created**: 2026-11-28
**Status**: Draft

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Contar operações (Priority: P1)

Quem usa a calculadora sabe quantas operações ela expõe.

**Independent Test**: `Relatorio.Operacoes()` devolve a contagem de métodos públicos de `Calculadora`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `Relatorio.Operacoes` MUST devolver quantos métodos públicos `Calculadora` tem.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A contagem muda quando um método público é acrescentado.
