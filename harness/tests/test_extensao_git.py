"""Auto-commit da extensao git do Spec Kit durante o implement: ligado ou nao."""

from __future__ import annotations

from pathlib import Path

import pytest

from extensao_git import CONFIGURACAO, eventos_que_commitam

# Trecho do template que a extensao copia na instalacao, com os comentarios dele.
TEMPLATE = """\
# Commit message style used by auto-commit hooks (speckit.git.commit):
commit_style: fixed

# Auto-commit before/after core commands.
auto_commit:
  default: {padrao}
  before_plan:
    enabled: false
    message: "[Spec Kit] Save progress before planning"
  before_implement:
    enabled: {antes}
    message: "[Spec Kit] Save progress before implementation"
  after_implement:
    enabled: {depois}   # liga o commit ao fim do implement
    message: "[Spec Kit] Implementation progress"
"""


def configura(raiz: Path, texto: str) -> None:
    arquivo = raiz / CONFIGURACAO
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(texto, encoding="utf-8")


def test_sem_a_extensao_nada_commita(tmp_path: Path) -> None:
    assert eventos_que_commitam(tmp_path) == []


def test_template_como_vem_nada_commita(tmp_path: Path) -> None:
    configura(tmp_path, TEMPLATE.format(padrao="false", antes="false", depois="false"))
    assert eventos_que_commitam(tmp_path) == []


@pytest.mark.parametrize(
    "antes, depois, esperado",
    [
        ("true", "false", ["before_implement"]),
        ("false", "true", ["after_implement"]),
        ("true", "true", ["before_implement", "after_implement"]),
    ],
)
def test_evento_ligado(
    tmp_path: Path, antes: str, depois: str, esperado: list[str]
) -> None:
    configura(tmp_path, TEMPLATE.format(padrao="false", antes=antes, depois=depois))
    assert eventos_que_commitam(tmp_path) == esperado


def test_padrao_ligado_vale_para_o_evento_sem_chave(tmp_path: Path) -> None:
    configura(
        tmp_path, "auto_commit:\n  default: true\n  before_plan:\n    enabled: false\n"
    )
    assert eventos_que_commitam(tmp_path) == ["before_implement", "after_implement"]


def test_evento_desligado_vence_o_padrao_ligado(tmp_path: Path) -> None:
    configura(tmp_path, TEMPLATE.format(padrao="true", antes="false", depois="false"))
    assert eventos_que_commitam(tmp_path) == []


def test_chave_de_mesmo_nome_fora_do_bloco_nao_conta(tmp_path: Path) -> None:
    texto = "outro:\n  after_implement:\n    enabled: true\nauto_commit:\n  default: false\n"
    configura(tmp_path, texto)
    assert eventos_que_commitam(tmp_path) == []


def test_valor_entre_aspas(tmp_path: Path) -> None:
    configura(tmp_path, 'auto_commit:\n  after_implement:\n    enabled: "true"\n')
    assert eventos_que_commitam(tmp_path) == ["after_implement"]
