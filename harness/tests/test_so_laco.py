"""O laco sem o portao: o laco commita a tarefa que ganhou o `[X]`, e conta tentativa sem ele."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import fila
import pytest
from estado import BLOQUEADA, CONCLUIDA, Estado, caminho
from mensagem import Regras

RAIZ = Path(__file__).resolve().parents[2]
FILA_DO_FIXTURE = (
    RAIZ
    / "fixture"
    / "consumidor"
    / "speckit"
    / "specs"
    / "001-calculadora"
    / "tasks.md"
)
FEATURE = "001-calculadora"
TAREFA = "T002"


def _git(raiz: Path, *argumentos: str) -> str:
    return subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    especificacao = raiz / "specs" / FEATURE
    especificacao.mkdir(parents=True)
    texto = FILA_DO_FIXTURE.read_text(encoding="utf-8")
    (especificacao / "tasks.md").write_text(texto, encoding="utf-8", newline="\n")
    (raiz / "src").mkdir()
    (raiz / "src" / "A.cs").write_text("um\n", encoding="utf-8")
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "t@l")
    _git(raiz, "config", "user.name", "t")
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "inicial")
    (raiz / ".specify").mkdir()
    (raiz / ".specify" / "feature.json").write_text(
        json.dumps({"feature_directory": f"specs/{FEATURE}"}), encoding="utf-8"
    )
    return raiz


def _fecha(raiz: Path) -> int:
    return fila.main(
        ["--raiz", str(raiz), "--ignoravel", ".specify/*", "fecha-sem-portao", TAREFA]
    )


def _marca(raiz: Path) -> None:
    arquivo = raiz / "specs" / FEATURE / "tasks.md"
    texto = arquivo.read_text(encoding="utf-8")
    arquivo.write_text(
        texto.replace(f"- [ ] {TAREFA} ", f"- [X] {TAREFA} ", 1),
        encoding="utf-8",
        newline="\n",
    )


def _estado(raiz: Path) -> Estado:
    return Estado.carrega(caminho(raiz, FEATURE))


def test_tarefa_marcada_vira_commit_do_laco_com_o_rodape(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "src" / "A.cs").write_text("dois\n", encoding="utf-8")
    _marca(repo)
    assert _fecha(repo) == 0
    assert capsys.readouterr().out.strip() == _git(repo, "rev-parse", "--short", "HEAD")
    mensagem = _git(repo, "log", "-1", "--format=%B")
    assert mensagem.startswith("Acrescentar `Calculadora.Metade`")
    assert mensagem.endswith("Portao: desligado")
    assert _git(repo, "log", "-1", "--format=%(trailers:key=Portao,valueonly)") == (
        "desligado"
    )
    assert set(_git(repo, "show", "--name-only", "--format=", "HEAD").split()) == {
        "src/A.cs",
        f"specs/{FEATURE}/tasks.md",
    }
    assert _estado(repo).estado_de(TAREFA) == CONCLUIDA


def test_sem_o_x_conta_tentativa_e_nao_commita(repo: Path) -> None:
    antes = _git(repo, "rev-parse", "HEAD")
    (repo / "src" / "A.cs").write_text("dois\n", encoding="utf-8")
    assert _fecha(repo) == fila.SAIDA_SEM_X
    assert _git(repo, "rev-parse", "HEAD") == antes
    assert _estado(repo).tentativas_de(TAREFA) == 1
    assert (repo / "src" / "A.cs").read_text(encoding="utf-8") == "dois\n"


def test_a_terceira_sessao_sem_o_x_bloqueia(repo: Path) -> None:
    assert _fecha(repo) == fila.SAIDA_SEM_X
    assert _fecha(repo) == fila.SAIDA_SEM_X
    assert _fecha(repo) == fila.SAIDA_BLOQUEOU
    assert _estado(repo).estado_de(TAREFA) == BLOQUEADA
    assert "sem o [X]" in _estado(repo).bloqueio_de(TAREFA)


def test_commit_recusado_devolve_a_linha_e_conta_tentativa(repo: Path) -> None:
    ganchos = repo / ".git" / "hooks"
    ganchos.mkdir(exist_ok=True)
    recusa = ganchos / "pre-commit"
    recusa.write_text("#!/bin/sh\necho recusado pelo time >&2\nexit 1\n", newline="\n")
    recusa.chmod(0o755)
    _marca(repo)
    assert _fecha(repo) == fila.SAIDA_SEM_X
    fila_atual = (repo / "specs" / FEATURE / "tasks.md").read_text(encoding="utf-8")
    assert f"- [ ] {TAREFA} " in fila_atual
    assert _estado(repo).tentativas_de(TAREFA) == 1
    assert _git(repo, "log", "--oneline").count("\n") == 0


def test_a_sessao_vai_no_rodape_quando_o_perfil_pede(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fila, "_regras_de_commit", lambda: Regras(rodapes=("sessao",)))
    _marca(repo)
    assert (
        fila.main(
            ["--raiz", str(repo), "--ignoravel", ".specify/*"]
            + ["fecha-sem-portao", TAREFA, "abc"]
        )
        == 0
    )
    assert _git(repo, "log", "-1", "--format=%b") == "Sessao: abc\nPortao: desligado"
