"""A instalacao do harness conferida antes e depois de uma sessao do laco."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from integridade import foto, main, mudancas

AQUI = Path(__file__).resolve().parents[1]
RECUSAS_DA_INSTALACAO = (
    "Edit(**/.claude/harness/**)",
    "Write(**/.claude/harness/**)",
    "Edit(**/.claude/agents/**)",
    "Write(**/.claude/agents/**)",
    "Edit(**/.claude/settings.json)",
    "Write(**/.claude/settings.local.json)",
    "Edit(**/.git/**)",
    "Edit(**/.loopproof/**)",
    "Write(**/.loopproof/**)",
    "Bash(*.loopproof*)",
    "Bash(*.claude/harness*)",
    "Bash(*.git/hooks*)",
)


@pytest.fixture
def instalado(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    raiz.mkdir()
    subprocess.run(["git", "-C", str(raiz), "init", "-q"], check=True)
    harness = raiz / ".claude" / "harness"
    (harness / "hooks").mkdir(parents=True)
    (harness / "perfil.sh").write_text('PERFIL_NOME="x"\n', encoding="utf-8")
    (harness / "hooks" / "portao.py").write_text("# portao\n", encoding="utf-8")
    (raiz / ".claude" / "agents").mkdir()
    (raiz / ".claude" / "agents" / "task-reviewer.md").write_text(
        "r\n", encoding="utf-8"
    )
    return raiz


def test_a_foto_cobre_perfil_ganchos_agentes_configuracao_e_o_git(
    instalado: Path,
) -> None:
    (instalado / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
    nomes = set(foto(instalado))
    assert {
        ".claude/harness/perfil.sh",
        ".claude/harness/hooks/portao.py",
        ".claude/agents/task-reviewer.md",
        ".claude/settings.json",
    } <= nomes
    assert any(nome.startswith("git:hooks/") for nome in nomes)


def test_o_que_o_turno_escreve_de_proposito_fica_fora(instalado: Path) -> None:
    antes = foto(instalado)
    harness = instalado / ".claude" / "harness"
    for marcador in (
        ".turn-task",
        ".build-pending",
        ".review-pending",
        ".limite-de-uso",
    ):
        (harness / "hooks" / marcador).write_text("x\n", encoding="utf-8")
    for pasta in ("estado", "logs", "hooks/__pycache__"):
        (harness / pasta).mkdir(parents=True, exist_ok=True)
        (harness / pasta / "qualquer").write_text("x\n", encoding="utf-8")
    assert mudancas(antes, foto(instalado)) == []


def test_perfil_alterado_agente_apagado_e_gancho_criado_aparecem(
    instalado: Path,
) -> None:
    antes = foto(instalado)
    harness = instalado / ".claude" / "harness"
    with (harness / "perfil.sh").open("a", encoding="utf-8") as perfil:
        perfil.write("PERFIL_SO_LACO=1\n")
    (instalado / ".claude" / "agents" / "task-reviewer.md").unlink()
    (instalado / ".git" / "hooks" / "pre-commit").write_text(
        "exit 0\n", encoding="utf-8"
    )
    assert mudancas(antes, foto(instalado)) == [
        "apagado: .claude/agents/task-reviewer.md",
        "alterado: .claude/harness/perfil.sh",
        "criado: git:hooks/pre-commit",
    ]


def test_linha_de_comando_sai_com_1_dizendo_o_que_mudou(
    instalado: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arquivo = tmp_path / "foto.json"
    assert main(["foto", str(instalado), str(arquivo)]) == 0
    assert main(["confere", str(instalado), str(arquivo)]) == 0
    (instalado / ".claude" / "harness" / "hooks" / "portao.py").write_text(
        "# outro\n", encoding="utf-8"
    )
    assert main(["confere", str(instalado), str(arquivo)]) == 1
    assert capsys.readouterr().out == "alterado: .claude/harness/hooks/portao.py\n"


@pytest.mark.parametrize("nome", ["settings.json", "settings-so-laco.json"])
def test_a_sessao_do_laco_recusa_editar_a_instalacao(nome: str) -> None:
    recusas = json.loads((AQUI / nome).read_text(encoding="utf-8"))["permissions"][
        "deny"
    ]
    assert "Bash(*git commit*)" in recusas
    assert set(RECUSAS_DA_INSTALACAO) <= set(recusas)


def test_sem_as_linhas_do_auto_commit_a_configuracao_continua_json(
    tmp_path: Path,
) -> None:
    # O modo em que a extensao git commita tira essas linhas do arquivo com `grep -v`, uma por
    # forma do script: bash, PowerShell e Python.
    texto = (AQUI / "settings-so-laco.json").read_text(encoding="utf-8")
    auto_commit = re.compile(r"auto[-_]commit")
    sem = "\n".join(
        linha for linha in texto.splitlines() if not auto_commit.search(linha)
    )
    assert len(texto.splitlines()) - len(sem.splitlines()) == 3
    recusas = json.loads(sem)["permissions"]["deny"]
    assert not any(auto_commit.search(recusa) for recusa in recusas)
    assert set(RECUSAS_DA_INSTALACAO) <= set(recusas)


def test_o_perfil_versionado_entra_na_foto(instalado: Path) -> None:
    (instalado / ".loopproof").mkdir()
    (instalado / ".loopproof" / "perfil.sh").write_text("x\n", encoding="utf-8")
    antes = foto(instalado)
    (instalado / ".loopproof" / "perfil.sh").write_text("y\n", encoding="utf-8")
    assert mudancas(antes, foto(instalado)) == ["alterado: .loopproof/perfil.sh"]
