"""A auditoria de seguranca, com o `claude` e o `gitleaks` falsos."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path

import auditoria
import dubles_do_agente
import pytest
import revisao
import segredo
from auditoria import Registro
from dubles_do_agente import NO_LIMITE
from perfil import CONSOLIDADOR_DA_AUDITORIA, EIXOS_DA_AUDITORIA, Perfil
from revisao import Desfecho

LIMPO = "Eixo — nada a sinalizar"
ACHADO = (
    "Eixo — 1 finding(s) ≥0.8\n\n"
    "# Finding 1: TRAVESSIA DE CAMINHO: `src/arquivos.py:12`\n* Severidade: HIGH"
)
CONSOLIDADO = (
    "# Auditoria de segurança — escopo acumulado\n\n"
    "# Finding 1: TRAVESSIA DE CAMINHO: `src/arquivos.py:12`\n* Eixo(s): dois"
)
AGORA = datetime(2026, 11, 30, 18, 0, 0)
AUTHZ, ENTRADA, SEGREDOS = EIXOS_DA_AUDITORIA


def _git(raiz: Path, *argumentos: str) -> str:
    resultado = subprocess.run(
        [
            "git",
            "-C",
            str(raiz),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            *argumentos,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return resultado.stdout.strip()


def _commita(raiz: Path, arquivo: str, texto: str) -> str:
    caminho = raiz / arquivo
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    _git(raiz, "add", arquivo)
    _git(raiz, "commit", "-q", "-m", f"muda {arquivo}")
    return _git(raiz, "rev-parse", "HEAD")


@pytest.fixture
def repositorio(tmp_path: Path) -> Path:
    """Um repositorio com um commit e as definicoes de agente da auditoria instaladas."""
    raiz = tmp_path / "repo"
    raiz.mkdir()
    _git(raiz, "init", "-q")
    agentes = raiz / revisao.DEFINICOES
    agentes.mkdir(parents=True)
    for nome in (*EIXOS_DA_AUDITORIA, CONSOLIDADOR_DA_AUDITORIA):
        (agentes / f"{nome}.md").write_text(
            f"---\nname: {nome}\n---\n", encoding="utf-8"
        )
    _commita(raiz, "src/app.py", "print('ola')\n")
    return raiz


@pytest.fixture
def gitleaks(repositorio: Path) -> Path:
    """Um `gitleaks` falso na instalacao, que grava o relatorio que o teste deixar."""
    diretorio = repositorio / segredo.DA_INSTALACAO
    diretorio.mkdir(parents=True)
    (diretorio / "resposta.json").write_text("[]", encoding="utf-8")
    script = (
        "#!/usr/bin/env bash\n"
        'aqui="$(cd "$(dirname "$0")" && pwd)"\n'
        'printf \'%s\\n\' "$@" > "$aqui/gitleaks.args"\n'
        "while [ $# -gt 0 ]; do\n"
        '  if [ "$1" = --report-path ]; then shift; cat "$aqui/resposta.json" > "$1"; fi\n'
        "  shift\n"
        "done\n"
        "exit 0\n"
    )
    binario = diretorio / "gitleaks"
    binario.write_text(script, encoding="utf-8", newline="\n")
    binario.chmod(0o755)
    return diretorio


@pytest.fixture
def agente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dubles_do_agente.Instalador:
    def instala(respostas: dict[str, str | None]) -> Path:
        return dubles_do_agente.instala(tmp_path / "bin", respostas, monkeypatch)

    return instala


def _todos(resposta: str | None, **outros: str | None) -> dict[str, str | None]:
    respostas: dict[str, str | None] = dict.fromkeys(EIXOS_DA_AUDITORIA, resposta)
    respostas[CONSOLIDADOR_DA_AUDITORIA] = CONSOLIDADO
    respostas.update({nome.replace("_", "-"): valor for nome, valor in outros.items()})
    return respostas


def _registro(raiz: Path) -> Registro:
    return Registro.le(raiz / auditoria.DIRETORIO / auditoria.REGISTRO)


def _prompt(bin_: Path, agente: str) -> str:
    return (bin_ / f"{agente}.prompt").read_text(encoding="utf-8")


@pytest.mark.usefixtures("gitleaks")
def test_sem_base_a_primeira_auditoria_le_o_repositorio_inteiro(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    bin_ = agente(_todos(LIMPO))

    feita = auditoria.audita(repositorio, Perfil(), agora=AGORA)

    assert feita.desfecho is Desfecho.SEGUE
    assert feita.escopo is not None and feita.escopo.modo == "repositorio"
    assert "primeira auditoria" in feita.relatorio
    assert "nada a sinalizar ≥0.8 nos três eixos" in feita.relatorio
    assert feita.arquivo == repositorio / auditoria.DIRETORIO / "20261130-180000.md"
    assert "=== ESCOPO DA AUDITORIA ===\nrepositorio\n" in _prompt(bin_, AUTHZ)
    cabeca = _git(repositorio, "rev-parse", "HEAD")
    assert _registro(repositorio).base == cabeca
    assert _registro(repositorio).ultima["desfecho"] == "segue"
    # Sem finding, o consolidador nao e chamado: nao ha o que juntar.
    assert not (bin_ / f"{CONSOLIDADOR_DA_AUDITORIA}.prompt").exists()


def test_o_acumulado_parte_da_ultima_auditoria_limpa(
    agente: dubles_do_agente.Instalador, repositorio: Path, gitleaks: Path
) -> None:
    bin_ = agente(_todos(LIMPO))
    auditoria.audita(repositorio, Perfil())
    base = _git(repositorio, "rev-parse", "HEAD")
    _commita(repositorio, "src/rota.py", "nome = pedido.args['arquivo']\n")
    cabeca = _commita(repositorio, "src/arquivos.py", "open(nome)\n")

    feita = auditoria.audita(repositorio, Perfil())

    assert feita.escopo is not None
    assert feita.escopo.descricao() == f"acumulado desde {base[:12]}"
    prompt = _prompt(bin_, ENTRADA)
    assert f"Commit base (ultima auditoria): {base}\n" in prompt
    assert f"Commit auditado: {cabeca}\n" in prompt
    assert "- src/arquivos.py\n- src/rota.py" in prompt
    assert "+open(nome)" in prompt
    # So o eixo de segredos recebe o resultado do gitleaks, e o gitleaks so ve o intervalo.
    assert "=== RESULTADO GITLEAKS ===\n[]" in _prompt(bin_, SEGREDOS)
    assert "RESULTADO GITLEAKS" not in prompt
    argumentos = (gitleaks / "gitleaks.args").read_text(encoding="utf-8").split()
    assert f"--log-opts={base}..{cabeca}" in argumentos
    assert "--redact" in argumentos
    assert _registro(repositorio).base == cabeca


@pytest.mark.usefixtures("gitleaks")
def test_sem_mudanca_desde_a_ultima_nao_chama_agente_nenhum(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    bin_ = agente(_todos(LIMPO))
    auditoria.audita(repositorio, Perfil())
    for prompt in bin_.glob("*.prompt"):
        prompt.unlink()

    feita = auditoria.audita(repositorio, Perfil())

    assert feita.nada_a_auditar
    assert feita.desfecho is Desfecho.SEGUE
    assert not list(bin_.glob("*.prompt"))


@pytest.mark.usefixtures("gitleaks")
def test_o_repositorio_inteiro_pedido_ignora_a_base(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    agente(_todos(LIMPO))
    auditoria.audita(repositorio, Perfil())

    feita = auditoria.audita(repositorio, Perfil(), pedido="repositorio")

    assert feita.escopo is not None and feita.escopo.modo == "repositorio"
    assert not feita.escopo.aviso


@pytest.mark.usefixtures("gitleaks")
def test_base_que_nao_e_ancestral_volta_ao_repositorio_inteiro(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    agente(_todos(LIMPO))
    registro = _registro(repositorio)
    registro.base = "0" * 40
    registro.salva()

    feita = auditoria.audita(repositorio, Perfil())

    assert feita.escopo is not None and feita.escopo.modo == "repositorio"
    assert "nao e ancestral" in feita.relatorio


@pytest.mark.usefixtures("gitleaks")
def test_achado_vai_ao_consolidador_e_a_base_nao_avanca(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    bin_ = agente(_todos(LIMPO, audit_input_flow=ACHADO))

    feita = auditoria.audita(repositorio, Perfil())

    assert feita.desfecho is Desfecho.FINDING
    assert feita.relatorio.startswith(CONSOLIDADO + "\n")
    assert "volta em toda auditoria até ser corrigido" in feita.relatorio
    consolidacao = _prompt(bin_, CONSOLIDADOR_DA_AUDITORIA)
    assert f"## Eixo: {ENTRADA}\n\n{ACHADO}" in consolidacao
    assert f"## Eixo: {AUTHZ}\n\n{LIMPO}" in consolidacao
    assert _registro(repositorio).base == ""
    assert _registro(repositorio).ultima["desfecho"] == "finding"
    assert _registro(repositorio).ultima["relatorio"].startswith(".claude/harness/")


@pytest.mark.usefixtures("gitleaks")
def test_sem_consolidador_os_relatorios_dos_eixos_vem_como_vieram(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    agente(_todos(LIMPO, audit_authz=ACHADO, audit_consolidator=None))

    feita = auditoria.audita(repositorio, Perfil())

    assert feita.desfecho is Desfecho.FINDING
    assert "Consolidacao indisponivel" in feita.relatorio
    assert f"## Eixo: {AUTHZ}\n\n{ACHADO}" in feita.relatorio


@pytest.mark.usefixtures("gitleaks")
def test_consolidacao_que_perde_o_achado_nao_vale(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    agente(_todos(LIMPO, audit_authz=ACHADO, audit_consolidator="nada a sinalizar"))

    feita = auditoria.audita(repositorio, Perfil())

    assert "veio sem finding" in feita.relatorio
    assert ACHADO in feita.relatorio


@pytest.mark.usefixtures("gitleaks")
def test_eixo_sem_veredito_nao_conta_como_auditoria_feita(
    agente: dubles_do_agente.Instalador,
    repositorio: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    agente(_todos(LIMPO, audit_secrets_iac=None))

    feita = auditoria.audita(repositorio, Perfil())
    auditoria.anuncia(feita)

    assert feita.desfecho is Desfecho.INDISPONIVEL
    assert feita.arquivo is None
    assert _registro(repositorio).base == ""
    erro = capsys.readouterr().err
    assert f"sem veredito de {SEGREDOS}" in erro
    assert "nao conta como feita" in erro


@pytest.mark.usefixtures("gitleaks")
def test_limite_de_uso_grava_o_evento_com_a_reabertura(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    agente(_todos(LIMPO, audit_authz=NO_LIMITE))

    feita = auditoria.audita(repositorio, Perfil())

    assert feita.desfecho is Desfecho.LIMITE
    evento = json.loads(
        (repositorio / auditoria.DIRETORIO / auditoria.LIMITE_DE_USO).read_text(
            encoding="utf-8"
        )
    )
    assert evento["rate_limit_info"]["resetsAt"] == dubles_do_agente.REABRE


def test_sem_gitleaks_o_laco_fica_sem_veredito_e_ninguem_e_chamado(
    agente: dubles_do_agente.Instalador,
    repositorio: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_ = agente(_todos(LIMPO))
    monkeypatch.setattr(segredo, "binario", lambda raiz: None)

    feita = auditoria.audita(repositorio, Perfil(), quem="laco")

    assert feita.desfecho is Desfecho.INDISPONIVEL
    assert "gitleaks" in feita.veredito.indisponiveis
    assert not list(bin_.glob("*.prompt"))


def test_sem_gitleaks_a_pessoa_recebe_o_aviso_no_topo(
    agente: dubles_do_agente.Instalador,
    repositorio: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_ = agente(_todos(LIMPO))
    monkeypatch.setattr(segredo, "binario", lambda raiz: None)

    feita = auditoria.audita(repositorio, Perfil(), quem="pessoa")

    assert feita.desfecho is Desfecho.SEGUE
    assert "⚠ gitleaks nao encontrado" in feita.relatorio
    assert "=== RESULTADO GITLEAKS ===\n__AUSENTE__" in _prompt(bin_, SEGREDOS)


def test_gitleaks_desligado_no_perfil_segue_com_aviso(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    agente(_todos(LIMPO))

    feita = auditoria.audita(repositorio, Perfil(gitleaks=False), quem="laco")

    assert feita.desfecho is Desfecho.SEGUE
    assert "PERFIL_GITLEAKS=0" in feita.relatorio


@pytest.mark.usefixtures("gitleaks")
def test_precedentes_e_modelo_vem_do_perfil(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    bin_ = agente(_todos(LIMPO))
    harness = repositorio / ".claude" / "harness"
    (harness / "precedentes.md").write_text("- porta 5432 aceita\n", encoding="utf-8")
    perfil = Perfil(
        arquivo=harness / "perfil.sh",
        precedentes="precedentes.md",
        modelo_auditoria="modelo-da-auditoria",
    )

    auditoria.audita(repositorio, perfil)

    for eixo in EIXOS_DA_AUDITORIA:
        assert "=== PRECEDENTES DO REPOSITÓRIO ===\n- porta 5432 aceita" in _prompt(
            bin_, eixo
        )
        argumentos = (bin_ / f"{eixo}.args").read_text(encoding="utf-8").split()
        assert argumentos[-2:] == ["--model", "modelo-da-auditoria"]


@pytest.mark.usefixtures("gitleaks")
def test_definicao_que_falta_e_dita_pelo_nome(
    agente: dubles_do_agente.Instalador, repositorio: Path
) -> None:
    bin_ = agente(_todos(LIMPO))
    (repositorio / revisao.DEFINICOES / f"{AUTHZ}.md").unlink()

    feita = auditoria.audita(repositorio, Perfil())

    assert feita.desfecho is Desfecho.INDISPONIVEL
    assert "reinstale o harness" in feita.veredito.indisponiveis[AUTHZ]
    assert not list(bin_.glob("*.prompt"))


@pytest.mark.usefixtures("gitleaks")
def test_pela_linha_de_comando_o_achado_sai_com_1_e_o_relatorio(
    agente: dubles_do_agente.Instalador,
    repositorio: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    agente(_todos(LIMPO, audit_authz=ACHADO))

    codigo = auditoria.main(["roda", "--raiz", str(repositorio)])

    assert codigo == 1
    saida = capsys.readouterr()
    assert saida.out.strip().endswith(".md")
    assert "finding(s) — relatorio em" in saida.err


def test_a_excecao_aponta_o_arquivo_que_vale_e_nao_a_copia_instalada(
    repositorio: Path,
) -> None:
    assert auditoria.onde_ficam_as_excecoes(repositorio) == (
        "o arquivo de precedentes do perfil"
    )
    (repositorio / ".claude" / "harness" / "perfil-local").mkdir(parents=True)
    assert auditoria.onde_ficam_as_excecoes(repositorio).startswith(
        ".claude/harness/perfil-local/precedentes.md (so nesta maquina"
    )
    (repositorio / ".loopproof").mkdir()
    assert auditoria.onde_ficam_as_excecoes(repositorio).startswith(
        ".loopproof/precedentes.md (versionado"
    )


@pytest.mark.usefixtures("gitleaks")
def test_sem_escopo_na_linha_de_comando_vale_o_do_perfil(
    agente: dubles_do_agente.Instalador,
    repositorio: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agente(_todos(LIMPO))
    auditoria.audita(repositorio, Perfil())
    _commita(repositorio, "src/novo.py", "x = 1\n")
    monkeypatch.setattr(
        auditoria, "_do_perfil", lambda raiz: Perfil(auditoria_escopo="repositorio")
    )

    assert auditoria.main(["roda", "--raiz", str(repositorio)]) == 0

    assert _registro(repositorio).ultima["escopo"] == "repositorio inteiro"
