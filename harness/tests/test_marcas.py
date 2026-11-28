"""O que o turno pode mudar no `tasks.md`: o `[X]` e as notas da propria tarefa, e nada mais."""

from __future__ import annotations

from tarefas import desmarca, le_fila, mudancas_fora_da_tarefa

FILA = """\
## Phase 2: Foundational

- [ ] T002 Implement Calculadora.Metade in src/Prova.Nucleo/Calculadora.cs

## Phase 3: User Story 1 - Triplicar (Priority: P1)

- [ ] T003 [P] [US1] Test Triplicar in tests/Prova.Tests.Unit/TriplicarTests.cs
- [ ] T004 [US1] Implement Triplicar in src/Prova.Nucleo/Calculadora.cs
"""


def mudancas(depois: str, tarefa: str = "T002") -> list[str]:
    return mudancas_fora_da_tarefa(le_fila(FILA), le_fila(depois), tarefa)


def test_o_x_da_propria_tarefa_e_permitido() -> None:
    assert mudancas(FILA.replace("- [ ] T002", "- [X] T002")) == []


def test_nota_recuada_sob_a_propria_tarefa_e_permitida() -> None:
    depois = FILA.replace(
        "Calculadora.cs\n\n## Phase 3",
        "Calculadora.cs\n  - nota: nenhum ajuste extra.\n\n## Phase 3",
        1,
    ).replace("- [ ] T002", "- [X] T002")

    assert mudancas(depois) == []


def test_x_em_outra_tarefa_e_nomeado() -> None:
    depois = FILA.replace("- [ ] T002", "- [X] T002").replace(
        "- [ ] T003", "- [X] T003"
    )

    assert mudancas(depois) == ["T003: checkbox marcado"]


def test_outra_tarefa_desmarcada_e_nomeada() -> None:
    antes = FILA.replace("- [ ] T004", "- [X] T004")
    depois = FILA

    achados = mudancas_fora_da_tarefa(le_fila(antes), le_fila(depois), "T002")

    assert achados == ["T004: checkbox desmarcado"]


def test_texto_da_propria_linha_e_do_time() -> None:
    depois = FILA.replace("Implement Calculadora.Metade", "Implement Calculadora.Dobro")

    assert mudancas(depois) == ["T002: o texto da linha mudou"]


def test_tarefa_acrescentada_e_nomeada() -> None:
    depois = FILA + "- [ ] T005 [US1] Mais uma coisa\n"

    assert mudancas(depois) == ["T005: tarefa acrescentada"]


def test_nota_sob_outra_tarefa_e_nomeada() -> None:
    depois = FILA.replace(
        "TriplicarTests.cs\n", "TriplicarTests.cs\n  - nota que nao e desta tarefa\n"
    )

    assert mudancas(depois) == ["T003: as notas sob a tarefa mudaram"]


def test_desmarca_so_a_linha_da_tarefa() -> None:
    marcada = FILA.replace("- [ ] T002", "- [X] T002").replace(
        "- [ ] T004", "- [x] T004"
    )

    texto = desmarca(marcada, "T002")

    assert texto == FILA.replace("- [ ] T004", "- [x] T004")


def test_desmarca_preserva_o_fim_de_linha_do_windows() -> None:
    windows = FILA.replace("\n", "\r\n")
    marcada = windows.replace("- [ ] T002", "- [X] T002")

    assert desmarca(marcada, "T002") == windows


def test_desmarca_nao_confunde_id_com_prefixo_de_outro() -> None:
    texto = "## Phase 1: Setup\n\n- [X] T0021 outra\n- [X] T002 esta\n"

    assert (
        desmarca(texto, "T002")
        == "## Phase 1: Setup\n\n- [X] T0021 outra\n- [ ] T002 esta\n"
    )
