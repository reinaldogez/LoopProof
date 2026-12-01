"""O portao de fim de turno, ramo a ramo, num repositorio Spec Kit descartavel.

O repositorio e o molde do fixture com o planejamento do perfil `speckit` por cima. O `dotnet`,
o `gitleaks` e o `claude` sao falsos, postos no comeco do caminho de busca: as etapas e a suite
respondem pelo que o teste pede, e nenhum teste chama modelo.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

import limite
import revisao
import segredo
import turno
from estado import BLOQUEADA, CONCLUIDA, EM_ANDAMENTO, Estado, caminho
from mensagem import Regras
from perfil import Perfil
from portao import (
    AMBIENTE,
    COMMIT_DO_PORTAO,
    LIBERA,
    MARCADOR_DE_CODIGO,
    REENTRADAS,
    RETEM,
    caminho_nativo,
    canonico,
    classifica_falha,
    projetos_afetados,
    roda_portao,
    suites_a_rodar,
)

RAIZ_DO_PROJETO = Path(__file__).resolve().parents[2]
MOLDE = RAIZ_DO_PROJETO / "fixture" / "molde"
CONSUMIDOR = RAIZ_DO_PROJETO / "fixture" / "consumidor" / "speckit"
FEATURE = "001-calculadora"
TAREFA = "T002"
OUTRA = "T003"
SESSAO = "sessao-do-teste"
CALCULADORA = "src/Prova.Nucleo/Calculadora.cs"
SUITE_UNIT = "tests/Prova.Tests.Unit/Prova.Tests.Unit.csproj"
SUITE_API = "tests/Prova.Tests.Api/Prova.Tests.Api.csproj"

DOTNET_FALSO = """\
#!/usr/bin/env bash
aqui="$(cd "$(dirname "$0")" && pwd)"
printf '%s\\n' "$*" >> "$aqui/dotnet.chamadas"
if [ "$1" = "test" ] && [ -f "$aqui/teste.vermelho" ]; then
  cat "$aqui/teste.vermelho"
  exit 1
fi
echo "Passed!"
"""

GITLEAKS_FALSO = """\
#!/usr/bin/env bash
aqui="$(cd "$(dirname "$0")" && pwd)"
codigo="$(cat "$aqui/gitleaks.codigo" 2>/dev/null || echo 0)"
echo "gitleaks falso: saida $codigo"
exit "$codigo"
"""

# O revisor falso responde no fluxo de eventos, como o de verdade: sem resposta plantada, uma
# revisao limpa; `claude.indisponivel` o derruba e `claude.limite` traz o fluxo do limite de uso.
CLAUDE_FALSO = """\
#!/usr/bin/env bash
aqui="$(cd "$(dirname "$0")" && pwd)"
cat > /dev/null
[ -f "$aqui/claude.indisponivel" ] && exit 1
if [ -f "$aqui/claude.limite" ]; then cat "$aqui/claude.limite"; exit 1; fi
if [ -f "$aqui/claude.resposta" ]; then cat "$aqui/claude.resposta"; exit 0; fi
echo '{"type":"result","is_error":false,"terminal_reason":"completed","result":"Nenhum finding."}'
"""


def fluxo_do_revisor(relatorio: str) -> str:
    fim = {"type": "result", "is_error": False, "terminal_reason": "completed"}
    return json.dumps({**fim, "result": relatorio}) + "\n"


def fluxo_do_limite(reabre: int) -> str:
    info = {"status": "rejected", "resetsAt": reabre, "rateLimitType": "five_hour"}
    limite = {"type": "rate_limit_event", "rate_limit_info": info}
    fim = {"type": "result", "is_error": True, "terminal_reason": "api_error"}
    return json.dumps(limite) + "\n" + json.dumps(fim) + "\n"


def _git(raiz: Path, *argumentos: str) -> str:
    return subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _script(caminho: Path, texto: str) -> None:
    caminho.write_text(texto, encoding="utf-8", newline="\n")
    caminho.chmod(0o755)


@dataclass
class Cenario:
    raiz: Path
    ganchos: Path
    bin: Path

    @property
    def fila(self) -> Path:
        return self.raiz / "specs" / FEATURE / "tasks.md"

    def estado(self) -> Estado:
        return Estado.carrega(caminho(self.raiz, FEATURE))

    def perfil(self, **campos: object) -> Perfil:
        base = Perfil(
            arquivo=self.ganchos.parent / "perfil.sh",
            nome="teste",
            alvo="Prova.slnx",
            suites_modo="referencia",
            gitleaks=False,
            portao=("true",),
            suites=(SUITE_UNIT, SUITE_API),
            manual=(f"{FEATURE}/T007",),
            ignoravel=(
                "bin",
                "bin/*",
                "*/bin",
                "*/bin/*",
                "obj",
                "obj/*",
                "*/obj",
                "*/obj/*",
            ),
        )
        return replace(base, **campos)

    def turno(self, tarefa: str = TAREFA, editado: str | None = CALCULADORA) -> None:
        turno.grava(self.ganchos / turno.NOME, tarefa, SESSAO)
        Estado.carrega(caminho(self.raiz, FEATURE)).grava(tarefa, estado=EM_ANDAMENTO)
        if editado is not None:
            (self.ganchos / MARCADOR_DE_CODIGO).write_text(
                f"{(self.raiz / editado).as_posix()}\n", encoding="utf-8"
            )

    def acrescenta(self, texto: str = "public static class Nova { }\n") -> None:
        with (self.raiz / CALCULADORA).open("a", encoding="utf-8") as arquivo:
            arquivo.write(texto)

    def marca(self, tarefa: str = TAREFA) -> None:
        texto = self.fila.read_text(encoding="utf-8")
        # O fim de linha fica o do arquivo: trocar o `\n` pelo do Windows mudaria todas as
        # linhas do diff, e nao so a da tarefa, como o implement faz.
        self.fila.write_text(
            texto.replace(f"- [ ] {tarefa} ", f"- [X] {tarefa} ", 1),
            encoding="utf-8",
            newline="\n",
        )

    def teste_vermelho(self, saida: str) -> None:
        (self.bin / "teste.vermelho").write_text(saida, encoding="utf-8")

    def chamadas_do_dotnet(self) -> list[str]:
        arquivo = self.bin / "dotnet.chamadas"
        return (
            arquivo.read_text(encoding="utf-8").splitlines() if arquivo.exists() else []
        )

    def head(self) -> str:
        return _git(self.raiz, "rev-parse", "HEAD").strip()


@pytest.fixture
def cenario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Cenario:
    raiz = tmp_path / "repo"
    shutil.copytree(MOLDE, raiz, ignore=shutil.ignore_patterns("bin", "obj"))
    shutil.copytree(CONSUMIDOR, raiz, dirs_exist_ok=True)
    (raiz / ".specify" / "feature.json").write_text(
        json.dumps({"feature_directory": f"specs/{FEATURE}"}), encoding="utf-8"
    )
    _git(raiz, "init", "-q")
    _git(raiz, "config", "user.email", "teste@local")
    _git(raiz, "config", "user.name", "teste")
    _git(raiz, "config", "core.autocrlf", "false")
    (raiz / ".git" / "info" / "exclude").write_text(
        ".claude/harness/\n.claude/agents/\n.specify/feature.json\n", encoding="utf-8"
    )
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "inicial")
    ganchos = raiz / ".claude" / "harness" / "hooks"
    ganchos.mkdir(parents=True)
    # Os revisores do perfil tem definicao instalada, como a instalacao deixa.
    agentes = raiz / ".claude" / "agents"
    agentes.mkdir(parents=True)
    for revisor in ("task-reviewer", "security-reviewer"):
        (agentes / f"{revisor}.md").write_text(
            f"---\nname: {revisor}\n---\n", encoding="utf-8"
        )

    falsos = tmp_path / "bin"
    falsos.mkdir()
    _script(falsos / "dotnet", DOTNET_FALSO)
    _script(falsos / "gitleaks", GITLEAKS_FALSO)
    _script(falsos / "claude", CLAUDE_FALSO)
    monkeypatch.setenv("PATH", f"{falsos}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("RALPH_IN_REVIEW", raising=False)
    monkeypatch.delenv("RALPH_SEM_PORTAO", raising=False)
    monkeypatch.delenv("SPECIFY_FEATURE_DIRECTORY", raising=False)
    monkeypatch.chdir(raiz)
    return Cenario(raiz=raiz, ganchos=ganchos, bin=falsos)


def _roda(
    cenario: Cenario,
    perfil: Perfil | None = None,
    sessao: str = SESSAO,
    reentrada: bool = False,
    ambiente: dict[str, str] | None = None,
) -> int:
    entrada = json.dumps({"session_id": sessao, "stop_hook_active": reentrada})
    return roda_portao(
        cenario.ganchos,
        perfil or cenario.perfil(),
        entrada,
        dict(os.environ) if ambiente is None else ambiente,
    )


# ---- classificacao e selecao, sem repositorio ------------------------------------------


def test_erro_de_compilacao_ao_lado_de_falha_de_rede_continua_sendo_codigo() -> None:
    saida = "error NU1301: falha de rede\nCalculadora.cs(3,1): error CS1002: ; esperado"
    assert classifica_falha(saida) == "code"


def test_falha_de_restore_e_de_contentor_sao_ambiente() -> None:
    assert classifica_falha("error NU1301: Unable to load the service index") == "infra"
    assert (
        classifica_falha("Cannot connect to the Docker daemon at unix:///x") == "infra"
    )


def test_banner_de_teste_vermelho_sem_assercao_nao_vira_codigo_por_si() -> None:
    assert classifica_falha("Failed!  - Failed: 1\nNo such host is known") == "infra"


def test_caminho_do_git_bash_e_do_windows_sao_o_mesmo_projeto(tmp_path: Path) -> None:
    if os.name != "nt":
        pytest.skip("o caminho /c/... so existe no Git Bash")
    nativo = canonico(tmp_path / "a.csproj")
    unidade = nativo.drive[0].lower()
    resto = nativo.as_posix()[2:]
    assert canonico(f"/{unidade}{resto}") == nativo
    assert caminho_nativo(f"/{unidade}{resto}").startswith(nativo.drive.upper())


def test_projetos_afetados_ancoram_o_caminho_relativo_na_raiz(cenario: Cenario) -> None:
    afetados, desconhecido = projetos_afetados(cenario.raiz, [CALCULADORA])
    assert not desconhecido
    assert afetados == [canonico(cenario.raiz / "src/Prova.Nucleo/Prova.Nucleo.csproj")]


def test_caminho_que_nao_resolve_para_projeto_deixa_o_escopo_desconhecido(
    cenario: Cenario,
) -> None:
    _, desconhecido = projetos_afetados(cenario.raiz, ["README-que-nao-existe.md"])
    assert desconhecido


def test_suite_e_selecionada_pelo_fecho_transitivo_de_referencias(
    cenario: Cenario,
) -> None:
    unit = canonico(cenario.raiz / SUITE_UNIT)
    api = canonico(cenario.raiz / SUITE_API)
    nucleo = canonico(cenario.raiz / "src/Prova.Nucleo/Prova.Nucleo.csproj")
    entrada = canonico(cenario.raiz / "src/Prova.Api/Prova.Api.csproj")

    assert suites_a_rodar([unit, api], [entrada], False, "referencia") == ([api], False)
    assert suites_a_rodar([unit, api], [nucleo], False, "referencia") == (
        [unit, api],
        False,
    )
    assert suites_a_rodar([unit, api], [nucleo], True, "referencia") == (
        [unit, api],
        False,
    )


# ---- guardas ---------------------------------------------------------------------------


def test_sem_marcador_nenhum_o_portao_sai_em_silencio(cenario: Cenario) -> None:
    assert _roda(cenario) == LIBERA
    assert cenario.chamadas_do_dotnet() == []


def test_invocacao_aninhada_pela_revisao_libera_sem_tocar_nos_marcadores(
    cenario: Cenario,
) -> None:
    cenario.turno()
    ambiente = {**os.environ, "RALPH_IN_REVIEW": "1"}
    assert _roda(cenario, ambiente=ambiente) == LIBERA
    assert (cenario.ganchos / turno.NOME).exists()


def test_sessao_conversacional_declarada_libera_sem_portao(cenario: Cenario) -> None:
    cenario.turno()
    assert _roda(cenario, ambiente={**os.environ, "RALPH_SEM_PORTAO": "1"}) == LIBERA
    assert (cenario.ganchos / MARCADOR_DE_CODIGO).exists()


def test_marcador_de_outra_sessao_libera_avisa_e_nao_apaga_nada(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno()
    cenario.acrescenta()
    assert _roda(cenario, sessao="outra-sessao") == LIBERA
    erro = capsys.readouterr().err
    assert f"o marcador de turno e da sessao {SESSAO}" in erro
    assert (cenario.ganchos / turno.NOME).exists()
    assert (cenario.ganchos / MARCADOR_DE_CODIGO).exists()
    assert cenario.chamadas_do_dotnet() == []


def test_marcador_sem_dono_e_reivindicado(cenario: Cenario) -> None:
    cenario.turno()
    turno.grava(cenario.ganchos / turno.NOME, TAREFA, "")
    cenario.acrescenta()
    assert _roda(cenario, sessao="qualquer") == RETEM
    assert cenario.chamadas_do_dotnet()


def test_segunda_parada_do_turno_reverifica_em_vez_de_liberar(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno()
    cenario.acrescenta()
    perfil = cenario.perfil(portao=("echo 'error CS1002: ; esperado'; exit 1",))
    assert _roda(cenario, perfil, reentrada=True) == RETEM
    erro = capsys.readouterr().err
    assert "segunda parada do turno — reverificando o portao (1)" in erro
    assert "error CS1002" in erro
    assert cenario.estado().tentativas_de(TAREFA) == 1


def test_teto_de_reverificacoes_libera_sem_commit(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    (cenario.ganchos / REENTRADAS).write_text("6", encoding="utf-8")
    antes = cenario.head()
    assert _roda(cenario, reentrada=True) == LIBERA
    assert cenario.head() == antes
    assert not (cenario.ganchos / turno.NOME).exists()


def test_primeira_parada_zera_o_orcamento_de_reverificacao_herdado(
    cenario: Cenario,
) -> None:
    cenario.turno()
    cenario.acrescenta()
    (cenario.ganchos / REENTRADAS).write_text("6", encoding="utf-8")
    _roda(cenario)
    assert not (cenario.ganchos / REENTRADAS).exists()


# ---- etapas e testes -------------------------------------------------------------------


def test_verde_com_a_tarefa_sem_o_x_retem_sem_contar_tentativa(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno()
    cenario.acrescenta()
    assert _roda(cenario) == RETEM
    assert f"{TAREFA} continua sem o [X]" in capsys.readouterr().err
    assert cenario.estado().tentativas_de(TAREFA) == 0


def test_parar_de_novo_sem_o_x_depois_do_lembrete_conta_ate_bloquear(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno()
    cenario.acrescenta()
    assert _roda(cenario) == RETEM
    assert cenario.estado().tentativas_de(TAREFA) == 0
    assert _roda(cenario, reentrada=True) == RETEM
    assert "ja foi lembrado do [X]" in capsys.readouterr().err
    assert cenario.estado().tentativas_de(TAREFA) == 1
    assert _roda(cenario, reentrada=True) == RETEM
    assert _roda(cenario, reentrada=True) == LIBERA
    assert cenario.estado().estado_de(TAREFA) == BLOQUEADA
    assert "sem o [X] depois do lembrete" in cenario.estado().bloqueio_de(TAREFA)


def test_recusa_que_so_deixa_nota_na_fila_bloqueia_em_vez_de_esgotar_o_turno(
    cenario: Cenario,
) -> None:
    cenario.turno(editado=None)
    texto = cenario.fila.read_text(encoding="utf-8")
    linha = next(x for x in texto.splitlines() if x.startswith(f"- [ ] {TAREFA} "))
    nota = f"{linha}\n  - Nota: nao implementada, falta decisao humana."
    cenario.fila.write_text(texto.replace(linha, nota), encoding="utf-8")
    assert _roda(cenario) == RETEM
    for _ in range(2):
        assert _roda(cenario, reentrada=True) == RETEM
    assert _roda(cenario, reentrada=True) == LIBERA
    assert cenario.estado().estado_de(TAREFA) == BLOQUEADA


def test_turno_novo_nao_herda_o_lembrete_do_anterior(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    assert _roda(cenario) == RETEM
    assert _roda(cenario) == RETEM
    assert cenario.estado().tentativas_de(TAREFA) == 0


def test_build_vermelho_conta_tentativa_fora_da_fila(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    fila_antes = cenario.fila.read_text(encoding="utf-8")
    perfil = cenario.perfil(
        portao=("echo 'x.cs(1,1): error CS1002: ; esperado'; exit 1",)
    )
    assert _roda(cenario, perfil) == RETEM
    assert cenario.estado().tentativas_de(TAREFA) == 1
    assert cenario.fila.read_text(encoding="utf-8") == fila_antes


def test_etapas_param_na_primeira_vermelha(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    marca = cenario.bin / "segunda.rodou"
    perfil = cenario.perfil(portao=("exit 1", f"touch '{marca.as_posix()}'"))
    _roda(cenario, perfil)
    assert not marca.exists()


def test_etapa_recebe_o_alvo_e_as_variaveis_do_perfil(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    registro = cenario.bin / "etapa.txt"
    perfil = cenario.perfil(
        portao=(f'printf "%s %s" {{alvo}} "$PROVA_X" > "{registro.as_posix()}"',),
        env=("PROVA_X=ligado",),
    )
    _roda(cenario, perfil)
    alvo, variavel = registro.read_text(encoding="utf-8").rsplit(" ", 1)
    assert canonico(alvo) == canonico(cenario.raiz / "Prova.slnx")
    assert variavel == "ligado"


def test_teste_vermelho_pre_existente_reprova_e_conta(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    cenario.teste_vermelho("[xUnit.net] DeveSomar [FAIL]\nAssert.Equal() Failure")
    assert _roda(cenario) == RETEM
    assert cenario.estado().tentativas_de(TAREFA) == 1


def test_tres_reprovacoes_bloqueiam_a_tarefa_com_o_resumo(cenario: Cenario) -> None:
    perfil = cenario.perfil(portao=("echo 'x.cs(1,1): error CS0117: falta'; exit 1",))
    for codigo in (RETEM, RETEM, LIBERA):
        cenario.turno()
        cenario.acrescenta()
        assert _roda(cenario, perfil) == codigo
    estado = cenario.estado()
    assert estado.estado_de(TAREFA) == BLOQUEADA
    assert "error CS0117" in estado.bloqueio_de(TAREFA)
    assert "- [ ] T002 " in cenario.fila.read_text(encoding="utf-8")


def test_falha_de_ambiente_libera_com_1_larga_o_codigo_e_guarda_o_turno(
    cenario: Cenario,
) -> None:
    cenario.turno()
    cenario.acrescenta()
    perfil = cenario.perfil(portao=("echo 'error NU1301: sem rede'; exit 1",))
    assert _roda(cenario, perfil) == AMBIENTE
    assert not (cenario.ganchos / MARCADOR_DE_CODIGO).exists()
    assert (cenario.ganchos / turno.NOME).exists()
    assert cenario.estado().tentativas_de(TAREFA) == 0


def test_perfil_sem_suite_declarada_falha_em_vez_de_seguir(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno()
    cenario.acrescenta()
    assert _roda(cenario, cenario.perfil(suites=())) == AMBIENTE
    assert "nao declara nenhuma suite" in capsys.readouterr().err


def test_suite_declarada_que_nao_existe_falha(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    perfil = cenario.perfil(suites=("tests/Nao.Existe/Nao.Existe.csproj",))
    assert _roda(cenario, perfil) == AMBIENTE


def test_perfil_que_declara_nenhuma_suite_segue_sem_teste(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    perfil = cenario.perfil(suites=(), suites_modo="nenhuma")
    assert _roda(cenario, perfil) == LIBERA
    assert not any(c.startswith("test") for c in cenario.chamadas_do_dotnet())


def test_editar_o_projeto_de_entrada_roda_so_a_suite_que_o_alcanca(
    cenario: Cenario,
) -> None:
    cenario.turno(editado="src/Prova.Api/Servico.cs")
    with (cenario.raiz / "src/Prova.Api/Servico.cs").open("a", encoding="utf-8") as f:
        f.write("// acrescimo\n")
    _roda(cenario)
    suites = [c for c in cenario.chamadas_do_dotnet() if c.startswith("test")]
    assert len(suites) == 1
    assert suites[0].endswith("Prova.Tests.Api.csproj")


def test_turno_sem_nada_a_preparar_conta_tentativa_sem_rodar_etapa(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno(editado=None)
    assert _roda(cenario) == RETEM
    erro = capsys.readouterr().err
    assert "sem marcador de codigo, sem alteracao preparavel" in erro
    assert "build-gate: portao —" not in erro
    assert cenario.estado().tentativas_de(TAREFA) == 1


def test_saida_de_compilacao_nao_conta_como_alteracao_preparavel(
    cenario: Cenario,
) -> None:
    cenario.turno(editado=None)
    (cenario.raiz / "src/Prova.Nucleo/bin").mkdir()
    (cenario.raiz / "src/Prova.Nucleo/bin/x.dll").write_text("x", encoding="utf-8")
    assert _roda(cenario) == RETEM
    assert cenario.estado().tentativas_de(TAREFA) == 1


def test_sem_solution_o_harness_vive_antes_do_scaffold(cenario: Cenario) -> None:
    for alvo in cenario.raiz.rglob("*"):
        if alvo.suffix in (".slnx", ".sln", ".csproj"):
            alvo.unlink()
    _git(cenario.raiz, "add", "-A")
    _git(cenario.raiz, "commit", "-q", "-m", "sem projetos")
    cenario.turno()
    assert _roda(cenario, cenario.perfil(alvo="")) == LIBERA
    assert not (cenario.ganchos / MARCADOR_DE_CODIGO).exists()


# ---- fila, fechamento e commit ---------------------------------------------------------


def test_tarefa_marcada_e_limpa_vira_commit_com_o_x_dentro(
    cenario: Cenario,
) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()

    assert _roda(cenario) == LIBERA

    assert cenario.head() != antes
    alterados = _git(cenario.raiz, "diff", "--name-only", antes, "HEAD").split()
    assert CALCULADORA in alterados
    assert f"specs/{FEATURE}/tasks.md" in alterados
    mensagem = _git(cenario.raiz, "log", "-1", "--pretty=%s").strip()
    assert mensagem.startswith("Acrescentar `Calculadora.Metade`")
    marcador = (cenario.ganchos / COMMIT_DO_PORTAO).read_text(encoding="utf-8")
    assert marcador.strip() == cenario.head()
    assert cenario.estado().estado_de(TAREFA) == CONCLUIDA
    assert not (cenario.ganchos / turno.NOME).exists()


def test_o_commit_do_portao_segue_as_regras_de_mensagem_do_perfil(
    cenario: Cenario,
) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    regras = Regras(formato="conventional", com_id=True, rodapes=("tarefa", "sessao"))

    assert _roda(cenario, cenario.perfil(commit=regras)) == LIBERA

    assert (
        _git(cenario.raiz, "log", "-1", "--pretty=%s")
        .strip()
        .startswith(f"feat: {TAREFA} Acrescentar `Calculadora.Metade`")
    )
    corpo = _git(cenario.raiz, "log", "-1", "--pretty=%b").strip()
    assert corpo == f"Tarefa: {TAREFA}\nSessao: {SESSAO}"


def test_o_commit_do_portao_sai_com_a_identidade_do_laco_e_sem_assinar(
    cenario: Cenario,
) -> None:
    _git(cenario.raiz, "config", "commit.gpgsign", "true")
    _git(cenario.raiz, "config", "gpg.program", "false")
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    regras = Regras(
        autor_nome="Laco do harness", autor_email="laco@local", assinatura="nunca"
    )

    assert _roda(cenario, cenario.perfil(commit=regras)) == LIBERA

    autor = _git(cenario.raiz, "log", "-1", "--pretty=%an <%ae>|%cn <%ce>").strip()
    assert autor == "Laco do harness <laco@local>|Laco do harness <laco@local>"


def test_o_commit_do_portao_sai_assinado_com_a_chave_de_quem_roda(
    cenario: Cenario, assinatura_ssh: Callable[[Path], None]
) -> None:
    assinatura_ssh(cenario.raiz)
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()

    assert _roda(cenario, cenario.perfil()) == LIBERA

    conferido = subprocess.run(
        ["git", "-C", str(cenario.raiz), "verify-commit", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert conferido.returncode == 0, conferido.stderr
    assert _git(cenario.raiz, "log", "-1", "--pretty=%G?").strip() == "G"


def test_commit_acima_do_tamanho_maximo_retem_e_conta_tentativa(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno()
    cenario.acrescenta("public static class A { }\npublic static class B { }\n")
    cenario.marca()
    antes = cenario.head()

    assert _roda(cenario, cenario.perfil(commit_max_linhas=2)) == RETEM

    erro = capsys.readouterr().err
    assert "passa do tamanho maximo do perfil" in erro
    assert "linhas (teto 2)" in erro
    assert cenario.head() == antes
    assert cenario.estado().tentativas_de(TAREFA) == 1
    assert f"- [ ] {TAREFA} " in cenario.fila.read_text(encoding="utf-8")


def test_commit_dentro_do_tamanho_maximo_segue(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    perfil = cenario.perfil(commit_max_arquivos=2, commit_max_linhas=10)
    assert _roda(cenario, perfil) == LIBERA


def test_x_em_outra_tarefa_recusa_o_turno(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    cenario.marca(OUTRA)
    antes = cenario.head()
    assert _roda(cenario) == RETEM
    assert cenario.head() == antes
    assert f"o tasks.md mudou fora da tarefa {TAREFA}" in capsys.readouterr().err
    assert cenario.estado().tentativas_de(TAREFA) == 1


def test_tasks_md_fora_do_template_retem(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.fila.write_text("# Plano\n\n- [ ] **1. Sem id.**\n", encoding="utf-8")
    assert _roda(cenario) == RETEM
    assert cenario.estado().tentativas_de(TAREFA) == 0


def test_tarefa_manual_deixa_o_portao_inerte(cenario: Cenario) -> None:
    cenario.turno(tarefa="T007")
    cenario.acrescenta()
    antes = cenario.head()
    assert _roda(cenario) == LIBERA
    assert cenario.head() == antes


def test_comentario_que_cita_procedencia_recusa_o_commit_e_devolve_a_linha(
    cenario: Cenario,
) -> None:
    cenario.turno()
    cenario.acrescenta(
        "// per FR-003, arredonda para zero\npublic static class V { }\n"
    )
    cenario.marca()
    (cenario.ganchos / revisao.PENDENTE).write_text("velho", encoding="utf-8")
    antes = cenario.head()

    assert _roda(cenario) == RETEM

    assert cenario.head() == antes
    assert "- [ ] T002 " in cenario.fila.read_text(encoding="utf-8")
    assert cenario.estado().tentativas_de(TAREFA) == 1
    assert not (cenario.ganchos / revisao.PENDENTE).exists()


def test_planejamento_versionado_entra_no_commit_da_tarefa(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    with (cenario.raiz / f"specs/{FEATURE}/plan.md").open("a", encoding="utf-8") as f:
        f.write("\nNota do turno.\n")
    antes = cenario.head()
    assert _roda(cenario) == LIBERA
    alterados = _git(cenario.raiz, "diff", "--name-only", antes, "HEAD").split()
    assert f"specs/{FEATURE}/plan.md" in alterados


def test_finding_de_revisao_recusa_o_commit_e_devolve_a_linha(cenario: Cenario) -> None:
    (cenario.bin / "claude.resposta").write_text(
        fluxo_do_revisor("# Finding 1: fora do escopo\n"), encoding="utf-8"
    )
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()
    assert _roda(cenario) == RETEM
    assert cenario.head() == antes
    assert "- [ ] T002 " in cenario.fila.read_text(encoding="utf-8")
    assert (cenario.ganchos / revisao.PENDENTE).exists()


def test_revisor_indisponivel_segura_o_commit_sem_contar_tentativa(
    cenario: Cenario, capfd: pytest.CaptureFixture[str]
) -> None:
    (cenario.bin / "claude.indisponivel").write_text("", encoding="utf-8")
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()
    assert _roda(cenario) == AMBIENTE
    assert cenario.head() == antes
    # O trabalho fica pronto para a proxima parada revisar de novo.
    assert "- [X] T002 " in cenario.fila.read_text(encoding="utf-8")
    assert cenario.estado().tentativas_de(TAREFA) == 0
    assert (cenario.ganchos / turno.NOME).exists()
    assert "INFRAESTRUTURA" in capfd.readouterr().err


def test_revisor_no_limite_de_uso_grava_a_reabertura_para_o_laco(
    cenario: Cenario,
) -> None:
    (cenario.bin / "claude.limite").write_text(
        fluxo_do_limite(1_900_000_000), encoding="utf-8"
    )
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()
    assert _roda(cenario) == AMBIENTE
    assert cenario.head() == antes
    assert cenario.estado().tentativas_de(TAREFA) == 0
    marcador = (cenario.ganchos / revisao.LIMITE_DE_USO).read_text(encoding="utf-8")
    assert limite.ultimo(marcador) == limite.Limite(
        "rejected", 1_900_000_000, "five_hour"
    )

    # Reaberto o limite, a parada seguinte da mesma sessao revisa e commita.
    (cenario.bin / "claude.limite").unlink()
    assert _roda(cenario) == LIBERA
    assert cenario.head() != antes
    assert not (cenario.ganchos / revisao.LIMITE_DE_USO).exists()


def test_commit_recusado_devolve_a_linha_e_conta_tentativa(cenario: Cenario) -> None:
    gancho = cenario.raiz / ".git" / "hooks" / "pre-commit"
    _script(gancho, "#!/usr/bin/env bash\necho 'pre-commit: recusado'\nexit 1\n")
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()
    assert _roda(cenario) == RETEM
    assert cenario.head() == antes
    assert "- [ ] T002 " in cenario.fila.read_text(encoding="utf-8")
    assert cenario.estado().tentativas_de(TAREFA) == 1


def test_o_commit_do_portao_recebe_as_variaveis_do_perfil(cenario: Cenario) -> None:
    gancho = cenario.raiz / ".git" / "hooks" / "pre-commit"
    _script(gancho, '#!/usr/bin/env bash\n[ "$PROVA_X" = "ligado" ]\n')
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()
    assert _roda(cenario, cenario.perfil(env=("PROVA_X=ligado",))) == LIBERA
    assert cenario.head() != antes


# ---- segredo ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("codigo", "cabecalho"),
    [(1, "# Segredo no indice — transitorio"), (2, "# gitleaks falhou")],
)
def test_segredo_achado_ou_ferramenta_quebrada_retem_e_devolve_a_linha(
    cenario: Cenario, codigo: int, cabecalho: str
) -> None:
    (cenario.bin / "gitleaks.codigo").write_text(str(codigo), encoding="utf-8")
    (cenario.ganchos / revisao.PENDENTE).write_text("velho", encoding="utf-8")
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()
    assert _roda(cenario, cenario.perfil(gitleaks=True)) == RETEM
    assert cenario.head() == antes
    pendente = (cenario.ganchos / segredo.PENDENTE).read_text(encoding="utf-8")
    assert pendente.startswith(cabecalho)
    assert "gitleaks falso" in pendente
    assert not (cenario.ganchos / revisao.PENDENTE).exists()


def test_indice_limpo_segue_para_o_commit(cenario: Cenario) -> None:
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    antes = cenario.head()
    assert _roda(cenario, cenario.perfil(gitleaks=True)) == LIBERA
    assert cenario.head() != antes
    assert not (cenario.ganchos / segredo.PENDENTE).exists()


def test_sem_o_binario_de_segredo_o_portao_retem(
    cenario: Cenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    (cenario.bin / "gitleaks").unlink()
    monkeypatch.setattr(segredo.casca, "existe", lambda binario: binario != "gitleaks")
    cenario.turno()
    cenario.acrescenta()
    cenario.marca()
    assert _roda(cenario, cenario.perfil(gitleaks=True)) == RETEM
    pendente = (cenario.ganchos / segredo.PENDENTE).read_text(encoding="utf-8")
    assert "verificacao nao executada" in pendente


def test_reprovacao_de_procedencia_chega_ao_teto_e_bloqueia(cenario: Cenario) -> None:
    for codigo in (RETEM, RETEM, LIBERA):
        cenario.turno()
        cenario.acrescenta("// conforme T002, metade arredonda para zero\n")
        cenario.marca()
        assert _roda(cenario) == codigo
    assert cenario.estado().estado_de(TAREFA) == BLOQUEADA
    assert "procedencia" in cenario.estado().bloqueio_de(TAREFA)


@pytest.mark.parametrize("perfil", ["speckit", "speckit-sem-testes"])
def test_a_fila_de_prova_confirma_o_verde_antes_de_qualquer_mudanca(
    perfil: str,
) -> None:
    """A tarefa que acrescenta codigo nao pode vir antes da que confirma o verde de partida: o
    portao roda as suites inteiras, e um vermelho que ja existia bloquearia a tarefa errada."""
    from tarefas import le_fila

    especificacoes = RAIZ_DO_PROJETO / "fixture" / "consumidor" / perfil / "specs"
    fila_do_fixture = min(especificacoes.glob("*/tasks.md"))
    primeira = le_fila(fila_do_fixture.read_text(encoding="utf-8")).tarefas[0]
    assert not primeira.caminhos
    assert "compila" in primeira.descricao


VERMELHO_DO_TRIPLICAR = """\
  Failed Prova.Tests.Unit.CalculadoraTests.DeveTriplicar [4 ms]
  Error Message:
   Assert.Equal() Failure: Values differ
Failed!  - Failed:     1, Passed:     2, Skipped:     0, Total:     3
"""


def _escreve_o_teste_do_triplicar(cenario: Cenario) -> None:
    testes = cenario.raiz / "tests/Prova.Tests.Unit/CalculadoraTests.cs"
    texto = testes.read_text(encoding="utf-8").rstrip().removesuffix("}")
    testes.write_text(
        texto
        + "\n    [Fact]\n"
        + "    public void DeveTriplicar() => Assert.Equal(9, Calculadora.Triplicar(3));\n"
        + "}\n",
        encoding="utf-8",
    )


def test_tarefa_de_teste_aceita_o_vermelho_dos_testes_que_acrescentou(
    cenario: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cenario.turno(tarefa=OUTRA, editado="tests/Prova.Tests.Unit/CalculadoraTests.cs")
    _escreve_o_teste_do_triplicar(cenario)
    cenario.marca(OUTRA)
    cenario.teste_vermelho(VERMELHO_DO_TRIPLICAR)
    antes = cenario.head()

    assert _roda(cenario) == LIBERA

    assert "vermelho esperado" in capsys.readouterr().err
    assert cenario.head() != antes
    assert cenario.estado().tentativas_de(OUTRA) == 0


def test_o_mesmo_vermelho_na_tarefa_de_implementacao_reprova(cenario: Cenario) -> None:
    cenario.turno()
    _escreve_o_teste_do_triplicar(cenario)
    cenario.marca()
    cenario.teste_vermelho(VERMELHO_DO_TRIPLICAR)
    assert _roda(cenario) == RETEM
    assert cenario.estado().tentativas_de(TAREFA) == 1
