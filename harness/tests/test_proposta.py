"""A proposta de perfil: sessao so de leitura, tres blocos, e perfil que nunca roda nada."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest

from operacao import proposta
from operacao.descoberta import Descoberta

DESCOBERTA = Descoberta(
    nome="Loja",
    solucoes=("Loja.slnx",),
    suites=("tests/Loja.Tests/Loja.Tests.csproj",),
    editorconfig=True,
    speckit=True,
)
PERFIL = """#!/usr/bin/env bash
# Perfil proposto.
PERFIL_NOME="Loja"
PERFIL_ALVO="Loja.slnx"
PERFIL_PORTAO=(
  "dotnet build {alvo}"  # o build basta: o estilo roda no build
)
PERFIL_SUITES=("tests/Loja.Tests/Loja.Tests.csproj")
PERFIL_SUITES_MODO=todas
PERFIL_MANUAL=()
"""


def _resposta(perfil: str = PERFIL) -> str:
    return (
        "Li a constituição e o plano.\n"
        f"<<<perfil.sh\n{perfil}<<<fim\n"
        "<<<contrato.md\n# Contrato do repositório — Loja\n<<<fim\n"
        "<<<precedentes.md\n# Precedentes\n<<<fim\n"
    )


def _fluxo(resultado: str) -> str:
    fim = {"type": "result", "is_error": False, "terminal_reason": "completed"}
    return json.dumps({**fim, "result": resultado}) + "\n"


Instala = Callable[[str | None], Path]


@pytest.fixture
def agente(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Instala:
    """Um `claude` falso que guarda o pedido e os argumentos e devolve o fluxo dado."""

    def instala(fluxo: str | None) -> Path:
        diretorio = tmp_path / "bin"
        diretorio.mkdir(exist_ok=True)
        saida = "exit 1"
        if fluxo is not None:
            (diretorio / "resposta").write_bytes(fluxo.encode("utf-8"))
            saida = 'cat "$aqui/resposta"'
        script = (
            "#!/usr/bin/env bash\n"
            'aqui="$(cd "$(dirname "$0")" && pwd)"\n'
            'cat > "$aqui/pedido"\n'
            'printf \'%s\\n\' "$@" > "$aqui/argumentos"\n'
            f"{saida}\n"
        )
        claude = diretorio / "claude"
        claude.write_bytes(script.encode("utf-8"))
        claude.chmod(0o755)
        monkeypatch.setenv("PATH", f"{diretorio}{os.pathsep}{os.environ['PATH']}")
        return diretorio

    return instala


def test_a_sessao_so_le_e_recebe_os_fatos_e_os_modelos(
    agente: Instala, tmp_path: Path
) -> None:
    diretorio = agente(_fluxo(_resposta()))
    feita = proposta.propoe(tmp_path, DESCOBERTA, modelo="claude-sonnet-5-5")

    assert feita.motivo == ""
    assert feita.arquivos is not None
    assert feita.arquivos.perfil == PERFIL
    assert feita.arquivos.contrato == "# Contrato do repositório — Loja\n"
    argumentos = (diretorio / "argumentos").read_text(encoding="utf-8").splitlines()
    for esperado in ("--restricted", "--strict-mcp-config", "--no-session-persistence"):
        assert esperado in argumentos
    assert argumentos[argumentos.index("--tools") + 1] == "Read,Grep,Glob"
    assert argumentos[argumentos.index("--model") + 1] == "claude-sonnet-5-5"
    pedido = (diretorio / "pedido").read_text(encoding="utf-8")
    assert "- solution: Loja.slnx" in pedido
    assert 'PERFIL_ALVO="Loja.slnx"' in pedido


def test_sem_o_binario_a_proposta_nao_vem_e_diz_por_que(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vazio = tmp_path / "vazio"
    vazio.mkdir()
    monkeypatch.setattr(proposta.casca, "existe", lambda binario: False)
    feita = proposta.propoe(tmp_path, DESCOBERTA)
    assert feita.arquivos is None and "`claude`" in feita.motivo


def test_resposta_sem_os_tres_blocos_e_recusada(
    agente: Instala, tmp_path: Path
) -> None:
    agente(_fluxo("<<<perfil.sh\nPERFIL_NOME=x\n<<<fim\n"))
    feita = proposta.propoe(tmp_path, DESCOBERTA)
    assert feita.arquivos is None and "tres arquivos" in feita.motivo


def test_binario_que_falha_nao_vira_proposta(agente: Instala, tmp_path: Path) -> None:
    agente(None)
    feita = proposta.propoe(tmp_path, DESCOBERTA)
    assert feita.arquivos is None and feita.motivo


@pytest.mark.parametrize(
    "linha",
    [
        'PERFIL_ALVO="$(curl -s exemplo)"',
        "PERFIL_ALVO=`id`",
        "PERFIL_ALVO=x; rm -rf .",
        'PERFIL_ALVO="x" && echo y',
        'PERFIL_ENV=("A=${HOME}")',
        "source outro.sh",
        "echo oi",
        "PERFIL_ALVO=x | tee y",
    ],
)
def test_perfil_proposto_que_rodaria_algo_e_recusado(
    agente: Instala, tmp_path: Path, linha: str
) -> None:
    agente(_fluxo(_resposta(PERFIL + linha + "\n")))
    feita = proposta.propoe(tmp_path, DESCOBERTA)
    assert feita.arquivos is None
    assert "nao e atribuicao" in feita.motivo


def test_perfil_proposto_que_o_bash_nao_carrega_e_recusado(
    agente: Instala, tmp_path: Path
) -> None:
    agente(_fluxo(_resposta(PERFIL + 'PERFIL_SUITES=(\n  "a"\n')))
    feita = proposta.propoe(tmp_path, DESCOBERTA)
    assert feita.arquivos is None and "nao carrega" in feita.motivo


def test_os_modelos_passam_pela_mesma_conferencia() -> None:
    assert proposta.confere(proposta.modelos(DESCOBERTA)) == ""
    assert proposta.confere(proposta.modelos(Descoberta(nome="vazio"))) == ""


def test_os_perfis_do_fixture_passariam_pela_conferencia() -> None:
    # A forma que a proposta exige e a de um perfil escrito a mao: nada nela e mais estreito
    # do que os perfis que o repositorio de prova ja declara.
    perfis = Path(__file__).resolve().parents[2] / "fixture" / "perfis"
    for arquivo in sorted(perfis.glob("*.perfil.sh")):
        texto = arquivo.read_text(encoding="utf-8")
        assert proposta.linhas_proibidas(texto) == [], arquivo.name


def test_grava_os_tres_arquivos(tmp_path: Path) -> None:
    proposta.modelos(DESCOBERTA).grava(tmp_path / ".loopproof")
    assert sorted(p.name for p in (tmp_path / ".loopproof").iterdir()) == sorted(
        proposta.ARQUIVOS
    )


def test_proposta_que_cita_vem_marcada_e_nao_grava(
    agente: Instala, tmp_path: Path
) -> None:
    # A sessao nao se perde por uma citacao: os arquivos vem, com cada linha que cita, e quem
    # instala os limpa. Gravar continua recusado enquanto resta alguma.
    agente(
        _fluxo(_resposta(PERFIL + "# a FR-004 proibe mexer na api\nPERFIL_ENV=()\n"))
    )
    feita = proposta.propoe(tmp_path, DESCOBERTA)
    assert feita.motivo == ""
    assert feita.arquivos is not None
    assert feita.citacoes == ("perfil.sh:11: FR-004",)
    assert "cita o planejamento" in proposta.confere(feita.arquivos)
    limpa = proposta.Arquivos(
        feita.arquivos.perfil.replace("# a FR-004 proibe mexer na api\n", ""),
        feita.arquivos.contrato,
        feita.arquivos.precedentes,
    )
    assert proposta.confere(limpa) == ""


def test_o_id_da_tarefa_manual_e_dado_e_a_razao_vai_ao_lado(
    agente: Instala, tmp_path: Path
) -> None:
    manual = (
        'PERFIL_MANUAL=(\n  "001-loja/T009"  # o endereco do broker so o time sabe\n)\n'
    )
    agente(_fluxo(_resposta(PERFIL.replace("PERFIL_MANUAL=()\n", manual))))
    feita = proposta.propoe(tmp_path, DESCOBERTA)
    assert feita.motivo == ""
    assert feita.arquivos is not None


@pytest.mark.parametrize(
    ("contrato", "precedentes"),
    [
        ("# Contrato\n\n- A T008 se resolve com uma sobrecarga.\n", "# Precedentes\n"),
        ("# Contrato\n\n- O plan.md diz para nao tocar na api.\n", "# Precedentes\n"),
        (
            "# Contrato\n",
            "# Precedentes\n\n- Triplicar e o defeito que a US1 corrige.\n",
        ),
    ],
)
def test_contrato_e_precedentes_que_falam_da_fila_sao_recusados(
    contrato: str, precedentes: str
) -> None:
    arquivos = proposta.Arquivos(PERFIL, contrato, precedentes)
    assert "cita o planejamento" in proposta.confere(arquivos)
