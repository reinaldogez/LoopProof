"""As definicoes de agente que o harness traz, conferidas como o Claude Code as le."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from perfil import CONSOLIDADOR_DA_AUDITORIA, EIXOS_DA_AUDITORIA, REVISORES_PADRAO

AGENTES = Path(__file__).resolve().parents[1] / "agents"
CABECALHO = re.compile(r"\A---\n(?P<campos>.*?)\n---\n", re.DOTALL)
# Ferramenta que escreve deixaria um revisor ou auditor mudar o que ele mesmo julga.
ESCRITA = {"Edit", "Write", "NotebookEdit"}


def _campos(arquivo: Path) -> dict[str, str]:
    texto = arquivo.read_text(encoding="utf-8")
    achado = CABECALHO.match(texto)
    assert achado, f"{arquivo.name} sem cabecalho"
    campos = {}
    for linha in achado.group("campos").splitlines():
        nome, _, valor = linha.partition(":")
        campos[nome.strip()] = valor.strip()
    return campos


DEFINICOES = sorted(AGENTES.glob("*.md"))


@pytest.mark.parametrize("arquivo", DEFINICOES, ids=lambda a: a.stem)
def test_o_nome_e_o_do_arquivo_e_o_modelo_vem_uma_vez(arquivo: Path) -> None:
    campos = _campos(arquivo)
    assert campos["name"] == arquivo.stem
    assert campos["model"]
    assert arquivo.read_text(encoding="utf-8").count("\nmodel: ") == 1


@pytest.mark.parametrize("arquivo", DEFINICOES, ids=lambda a: a.stem)
def test_nenhum_agente_do_harness_escreve(arquivo: Path) -> None:
    ferramentas = {f.strip() for f in _campos(arquivo)["tools"].split(",")}
    assert not ferramentas & ESCRITA


def test_todo_agente_que_o_perfil_nomeia_tem_definicao() -> None:
    nomes = {a.stem for a in DEFINICOES}
    esperados = {*REVISORES_PADRAO, *EIXOS_DA_AUDITORIA, CONSOLIDADOR_DA_AUDITORIA}
    assert esperados <= nomes
