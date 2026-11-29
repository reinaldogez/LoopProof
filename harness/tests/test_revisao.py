"""A segunda passada de revisao, com um agente falso no caminho de busca."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
import revisao

AgenteFalso = Callable[[dict[str, str | None]], Path]


@pytest.fixture
def agente_falso(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AgenteFalso:
    """Poe um `claude` no caminho de busca que responde por revisor.

    Resposta `None` e o revisor indisponivel: o binario sai com erro. O prompt que cada revisor
    recebeu fica em `<dir>/<revisor>.prompt`.
    """

    def instala(respostas: dict[str, str | None]) -> Path:
        diretorio = tmp_path / "bin"
        diretorio.mkdir(exist_ok=True)
        casos = []
        for agente, resposta in respostas.items():
            if resposta is None:
                casos.append(f"  {agente}) exit 1 ;;")
            else:
                (diretorio / f"{agente}.resposta").write_text(
                    resposta, encoding="utf-8"
                )
                casos.append(f'  {agente}) cat "$aqui/{agente}.resposta" ;;')
        script = (
            "#!/usr/bin/env bash\n"
            'aqui="$(cd "$(dirname "$0")" && pwd)"\n'
            'cat > "$aqui/$3.prompt"\n'
            'printf \'%s\\n\' "$@" > "$aqui/$3.args"\n'
            'case "$3" in\n' + "\n".join(casos) + "\n  *) exit 1 ;;\nesac\n"
        )
        claude = diretorio / "claude"
        claude.write_text(script, encoding="utf-8", newline="\n")
        claude.chmod(0o755)
        monkeypatch.setenv("PATH", f"{diretorio}{os.pathsep}{os.environ['PATH']}")
        return diretorio

    return instala


@pytest.fixture
def repositorio(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    raiz.mkdir()
    git = ["git", "-C", str(raiz)]
    subprocess.run([*git, "init", "-q"], check=True)
    (raiz / "a.txt").write_text("um\n", encoding="utf-8")
    subprocess.run([*git, "add", "a.txt"], check=True)
    return raiz


ACHADO = "# Finding 1: algo\n\n* Confianca: 0.9\n"
LIMPO = "Nenhum finding >= 0.8."


def test_prompt_do_modo_auto_traz_os_tres_insumos_na_ordem() -> None:
    prompt = revisao.monta_prompt("auto", "bloco\n\n", "prec\n", "diff\n")
    assert prompt == (
        "Modo: auto. Emita o relatorio SEM a linha de supressao (o leitor e o proximo turno do\n"
        "agente, nao um humano). Revise o diff preparado abaixo contra o bloco da tarefa.\n"
        "Reporte apenas findings com confianca >= 0.8. Se nao houver, diga isso em uma linha.\n"
        "\n"
        "=== BLOCO DA TAREFA ===\n"
        "bloco\n"
        "\n"
        "=== PRECEDENTES DO REPOSITÓRIO ===\n"
        "prec\n"
        "\n"
        "=== DIFF PREPARADO ===\n"
        "diff"
    )


def test_prompt_do_modo_manual_pede_a_linha_de_supressao() -> None:
    prompt = revisao.monta_prompt("manual", "", None, "")
    assert prompt.startswith("Modo: manual. Emita o relatorio COM a linha de supressao")
    assert "(nenhum arquivo de precedentes declarado no perfil" in prompt


def test_achado_conta_em_qualquer_nivel_de_titulo_e_titulo_de_revisor_nao() -> None:
    relatorio = "# Finding 1: a\n## Finding 2: b\n### Finding 3: c\n## Revisor: x\n"
    assert revisao.conta_findings(relatorio) == 3
    assert revisao.conta_findings("texto que cita # Finding 1: no meio") == 0


def test_revisao_limpa_nomeia_quem_revisou(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agente_falso({"task-reviewer": LIMPO, "security-reviewer": LIMPO})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()
    (ganchos / revisao.PENDENTE).write_text("finding velho", encoding="utf-8")

    segue = revisao.portao(repositorio, ganchos, [], None, "T002", "bloco")

    assert segue
    assert not (ganchos / revisao.PENDENTE).exists()
    assert (
        "review: sem findings >= 0.8 (task-reviewer security-reviewer)."
        in capsys.readouterr().err
    )


def test_cada_revisor_roda_no_modelo_que_o_perfil_lhe_da(
    agente_falso: AgenteFalso, repositorio: Path
) -> None:
    bin_ = agente_falso({"task-reviewer": LIMPO, "security-reviewer": LIMPO})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()
    modelos = {"task-reviewer": "modelo-de-tarefa", "security-reviewer": ""}

    revisao.portao(repositorio, ganchos, [], None, "T002", "bloco", modelos)

    tarefa = (bin_ / "task-reviewer.args").read_text(encoding="utf-8").split()
    seguranca = (bin_ / "security-reviewer.args").read_text(encoding="utf-8").split()
    assert tarefa[-2:] == ["--model", "modelo-de-tarefa"]
    assert "--model" not in seguranca


def test_finding_de_um_revisor_retem_e_fica_sob_o_nome_dele(
    agente_falso: AgenteFalso, repositorio: Path
) -> None:
    agente_falso({"task-reviewer": LIMPO, "security-reviewer": ACHADO})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    segue = revisao.portao(repositorio, ganchos, [], None, "T002", "bloco")

    assert not segue
    pendente = (ganchos / revisao.PENDENTE).read_text(encoding="utf-8")
    assert "Findings da revisao da tarefa T002" in pendente
    secao = pendente.split("## Revisor: security-reviewer", 1)[1]
    assert "# Finding 1: algo" in secao


def test_achado_aninhado_num_titulo_de_nivel_dois_tambem_retem(
    agente_falso: AgenteFalso, repositorio: Path
) -> None:
    agente_falso({"task-reviewer": "## Finding 1: aninhado\n"})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()
    assert not revisao.portao(repositorio, ganchos, ["task-reviewer"], None, "T002", "")


def test_revisor_indisponivel_nao_e_veredito_e_libera(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agente_falso({"task-reviewer": None, "security-reviewer": None})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    assert revisao.portao(repositorio, ganchos, [], None, "T002", "")
    assert not (ganchos / revisao.PENDENTE).exists()
    assert (
        "indisponivel (rede/rate-limit/binario) para task-reviewer security-reviewer"
        in capsys.readouterr().err
    )


def test_um_revisor_fora_e_cobertura_parcial_dita_e_o_achado_do_outro_vale(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agente_falso({"task-reviewer": ACHADO, "security-reviewer": None})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    assert not revisao.portao(repositorio, ganchos, [], None, "T002", "")
    erro = capsys.readouterr().err
    assert "indisponivel para security-reviewer — cobertura parcial" in erro
    assert "por task-reviewer — turno retido" in erro


def test_o_revisor_recebe_o_diff_preparado_o_bloco_e_os_precedentes(
    agente_falso: AgenteFalso, repositorio: Path, tmp_path: Path
) -> None:
    diretorio = agente_falso({"task-reviewer": LIMPO})
    precedentes = tmp_path / "precedentes.md"
    precedentes.write_text("- decisao consciente\n", encoding="utf-8")
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    revisao.portao(
        repositorio, ganchos, ["task-reviewer"], precedentes, "T002", "o bloco da T002"
    )

    prompt = (diretorio / "task-reviewer.prompt").read_text(encoding="utf-8")
    assert "o bloco da T002" in prompt
    assert "- decisao consciente" in prompt
    assert "+um" in prompt


def test_sem_o_binario_o_revisor_esta_indisponivel(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    vazio = tmp_path / "vazio"
    vazio.mkdir()
    bash = Path(revisao.casca.interpretador()).parent
    monkeypatch.setenv("PATH", f"{vazio}{os.pathsep}{bash}")
    assert revisao.invoca("task-reviewer", "prompt") is None
