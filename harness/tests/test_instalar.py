"""O instalador: o que ele grava, o que exclui localmente e o que se recusa a fazer."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

import perfil

RAIZ = Path(__file__).resolve().parents[2]
PERFIS = RAIZ / "fixture" / "perfis"
CONTRATOS = RAIZ / "fixture" / "contratos"


def _carrega_instalador() -> ModuleType:
    especificacao = importlib.util.spec_from_file_location(
        "instalar", RAIZ / "harness" / "instalar.py"
    )
    assert especificacao is not None and especificacao.loader is not None
    modulo = importlib.util.module_from_spec(especificacao)
    sys.modules["instalar"] = modulo
    especificacao.loader.exec_module(modulo)
    return modulo


instalar = _carrega_instalador()


def _git(raiz: Path, *argumentos: str) -> str:
    return subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.fixture
def ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(PERFIS))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(CONTRATOS))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    raiz = tmp_path / "consumidor"
    raiz.mkdir()
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "t@l")
    _git(raiz, "config", "user.name", "t")
    (raiz / "CLAUDE.md").write_text("contrato do time\n", encoding="utf-8")
    (raiz / ".claude").mkdir()
    (raiz / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
    (raiz / ".claude" / "agents").mkdir()
    (raiz / ".claude" / "agents" / "do-time.md").write_text(
        "agente\n", encoding="utf-8"
    )
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "do time")
    return raiz


def _perfil_com(tmp_path: Path, nome: str, extra: str) -> Path:
    perfis = tmp_path / "perfis"
    perfis.mkdir(exist_ok=True)
    base = (PERFIS / "speckit.perfil.sh").read_text(encoding="utf-8")
    (perfis / f"{nome}.perfil.sh").write_text(base + "\n" + extra, encoding="utf-8")
    contratos = tmp_path / "contratos"
    contratos.mkdir(exist_ok=True)
    (contratos / f"contrato-{nome}.md").write_text("# contrato\n", encoding="utf-8")
    return perfis


def _exclude(repo: Path) -> list[str]:
    return (repo / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()


@pytest.mark.usefixtures("ambiente")
def test_instalar_nao_toca_em_nada_versionado(repo: Path) -> None:
    assert instalar.main(["speckit", str(repo)]) == 0
    assert _git(repo, "status", "--porcelain") == ""
    assert (repo / "CLAUDE.md").read_text(encoding="utf-8") == "contrato do time\n"
    assert (repo / ".claude" / "settings.json").read_text(encoding="utf-8") == "{}\n"
    harness = repo / ".claude" / "harness"
    for gravado in ("perfil.sh", "ralph.sh", "settings.json", "contrato.md"):
        assert (harness / gravado).is_file()
    assert (harness / "hooks" / "portao.py").is_file()
    assert (harness / "hooks" / "build-gate.sh").is_file()
    assert not (harness / "hooks" / "pre-commit-nao-vazamento.sh").exists()


@pytest.mark.usefixtures("ambiente")
def test_a_exclusao_e_por_arquivo_gravado_e_reescrita_a_cada_instalacao(
    repo: Path,
) -> None:
    exclude = repo / ".git" / "info" / "exclude"
    exclude.write_text("# do clone\n*.log\n.claude/\n.specify/\n", encoding="utf-8")

    assert instalar.main(["speckit", str(repo)]) == 0
    assert instalar.main(["speckit", str(repo)]) == 0

    linhas = _exclude(repo)
    assert linhas[:2] == ["# do clone", "*.log"]
    assert ".claude/" not in linhas and ".specify/" not in linhas
    assert linhas.count(instalar.INICIO_DO_BLOCO) == 1
    bloco = linhas[linhas.index(instalar.INICIO_DO_BLOCO) + 1 : -1]
    assert bloco[:2] == [".claude/harness/", ".claude/settings.local.json"]
    assert ".claude/agents/task-reviewer.md" in bloco
    assert ".claude/agents/audit-input-flow.md" in bloco
    assert ".claude/agents/do-time.md" not in bloco
    assert linhas[-1] == instalar.FIM_DO_BLOCO


@pytest.mark.usefixtures("ambiente")
def test_o_contrato_e_o_de_metodo_mais_o_do_repositorio(repo: Path) -> None:
    instalar.main(["speckit", str(repo)])
    contrato = (repo / ".claude" / "harness" / "contrato.md").read_bytes()
    metodo = (RAIZ / "harness" / "contratos" / "contrato-metodo.md").read_bytes()
    do_repo = (CONTRATOS / "contrato-speckit.md").read_bytes()
    assert contrato == metodo + b"\n\n---\n\n" + do_repo


def test_linhas_a_mais_do_perfil_entram_no_bloco(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = _perfil_com(tmp_path, "comextra", "PERFIL_EXCLUIR=('relatorios/*')\n")
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    assert instalar.main(["comextra", str(repo)]) == 0
    assert "relatorios/*" in _exclude(repo)


def test_o_revisor_instalado_leva_o_modelo_do_perfil(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = _perfil_com(
        tmp_path, "commodelo", 'PERFIL_MODELO_REVISOR_TAREFA="claude-haiku-5-5"\n'
    )
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    assert instalar.main(["commodelo", str(repo)]) == 0
    agentes = repo / ".claude" / "agents"
    tarefa = (agentes / "task-reviewer.md").read_text(encoding="utf-8")
    seguranca = (agentes / "security-reviewer.md").read_text(encoding="utf-8")
    assert "\nmodel: claude-haiku-5-5\n" in tarefa
    assert tarefa.count("model: ") == 1
    assert "\nmodel: claude-opus-5-5\n" in seguranca
    assert (agentes / "do-time.md").read_text(encoding="utf-8") == "agente\n"


def test_os_agentes_da_auditoria_levam_o_modelo_do_perfil(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = _perfil_com(
        tmp_path, "comauditoria", 'PERFIL_MODELO_AUDITORIA="claude-sonnet-5-5"\n'
    )
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    assert instalar.main(["comauditoria", str(repo)]) == 0
    agentes = repo / ".claude" / "agents"
    for nome in (*perfil.EIXOS_DA_AUDITORIA, perfil.CONSOLIDADOR_DA_AUDITORIA):
        texto = (agentes / f"{nome}.md").read_text(encoding="utf-8")
        assert f"\nname: {nome}\n" in texto
        assert "\nmodel: claude-sonnet-5-5\n" in texto
        assert texto.count("model: ") == 1
    seguranca = (agentes / "security-reviewer.md").read_text(encoding="utf-8")
    assert "\nmodel: claude-opus-5-5\n" in seguranca


@pytest.mark.usefixtures("ambiente")
def test_agente_editado_a_mao_e_guardado_antes_de_reinstalar(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert instalar.main(["speckit", str(repo)]) == 0
    agente = repo / ".claude" / "agents" / "task-reviewer.md"
    original = agente.read_text(encoding="utf-8")
    capsys.readouterr()

    # Reinstalar sem edicao nao guarda nada.
    assert instalar.main(["speckit", str(repo)]) == 0
    editados = repo / ".claude" / "harness" / instalar.AGENTES_EDITADOS
    assert not editados.exists()

    agente.write_text(original + "\nRegra do time.\n", encoding="utf-8")
    assert instalar.main(["speckit", str(repo)]) == 0
    guardados = list(editados.glob("task-reviewer-*.md"))
    assert len(guardados) == 1
    assert "Regra do time." in guardados[0].read_text(encoding="utf-8")
    assert agente.read_text(encoding="utf-8") == original
    assert (
        "task-reviewer.md foi editado depois da instalacao" in capsys.readouterr().err
    )


@pytest.mark.usefixtures("ambiente")
def test_trocar_o_modelo_pela_tela_e_reinstalar_nao_conta_como_edicao(
    repo: Path,
) -> None:
    assert instalar.main(["speckit", str(repo)]) == 0
    instalado = repo / ".claude" / "harness" / "perfil.sh"
    perfil.grava_escolhas(
        instalado, {"PERFIL_MODELO_REVISOR_TAREFA": "claude-haiku-5-5"}
    )
    assert instalar.main(["speckit", str(repo)]) == 0
    assert instalar.main(["speckit", str(repo)]) == 0
    agente = (repo / ".claude" / "agents" / "task-reviewer.md").read_text(
        encoding="utf-8"
    )
    assert "\nmodel: claude-haiku-5-5\n" in agente
    assert not (repo / ".claude" / "harness" / instalar.AGENTES_EDITADOS).exists()


@pytest.mark.usefixtures("ambiente")
def test_revisor_sem_definicao_no_perfil_recusa_a_instalacao(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    perfis = _perfil_com(
        tmp_path, "errado", "PERFIL_REVISORES=(task-reviewer revisor-errado)\n"
    )
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    assert instalar.main(["errado", str(repo)]) == 1
    assert "revisor sem definicao: revisor-errado" in capsys.readouterr().err
    assert not (repo / ".claude" / "harness").exists()


@pytest.mark.usefixtures("ambiente")
def test_revisor_do_time_conta_como_definido(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = _perfil_com(
        tmp_path, "dotime", "PERFIL_REVISORES=(task-reviewer do-time)\n"
    )
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    assert instalar.main(["dotime", str(repo)]) == 0


def test_pre_commit_so_entra_com_a_regra_ligada(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = _perfil_com(tmp_path, "ligada", "PERFIL_NAO_VAZAMENTO=1\n")
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    gancho = repo / ".git" / "hooks" / "pre-commit"
    assert instalar.main(["ligada", str(repo)]) == 0
    assert instalar.MARCA_DO_PRE_COMMIT in gancho.read_text(encoding="utf-8")


def test_pre_commit_alheio_nao_e_sobrescrito(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = _perfil_com(tmp_path, "ligada", "PERFIL_NAO_VAZAMENTO=1\n")
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    gancho = repo / ".git" / "hooks" / "pre-commit"
    gancho.parent.mkdir(parents=True, exist_ok=True)
    gancho.write_text("#!/bin/sh\necho do time\n", encoding="utf-8")
    assert instalar.main(["ligada", str(repo)]) == 1
    assert gancho.read_text(encoding="utf-8") == "#!/bin/sh\necho do time\n"


def test_core_hooks_path_recusa_o_pre_commit(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = _perfil_com(tmp_path, "ligada", "PERFIL_NAO_VAZAMENTO=1\n")
    monkeypatch.setenv("HARNESS_PERFIS_DIR", str(perfis))
    monkeypatch.setenv("HARNESS_CONTRATOS_DIR", str(tmp_path / "contratos"))
    _git(repo, "config", "core.hooksPath", ".husky")
    assert instalar.main(["ligada", str(repo)]) == 1
    assert not (repo / ".husky").exists()


@pytest.mark.usefixtures("ambiente")
def test_instalacao_antiga_direto_em_claude_para_a_instalacao(repo: Path) -> None:
    (repo / ".claude" / "ralph.sh").write_text("antigo\n", encoding="utf-8")
    assert instalar.main(["speckit", str(repo)]) == 1
    assert not (repo / ".claude" / "harness").exists()


@pytest.mark.usefixtures("ambiente")
def test_perfil_desconhecido_e_destino_que_nao_e_repositorio(
    repo: Path, tmp_path: Path
) -> None:
    assert instalar.main(["nao-existe", str(repo)]) == 1
    assert instalar.main(["speckit", str(tmp_path / "vazio")]) == 1
    assert instalar.main(["speckit"]) == 1


@pytest.mark.usefixtures("ambiente")
def test_listar_mostra_os_perfis_da_origem(capsys: pytest.CaptureFixture[str]) -> None:
    assert instalar.main(["--listar"]) == 0
    assert "  speckit-sem-testes" in capsys.readouterr().out


def test_reinstalar_substitui_a_skill_em_vez_de_aninhar(
    repo: Path, tmp_path: Path
) -> None:
    origem = tmp_path / "skills"
    (origem / "speckit-referencia").mkdir(parents=True)
    skill = origem / "speckit-referencia" / "SKILL.md"
    instalacao = instalar.Instalacao(
        instalar.OrigemDoPerfil.nomeada("speckit", instalar.Origens(PERFIS, CONTRATOS)),
        repo,
    )
    for versao in ("v1", "v2", "v3"):
        skill.write_text(versao, encoding="utf-8")
        instalacao.copia_as_skills(origem)

    instalada = repo / ".claude" / "skills" / "speckit-referencia"
    assert sorted(
        p.relative_to(instalada).as_posix() for p in instalada.rglob("*")
    ) == ["SKILL.md"]
    assert (instalada / "SKILL.md").read_text(encoding="utf-8") == "v3"


@pytest.mark.usefixtures("ambiente")
def test_a_tela_de_operacao_vai_junto_e_fica_fora_do_git(repo: Path) -> None:
    assert instalar.main(["speckit", str(repo)]) == 0
    harness = repo / ".claude" / "harness"
    assert (harness / "tela.py").is_file()
    assert (harness / "operacao" / "janela.py").is_file()
    assert (harness / "operacao" / "icone.svg").is_file()
    assert _git(repo, "status", "--porcelain") == ""


# A janela aberta da copia instalada, num processo proprio e so com o caminho de busca dela,
# como o `uv run .claude/harness/tela.py` a abre: o clone nao pode emprestar um modulo que a
# instalacao nao traz.
ABRE_A_JANELA_INSTALADA = """\
import sys
from pathlib import Path

harness = Path(sys.argv[1])
sys.path[:0] = [str(harness / "hooks"), str(harness)]
from PySide6.QtWidgets import QApplication

from operacao.instalacao import acha
from operacao.janela import Janela

aplicacao = QApplication([])
janela = Janela(acha(harness.parents[1]))
print(janela.abas.count())
"""


@pytest.mark.usefixtures("ambiente")
def test_a_tela_da_copia_instalada_abre_sem_o_instalador(repo: Path) -> None:
    pytest.importorskip("PySide6")
    assert instalar.main(["speckit", str(repo)]) == 0
    harness = repo / ".claude" / "harness"
    assert not (harness / "instalar.py").exists()
    aberta = subprocess.run(
        [sys.executable, "-I", "-c", ABRE_A_JANELA_INSTALADA, str(harness)],
        capture_output=True,
        text=True,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        timeout=120,
        check=False,
    )
    assert aberta.returncode == 0, aberta.stderr
    assert aberta.stdout.strip() == "5"


@pytest.mark.usefixtures("ambiente")
def test_reinstalar_conserva_as_escolhas_de_quem_opera(repo: Path) -> None:
    assert instalar.main(["speckit", str(repo)]) == 0
    instalado = repo / ".claude" / "harness" / "perfil.sh"
    perfil.grava_escolhas(
        instalado, {"PERFIL_MODELO_REVISOR_TAREFA": "claude-haiku-5-5"}
    )
    assert instalar.main(["speckit", str(repo)]) == 0
    assert perfil.escolhas(instalado.read_text(encoding="utf-8")) == {
        "PERFIL_MODELO_REVISOR_TAREFA": "claude-haiku-5-5"
    }
    tarefa = repo / ".claude" / "agents" / "task-reviewer.md"
    assert "\nmodel: claude-haiku-5-5\n" in tarefa.read_text(encoding="utf-8")


def _perfil_na_pasta(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "perfil.sh").write_text(
        (PERFIS / "speckit.perfil.sh").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (pasta / "contrato.md").write_bytes(b"# contrato do repositorio\n")
    (pasta / "precedentes.md").write_bytes(b"# precedentes\n")


def test_o_perfil_versionado_no_repositorio_instala_sem_pasta_de_perfis(
    repo: Path,
) -> None:
    _perfil_na_pasta(repo / ".loopproof")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "perfil do laco")

    assert instalar.main(["--do-repositorio", str(repo)]) == 0

    harness = repo / ".claude" / "harness"
    assert (
        (harness / "contrato.md")
        .read_bytes()
        .endswith(b"\n\n---\n\n# contrato do repositorio\n")
    )
    assert (harness / "precedentes.md").read_text(encoding="utf-8") == "# precedentes\n"
    assert (harness / "perfil.sh").read_bytes() == (
        repo / ".loopproof" / "perfil.sh"
    ).read_bytes()
    assert _git(repo, "status", "--porcelain") == ""
    assert not any(".loopproof" in linha for linha in _exclude(repo))


def test_o_perfil_local_fica_dentro_da_instalacao_e_fora_do_git(repo: Path) -> None:
    _perfil_na_pasta(repo / ".claude" / "harness" / "perfil-local")

    assert instalar.main(["--do-repositorio", str(repo)]) == 0
    assert instalar.main(["--do-repositorio", str(repo)]) == 0

    harness = repo / ".claude" / "harness"
    assert (harness / "perfil-local" / "perfil.sh").is_file()
    assert (
        (harness / "contrato.md")
        .read_bytes()
        .endswith(b"\n\n---\n\n# contrato do repositorio\n")
    )
    assert _git(repo, "status", "--porcelain") == ""


def test_dois_perfis_no_repositorio_recusam_a_instalacao(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _perfil_na_pasta(repo / ".loopproof")
    _perfil_na_pasta(repo / ".claude" / "harness" / "perfil-local")

    assert instalar.main(["--do-repositorio", str(repo)]) == 1
    assert "dois perfis" in capsys.readouterr().err
    assert not (repo / ".claude" / "harness" / "perfil.sh").exists()


def test_repositorio_sem_perfil_diz_onde_grava_lo(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert instalar.main(["--do-repositorio", str(repo)]) == 1
    erro = capsys.readouterr().err
    assert ".loopproof/" in erro and ".claude/harness/perfil-local/" in erro


@pytest.mark.usefixtures("ambiente")
def test_a_instalacao_registra_a_versao_do_harness(repo: Path) -> None:
    assert instalar.main(["speckit", str(repo)]) == 0
    registrada = (repo / ".claude" / "harness" / "versao.json").read_text(
        encoding="utf-8"
    )
    assert registrada == '{"versao": "' + instalar.versao_do_harness() + '"}\n'
    assert instalar.versao_do_harness()
