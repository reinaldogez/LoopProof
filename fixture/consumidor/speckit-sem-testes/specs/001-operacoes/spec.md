# Feature Specification: Operações do núcleo

**Feature Branch**: `001-operacoes`
**Created**: 2026-11-20
**Status**: Draft

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Quadruplicar (Priority: P1)

Quem precisa do quádruplo de um valor tem um método próprio, também exposto pela API.

### User Story 2 - Metade (Priority: P2)

Quem precisa da metade de um valor recebe a divisão inteira por dois.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `Calculadora.Quadruplicar` MUST devolver o valor multiplicado por quatro.
- **FR-002**: A API MUST expor a operação de quadruplicar e recusar entrada negativa.
- **FR-003**: `Divisao.Metade` MUST devolver a divisão inteira por dois, também para negativos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: O build da solução continua verde depois de cada história.
