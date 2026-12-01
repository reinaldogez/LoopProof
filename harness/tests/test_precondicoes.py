"""O que impede uma rodada sem humano, e a forma do implement que o laco chama."""

from __future__ import annotations

from pathlib import Path

import pytest

from feature import Feature, ImplementAusente, forma_do_implement
from precondicoes import pendencias


def feature(tmp_path: Path, **arquivos: str) -> Feature:
    diretorio = tmp_path / "specs" / "001-a"
    diretorio.mkdir(parents=True)
    (diretorio / "tasks.md").write_text(
        "## Phase 1: Setup\n\n- [ ] T001 a\n", encoding="utf-8"
    )
    for nome, texto in arquivos.items():
        caminho = diretorio / nome.replace("__", "/")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(texto, encoding="utf-8")
    return Feature(raiz=tmp_path, diretorio=diretorio)


def test_planejamento_fechado_nao_tem_pendencia(tmp_path: Path) -> None:
    alvo = feature(
        tmp_path,
        **{
            "spec.md": "# Spec\n\n- **FR-001**: O sistema MUST somar.\n",
            "checklists__requirements.md": "- [x] No [NEEDS CLARIFICATION] markers remain\n",
        },
    )

    assert pendencias(alvo) == []


def test_item_aberto_de_checklist_e_nomeado_com_arquivo_e_linha(tmp_path: Path) -> None:
    alvo = feature(
        tmp_path,
        **{
            "checklists__requirements.md": "# Checklist\n\n- [x] CHK001 feito\n- [ ] CHK002 aberto\n"
        },
    )

    (achado,) = pendencias(alvo)

    assert achado.arquivo == "specs/001-a/checklists/requirements.md"
    assert achado.linha == 4
    assert "CHK002" in str(achado)


def test_duvida_sobrando_no_plano_e_nomeada(tmp_path: Path) -> None:
    alvo = feature(
        tmp_path,
        **{"plan.md": "# Plano\n\n**Storage**: [NEEDS CLARIFICATION: qual banco?]\n"},
    )

    (achado,) = pendencias(alvo)

    assert achado.arquivo == "specs/001-a/plan.md"
    assert achado.motivo == "NEEDS CLARIFICATION"


def test_exemplo_em_comentario_ou_bloco_de_codigo_nao_e_duvida(tmp_path: Path) -> None:
    spec = (
        "# Spec\n\n<!--\n  Marque [NEEDS CLARIFICATION: ...] o que faltar.\n-->\n\n"
        "```text\n- [ ] exemplo\n[NEEDS CLARIFICATION: exemplo]\n```\n"
    )
    alvo = feature(
        tmp_path, **{"spec.md": spec, "checklists__a.md": "```\n- [ ] x\n```\n"}
    )

    assert pendencias(alvo) == []


@pytest.mark.parametrize(
    ("instalado", "comando"),
    [
        (".claude/skills/speckit-implement/SKILL.md", "/speckit-implement"),
        (".claude/commands/speckit.implement.md", "/speckit.implement"),
    ],
)
def test_a_forma_do_implement_e_a_instalada(
    tmp_path: Path, instalado: str, comando: str
) -> None:
    arquivo = tmp_path / instalado
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text("---\n---\n", encoding="utf-8")

    assert forma_do_implement(tmp_path) == comando


def test_sem_implement_instalado_diz_o_que_procurou(tmp_path: Path) -> None:
    opencode = tmp_path / ".opencode" / "commands" / "speckit.implement.md"
    opencode.parent.mkdir(parents=True)
    opencode.write_text("---\n---\n", encoding="utf-8")

    with pytest.raises(ImplementAusente, match="speckit-implement/SKILL.md"):
        forma_do_implement(tmp_path)
