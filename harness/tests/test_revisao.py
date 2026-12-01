"""A segunda passada de revisao, com um agente falso no caminho de busca."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import dubles_do_agente
import limite
import revisao
from dubles_do_agente import NO_LIMITE, REABRE
from revisao import Desfecho

AgenteFalso = dubles_do_agente.Instalador


@pytest.fixture
def agente_falso(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AgenteFalso:
    """O `claude` falso de `dubles_do_agente`, num diretorio do teste."""

    def instala(respostas: dict[str, str | None]) -> Path:
        return dubles_do_agente.instala(tmp_path / "bin", respostas, monkeypatch)

    return instala


@pytest.fixture
def repositorio(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    raiz.mkdir()
    git = ["git", "-C", str(raiz)]
    subprocess.run([*git, "init", "-q"], check=True)
    (raiz / "a.txt").write_text("um\n", encoding="utf-8")
    subprocess.run([*git, "add", "a.txt"], check=True)
    agentes = raiz / revisao.DEFINICOES
    agentes.mkdir(parents=True)
    for revisor in ("task-reviewer", "security-reviewer"):
        (agentes / f"{revisor}.md").write_text(f"name: {revisor}\n", encoding="utf-8")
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

    desfecho = revisao.portao(repositorio, ganchos, [], None, "T002", "bloco")

    assert desfecho is Desfecho.SEGUE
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

    desfecho = revisao.portao(repositorio, ganchos, [], None, "T002", "bloco")

    assert desfecho is Desfecho.FINDING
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
    desfecho = revisao.portao(repositorio, ganchos, ["task-reviewer"], None, "T002", "")
    assert desfecho is Desfecho.FINDING


def test_revisor_indisponivel_nao_e_veredito_e_segura_o_commit(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agente_falso({"task-reviewer": None, "security-reviewer": None})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    desfecho = revisao.portao(repositorio, ganchos, [], None, "T002", "")

    assert desfecho is Desfecho.INDISPONIVEL
    assert not (ganchos / revisao.PENDENTE).exists()
    erro = capsys.readouterr().err
    assert (
        "indisponivel para task-reviewer — o binario saiu com 1 sem relatorio" in erro
    )
    assert "sem veredito de task-reviewer security-reviewer — o commit espera" in erro


def test_cobertura_parcial_sem_finding_segura_o_commit(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agente_falso({"task-reviewer": LIMPO, "security-reviewer": None})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    desfecho = revisao.portao(repositorio, ganchos, [], None, "T002", "")

    assert desfecho is Desfecho.INDISPONIVEL
    assert "sem veredito de security-reviewer" in capsys.readouterr().err


def test_um_revisor_fora_nao_apaga_o_achado_do_outro(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agente_falso({"task-reviewer": ACHADO, "security-reviewer": None})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    desfecho = revisao.portao(repositorio, ganchos, [], None, "T002", "")

    assert desfecho is Desfecho.FINDING
    erro = capsys.readouterr().err
    assert "indisponivel para security-reviewer" in erro
    assert "por task-reviewer — turno retido" in erro


def test_revisor_no_limite_de_uso_deixa_a_reabertura_para_o_laco(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agente_falso({"task-reviewer": LIMPO, "security-reviewer": NO_LIMITE})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    desfecho = revisao.portao(repositorio, ganchos, [], None, "T002", "")

    assert desfecho is Desfecho.LIMITE
    marcador = (ganchos / revisao.LIMITE_DE_USO).read_text(encoding="utf-8")
    assert limite.ultimo(marcador) == limite.Limite("rejected", REABRE, "seven_day")
    erro = capsys.readouterr().err
    assert "limite de uso do plano (seven_day), que reabre às" in erro

    agente_falso({"task-reviewer": LIMPO, "security-reviewer": LIMPO})
    assert revisao.portao(repositorio, ganchos, [], None, "T002", "") is Desfecho.SEGUE
    assert not (ganchos / revisao.LIMITE_DE_USO).exists()


def test_revisor_sem_definicao_instalada_e_dito_pelo_nome_e_ninguem_roda(
    agente_falso: AgenteFalso, repositorio: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    diretorio = agente_falso({"task-reviewer": LIMPO, "revisor-errado": LIMPO})
    ganchos = repositorio / "ganchos"
    ganchos.mkdir()

    desfecho = revisao.portao(
        repositorio, ganchos, ["task-reviewer", "revisor-errado"], None, "T002", ""
    )

    assert desfecho is Desfecho.INDISPONIVEL
    assert "nenhuma definicao instalada em .claude/agents/revisor-errado.md" in (
        capsys.readouterr().err
    )
    assert not (diretorio / "task-reviewer.prompt").exists()


@pytest.mark.parametrize(
    ("saida", "codigo", "motivo"),
    [
        ("", 1, "o binario saiu com 1 sem relatorio"),
        ("", revisao.SAIDA_DO_TETO, "passou do teto"),
        (
            '{"type":"result","is_error":true,"api_error_status":529,"result":"sobrecarga"}',
            1,
            "a sessao terminou com erro: 529 sobrecarga",
        ),
        ('{"type":"result","is_error":false,"result":"ok"}', 1, "terminou com erro"),
    ],
)
def test_resposta_sem_relatorio_diz_por_que(
    saida: str, codigo: int, motivo: str
) -> None:
    resposta = revisao.le_resposta(saida, codigo)
    assert resposta.relatorio is None
    assert motivo in resposta.motivo


def test_o_relatorio_e_o_texto_do_evento_de_fim() -> None:
    saida = (
        '{"type":"system","subtype":"init"}\n'
        '{"type":"result","is_error":false,"terminal_reason":"completed","result":"OK 7"}\n'
    )
    assert revisao.le_resposta(saida, 0) == revisao.Resposta(relatorio="OK 7")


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
