"""O executor da afericao da auditoria, sem modelo: o corpus le, os pares fecham e o repo monta."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

import auditoria

EXECUTOR = Path(__file__).resolve().parents[1] / "aferir-auditoria.py"


def _executor() -> ModuleType:
    especificacao = importlib.util.spec_from_file_location("aferir_auditoria", EXECUTOR)
    assert especificacao is not None and especificacao.loader is not None
    modulo = importlib.util.module_from_spec(especificacao)
    sys.modules["aferir_auditoria"] = modulo
    especificacao.loader.exec_module(modulo)
    return modulo


aferir = _executor()


def test_todo_caso_do_corpus_le_e_tem_o_par_do_outro_lado() -> None:
    casos = {caso.id: caso for caso in aferir.carrega(aferir.CORPUS, [])}
    assert casos
    for caso in casos.values():
        assert caso.porque and caso.arvore and len(caso.tarefas) >= 2
        par = casos[caso.par]
        assert par.par == caso.id
        assert {caso.esperado, par.esperado} == {aferir.EMITIR, aferir.CALAR}


def test_o_corpus_nao_e_so_de_uma_pilha() -> None:
    pilhas = {caso.pilha for caso in aferir.carrega(aferir.CORPUS, [])}
    assert len(pilhas) >= 3


def test_o_repositorio_do_caso_tem_um_commit_por_tarefa_e_a_base_no_inicio(
    tmp_path: Path,
) -> None:
    caso = aferir.carrega(aferir.CORPUS, ["idor-composto-node"])[0]
    raiz = tmp_path / "caso"
    base = aferir.monta(caso, raiz)
    registro = auditoria.Registro.le(raiz / auditoria.DIRETORIO / auditoria.REGISTRO)
    assert registro.base == base
    commits = subprocess.run(
        ["git", "-C", str(raiz), "rev-list", "--count", f"{base}..HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert commits == str(len(caso.tarefas))
    escopo = auditoria.define_escopo(raiz, "acumulado", base)
    assert escopo is not None and "src/limpeza.js" in escopo.arquivos
    assert (raiz / ".claude" / "agents" / "audit-authz.md").is_file()


@pytest.mark.parametrize(
    ("emitir", "calar", "leitura"),
    [
        ("emitir", "calar", "calibrado"),
        ("emitir", "emitir", "firme demais"),
        ("calar", "calar", "mole demais"),
        ("instavel", "calar", "instável"),
    ],
)
def test_a_leitura_do_par(emitir: str, calar: str, leitura: str) -> None:
    assert aferir.leitura_do_par(emitir, calar) == leitura
