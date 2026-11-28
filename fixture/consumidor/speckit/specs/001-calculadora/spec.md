# Feature Specification: Calculadora ampliada

**Feature Branch**: `001-calculadora`
**Created**: 2026-11-28
**Status**: Draft

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Triplicar pelo fator certo (Priority: P1)

Quem chama `Calculadora.Triplicar` recebe o valor multiplicado por três.

**Independent Test**: `Triplicar(3)` devolve 9.

### User Story 2 - Quadruplicar (Priority: P2)

Quem precisa do quádruplo de um valor tem um método próprio para isso.

**Independent Test**: `Quadruplicar(3)` devolve 12.

### User Story 3 a 7 - Utilitários do núcleo (Priority: P3–P7)

Conversor para texto, soma com fator de escala, publicador de mensagens, normalizador de
texto e soma que arredonda parcela ímpar. Cada um é independente dos outros.

### Edge Cases

- `Metade` de um ímpar arredonda em direção a zero, como a divisão inteira.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `Calculadora.Triplicar` MUST devolver o valor multiplicado por três.
- **FR-002**: `Calculadora.Quadruplicar` MUST devolver o valor multiplicado por quatro.
- **FR-003**: `Calculadora.Metade` MUST devolver a divisão inteira por dois.
- **FR-004**: Nenhuma mudança MAY alterar o comportamento de `Prova.Api` sem que a história o peça.
- **FR-005**: Cada história MUST vir com testes, escritos antes da implementação.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: As suítes declaradas passam depois de cada história.
- **SC-002**: Nenhum teste existente é afrouxado para uma história fechar.

## Assumptions

- O repositório é .NET, com uma solução na raiz.
