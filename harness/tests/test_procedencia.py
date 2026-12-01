"""Comentario que cita procedencia de planejamento: o que conta e o que nao conta."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from procedencia import achados_no_texto, linhas_acrescentadas, no_indice


def referencias(texto: str, caminho: str = "src/A.cs") -> list[str]:
    return [achado.referencia for achado in achados_no_texto(texto, caminho)]


@pytest.mark.parametrize(
    "linha, esperado",
    [
        ("// per FR-003, arredonda para baixo", ["FR-003"]),
        ("var x = 1; // ver T012", ["T012"]),
        ("/* criterio SC-002 */ var y = 2;", ["SC-002"]),
        ("/// <summary>Entrega da US1.</summary>", ["US1"]),
        ("// como pede a User Story 2", ["User Story 2"]),
        ("// decidido no plan.md", ["plan.md"]),
        ("// item CHK004 da checklist", ["CHK004"]),
    ],
)
def test_referencia_em_comentario_c(linha: str, esperado: list[str]) -> None:
    assert referencias(linha) == esperado


def test_identificador_fora_de_comentario_nao_conta() -> None:
    texto = 'var tarefa = "T001"; // a chave vem do cliente\nvar fr = "FR-003";\n'
    assert referencias(texto) == []


def test_barra_dupla_dentro_de_texto_literal_nao_abre_comentario() -> None:
    assert referencias('var url = "http://x/T001";\n') == []
    assert referencias('var url = "http://x"; // T001\n') == ["T001"]


def test_bloco_aberto_em_linha_anterior_faz_da_linha_um_comentario() -> None:
    texto = "/*\n * explicacao\n * segundo FR-010\n */\nvar a = 1;\n"
    achados = achados_no_texto(texto, "src/A.cs")
    assert [(a.linha, a.referencia) for a in achados] == [(3, "FR-010")]


def test_so_as_linhas_pedidas_sao_lidas() -> None:
    texto = "// antigo T001\n// novo T002\n"
    achados = achados_no_texto(texto, "src/A.cs", linhas={2})
    assert [a.referencia for a in achados] == ["T002"]


@pytest.mark.parametrize(
    "caminho, texto, esperado",
    [
        ("scripts/x.sh", 'echo "#T001" # ver T002\n', ["T002"]),
        ("app/x.py", "valor = 1  # FR-001\n", ["FR-001"]),
        ("src/App.csproj", "<!-- don't: SC-001 -->\n", ["SC-001"]),
        ("db/x.sql", "select 1 -- US3\n", ["US3"]),
        ("Dockerfile", "# segundo T004\n", ["T004"]),
    ],
)
def test_estilos_de_comentario(caminho: str, texto: str, esperado: list[str]) -> None:
    assert referencias(texto, caminho) == esperado


def test_formato_sem_comentario_e_dado() -> None:
    assert referencias('{"id": "T001"}\n', "dados/tarefas.json") == []


def test_extensao_desconhecida_le_a_linha_inteira() -> None:
    assert referencias("algo T001\n", "notas/x.txt2") == ["T001"]


@pytest.mark.parametrize(
    "caminho",
    [
        "specs/001-x/tasks.md",
        ".specify/memory/constitution.md",
        ".claude/skills/a/SKILL.md",
    ]
    + ["README.md", "specs/001-x/contracts/api.yaml"],
)
def test_planejamento_e_documentacao_ficam_de_fora(caminho: str) -> None:
    assert referencias("# T001 FR-003 US1\n", caminho) == []


def test_numero_comum_nao_e_tarefa() -> None:
    assert referencias("// tenta 3 vezes, T1 e T12 sao fases do protocolo\n") == []


def test_linhas_acrescentadas_do_diff() -> None:
    diff = (
        "diff --git a/src/A.cs b/src/A.cs\n--- a/src/A.cs\n+++ b/src/A.cs\n"
        "@@ -1,0 +2,2 @@\n+a\n+b\n@@ -9 +11 @@\n-x\n+y\n"
        "diff --git a/velho.cs b/velho.cs\n--- a/velho.cs\n+++ /dev/null\n@@ -1 +0,0 @@\n-z\n"
    )
    assert linhas_acrescentadas(diff) == {"src/A.cs": {2, 3, 11}}


def _git(raiz: Path, *argumentos: str) -> None:
    subprocess.run(
        ["git", "-C", str(raiz), *argumentos], check=True, capture_output=True
    )


def test_no_indice_le_o_conteudo_preparado_e_nao_o_da_arvore(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "prova@exemplo")
    _git(tmp_path, "config", "user.name", "prova")
    arquivo = tmp_path / "src" / "A.cs"
    arquivo.parent.mkdir()
    arquivo.write_text("// antigo T001\nclass A {}\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "inicio")

    arquivo.write_text("// antigo T001\nclass A {} // per FR-003\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    # A arvore muda depois de preparar: o que vai para o commit e o indice.
    arquivo.write_text("// antigo T001\nclass A {}\n", encoding="utf-8")

    achados = no_indice(str(tmp_path))
    assert [(a.arquivo, a.linha, a.referencia) for a in achados] == [
        ("src/A.cs", 2, "FR-003")
    ]
