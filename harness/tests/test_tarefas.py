"""O leitor do `tasks.md`: o template real, as filas do fixture e os arquivos publicos."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tarefas import ForaDoTemplate, caminhos_citados, le_fila

ObtemTexto = Callable[[str], str]
ObtemFila = Callable[[str, str], str]


def test_template_real_e_lido_e_ignora_o_espaco_reservado(
    tasks_publico: ObtemTexto,
) -> None:
    fila = le_fila(tasks_publico("template-1.4.6"))

    ids = [t.id for t in fila.tarefas]
    assert ids[0] == "T001"
    assert ids[-1] == "T028"
    assert "TXXX" not in ids
    assert len(ids) == 28


def test_template_real_traz_marcadores_dependencias_e_secao_de_teste(
    tasks_publico: ObtemTexto,
) -> None:
    fila = le_fila(tasks_publico("template-1.4.6"))

    t010 = fila.tarefa("T010")
    t014 = fila.tarefa("T014")
    t005 = fila.tarefa("T005")
    assert (
        t010 is not None and t010.paralela and t010.historia == "US1" and t010.de_teste
    )
    assert (
        t014 is not None and t014.dependencias == ("T012", "T013") and not t014.de_teste
    )
    assert t005 is not None and t005.fundacional and t005.historia is None


def test_publico_dotnet_com_tudo_marcado_e_notas_sob_as_tarefas(
    tasks_publico: ObtemTexto,
) -> None:
    fila = le_fila(tasks_publico("debug-mcp-0.9.5"))

    assert len(fila.tarefas) == 90
    assert all(t.marcada for t in fila.tarefas)
    assert any(t.continuacao for t in fila.tarefas)


def test_publico_rust_com_dependencias_no_texto(tasks_publico: ObtemTexto) -> None:
    fila = le_fila(tasks_publico("kalamdb-1.0.4"))

    assert len(fila.tarefas) == 62
    assert sum(1 for t in fila.tarefas if t.dependencias) == 39
    assert not any(t.marcada for t in fila.tarefas)


def test_publico_reescrito_fora_do_template_e_recusado(
    tasks_publico: ObtemTexto,
) -> None:
    with pytest.raises(ForaDoTemplate, match="checkbox sem id"):
        le_fila(tasks_publico("mostro-cli-1.2.0"))


def test_fila_do_perfil_de_referencia(fila_do_fixture: ObtemFila) -> None:
    fila = le_fila(fila_do_fixture("speckit", "001-calculadora"))

    assert [t.id for t in fila.abertas()][:3] == ["T001", "T002", "T003"]
    t003 = fila.tarefa("T003")
    assert t003 is not None and t003.de_teste
    t001 = fila.tarefa("T001")
    assert t001 is not None and t001.caminhos == ()


def test_fila_em_andamento_com_nota_reservado_e_convergencia(
    fila_do_fixture: ObtemFila,
) -> None:
    fila = le_fila(fila_do_fixture("speckit-sem-testes", "001-operacoes"))

    t001 = fila.tarefa("T001")
    t007 = fila.tarefa("T007")
    assert t001 is not None and t001.marcada and t001.continuacao
    assert t007 is not None and "Convergence" in t007.fase
    assert [t.id for t in fila.abertas()] == ["T003", "T004", "T005", "T006", "T007"]


def test_x_minusculo_e_maiusculo_e_ids_de_qualquer_tamanho() -> None:
    fila = le_fila(
        "## Phase 1: Setup\n\n- [x] T1 um\n- [X] T0042 dois\n- [ ] T100000 tres\n"
    )

    assert [(t.id, t.marcada) for t in fila.tarefas] == [
        ("T1", True),
        ("T0042", True),
        ("T100000", False),
    ]


def test_tarefa_acrescentada_no_fim_entra_na_ordem() -> None:
    texto = (
        "## Phase 1: Setup\n\n- [X] T001 base\n\n"
        "## Phase 2: Convergence\n\n- [ ] T042 lacuna per spec.md FR-001 (gap)\n"
    )
    assert [t.id for t in le_fila(texto).abertas()] == ["T042"]


def test_bloco_leva_fase_secao_notas_checkpoint_e_escopo() -> None:
    texto = (
        "## Phase 3: User Story 1 - Soma (Priority: P1)\n\n"
        "### Tests for User Story 1\n\n"
        "- [X] T010 [P] [US1] Teste em `tests/SomaTests.cs`\n"
        "  - nota do agente\n\n"
        "**Checkpoint**: historia pronta\n"
    )
    bloco = le_fila(texto).bloco("T010")

    for trecho in (
        "## Phase 3",
        "### Tests for User Story 1",
        "T010",
        "nota do agente",
        "**Checkpoint**",
        "tests/SomaTests.cs",
    ):
        assert trecho in bloco


def test_tarefa_sem_caminho_chega_como_sem_escopo_declarado() -> None:
    bloco = le_fila("## Phase 1: Setup\n\n- [ ] T001 Confirmar o build\n").bloco("T001")

    assert "Sem escopo declarado" in bloco


def test_caminhos_citados_separa_caminho_de_barra_solta() -> None:
    texto = "Mover `src/a/B.cs` e src/c/ para tests/D.Tests.cs, e/ou documentar em https://x.y/z."

    assert caminhos_citados(texto) == ("src/a/B.cs", "src/c/", "tests/D.Tests.cs")


@pytest.mark.parametrize(
    ("texto", "trecho"),
    [
        ("# Plano\n\n- [ ] **1. Testes.** algo\n", "checkbox sem id"),
        ("# Plano\n\nnada aqui\n", "nenhuma tarefa"),
        ("## Phase 1: Setup\n\n- [ ] T001 a\n- [ ] T001 b\n", "repete o id"),
    ],
)
def test_arquivo_fora_do_template_e_recusado_com_o_motivo(
    texto: str, trecho: str
) -> None:
    with pytest.raises(ForaDoTemplate, match=trecho):
        le_fila(texto)


def test_exemplo_em_bloco_de_codigo_e_comentario_nao_vira_tarefa() -> None:
    texto = (
        "<!--\n- [ ] T900 exemplo em comentario\n-->\n"
        "```text\n- [ ] T901 exemplo em codigo\n```\n"
        "## Phase 1: Setup\n\n- [ ] T001 real\n"
    )
    assert [t.id for t in le_fila(texto).tarefas] == ["T001"]
