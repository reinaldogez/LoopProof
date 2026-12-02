"""A tela de operacao: a logica sem janela, e a aba de modelos com o Qt fora da tela."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import perfil
from estado import Estado, caminho
from operacao import (
    auditar,
    conversa,
    modelos,
    registros,
    regras_de_commit,
    rodada,
)
from operacao.instalacao import Instalacao, acha

if TYPE_CHECKING:
    from operacao.aba_instalar import AbaInstalar

RAIZ = Path(__file__).resolve().parents[2]
PERFIL_DO_FIXTURE = RAIZ / "fixture" / "perfis" / "speckit.perfil.sh"


@pytest.fixture
def instalacao(tmp_path: Path) -> Instalacao:
    harness = tmp_path / "consumidor" / ".claude" / "harness"
    harness.mkdir(parents=True)
    texto = PERFIL_DO_FIXTURE.read_text(encoding="utf-8")
    (harness / "perfil.sh").write_text(texto, encoding="utf-8", newline="\n")
    return Instalacao(tmp_path / "consumidor")


def test_a_instalacao_e_achada_de_qualquer_ponto_dentro_do_repositorio(
    instalacao: Instalacao,
) -> None:
    dentro = instalacao.repositorio / "src" / "Prova.Nucleo"
    dentro.mkdir(parents=True)
    assert acha(dentro) == Instalacao(instalacao.repositorio.resolve())
    assert acha(instalacao.harness) == Instalacao(instalacao.repositorio.resolve())


def test_fora_de_um_repositorio_instalado_nao_ha_instalacao(tmp_path: Path) -> None:
    assert acha(tmp_path) is None


def test_as_ferramentas_mostram_o_modelo_do_perfil(instalacao: Instalacao) -> None:
    atuais = modelos.ferramentas(instalacao.perfil())
    assert [(f.variavel, f.modelo) for f in atuais] == [
        ("PERFIL_MODELO_LACO", "claude-opus-5-5"),
        ("PERFIL_MODELO_REVISOR_SEGURANCA", "claude-opus-5-5"),
        ("PERFIL_MODELO_REVISOR_TAREFA", "claude-sonnet-5-5"),
        ("PERFIL_MODELO_AUDITORIA", "claude-opus-5-5"),
    ]


def test_so_o_que_mudou_e_gravado(instalacao: Instalacao) -> None:
    atuais = modelos.ferramentas(instalacao.perfil())
    escolhidos = {
        "PERFIL_MODELO_LACO": "claude-opus-5-5",
        "PERFIL_MODELO_REVISOR_SEGURANCA": "  ",
        "PERFIL_MODELO_REVISOR_TAREFA": " claude-haiku-5-5 ",
    }
    assert modelos.mudancas(atuais, escolhidos) == {
        "PERFIL_MODELO_REVISOR_TAREFA": "claude-haiku-5-5"
    }


def test_gravar_pela_instalacao_muda_o_que_o_laco_vai_ler(
    instalacao: Instalacao,
) -> None:
    instalacao.grava({"PERFIL_MODELO_LACO": "claude-sonnet-5-5"})
    assert instalacao.perfil().modelo_laco == "claude-sonnet-5-5"
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert texto.startswith(PERFIL_DO_FIXTURE.read_text(encoding="utf-8").rstrip("\n"))
    assert perfil.escolhas(texto) == {"PERFIL_MODELO_LACO": "claude-sonnet-5-5"}


def test_a_aba_de_modelos_grava_a_escolha_no_perfil(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_modelos import AbaModelos

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaModelos(instalacao)
    assert aba.campos["PERFIL_MODELO_REVISOR_TAREFA"].currentText() == (
        "claude-sonnet-5-5"
    )
    aba.campos["PERFIL_MODELO_REVISOR_TAREFA"].setCurrentText("claude-haiku-5-5")
    aba.grava()
    assert instalacao.perfil().modelo_revisor_tarefa == "claude-haiku-5-5"
    assert "PERFIL_MODELO_REVISOR_TAREFA = claude-haiku-5-5" in aba.situacao.text()
    aba.grava()
    assert aba.situacao.text() == "Nada mudou."


# ---- rodar ------------------------------------------------------------------------------


def _feature(raiz: Path, nome: str) -> None:
    (raiz / "specs" / nome).mkdir(parents=True)
    (raiz / "specs" / nome / "tasks.md").write_text("# Tasks\n", encoding="utf-8")


def test_as_features_sao_as_que_tem_fila(instalacao: Instalacao) -> None:
    raiz = instalacao.repositorio
    _feature(raiz, "002-relatorio")
    _feature(raiz, "001-calculadora")
    (raiz / "specs" / "003-sem-fila").mkdir()
    assert rodada.features(raiz) == ["specs/001-calculadora", "specs/002-relatorio"]
    assert rodada.feature_apontada(raiz) == ""
    (raiz / ".specify").mkdir()
    (raiz / ".specify" / "feature.json").write_text(
        '{"feature_directory": "specs/002-relatorio"}', encoding="utf-8"
    )
    assert rodada.feature_apontada(raiz) == "specs/002-relatorio"


def test_o_pedido_passa_a_feature_pela_variavel_do_spec_kit(
    instalacao: Instalacao,
) -> None:
    pedido = rodada.Pedido("specs/002-relatorio", 3)
    assert pedido.ambiente() == {"SPECIFY_FEATURE_DIRECTORY": "specs/002-relatorio"}
    assert pedido.argumentos(instalacao) == [instalacao.laco.as_posix(), "3"]
    assert rodada.Pedido("").ambiente() == {}


def test_horario_espera_e_retomada_viram_opcoes_do_laco(instalacao: Instalacao) -> None:
    pedido = rodada.Pedido("", 4, iniciar_em="02:30", espera_maxima=2, retomar=True)
    assert pedido.argumentos(instalacao) == [
        instalacao.laco.as_posix(),
        "--iniciar-em",
        "02:30",
        "--espera-maxima",
        "2h",
        "--retomar",
        "4",
    ]
    # A espera padrao nao vira opcao, e zero desliga a retomada.
    assert rodada.Pedido("").opcoes() == []
    assert rodada.Pedido("", espera_maxima=0).opcoes() == ["--espera-maxima", "0"]


def test_o_inicio_pedido_e_a_proxima_vez_do_horario() -> None:
    agora = datetime(2026, 11, 29, 23, 0)
    assert rodada.Pedido("", iniciar_em="07:15").inicio(agora) == datetime(
        2026, 11, 30, 7, 15
    )
    assert rodada.Pedido("").inicio(agora) is None


def test_as_linhas_do_laco_comecam_e_acabam_a_espera() -> None:
    agora = datetime(2026, 11, 29, 14, 0)
    inicio = rodada.espera_que_comeca(
        "ralph: a rodada começa às 23:59 de 29/11 — aguardando; a máquina precisa…",
        agora,
    )
    assert inicio == rodada.Espera(
        "aguardando o horário de início", datetime(2026, 11, 29, 23, 59)
    )
    pausa = rodada.espera_que_comeca(
        "ralph: limite de uso (five_hour) — pausado até 18:40 de 29/11; a sessão…",
        agora,
    )
    assert pausa == rodada.Espera(
        "pausado pelo limite de uso (five_hour)", datetime(2026, 11, 29, 18, 40)
    )
    assert rodada.espera_que_comeca("═══ iteração 1 · T001 ═══", agora) is None
    assert rodada.espera_acabou("ralph: retomando a sessão 3216a183.")
    assert rodada.espera_acabou("ralph: horário de início atingido.")
    assert not rodada.espera_acabou("ralph: teto de 1 iterações atingido.")


def test_a_espera_de_dezembro_para_janeiro_cai_no_ano_seguinte() -> None:
    agora = datetime(2026, 12, 31, 23, 50)
    assert rodada.instante("00:10 de 01/01", agora) == datetime(2027, 1, 1, 0, 10)


def test_a_contagem_diz_quanto_falta_e_que_a_maquina_fica_ligada() -> None:
    espera = rodada.Espera(
        "pausado pelo limite de uso (five_hour)", datetime(2026, 11, 29, 18, 40)
    )
    texto = rodada.contagem(espera, datetime(2026, 11, 29, 16, 35, 20))
    assert texto.startswith("Pausado pelo limite de uso (five_hour) até 18:40 de 29/11")
    assert "faltam 2 h 04 min" in texto
    assert rodada.MAQUINA_LIGADA in texto
    curta = rodada.contagem(espera, datetime(2026, 11, 29, 18, 38, 30))
    assert "faltam 1 min 30 s" in curta


def test_o_limite_alem_da_espera_diz_como_continuar() -> None:
    linha = "ralph: limite de uso (seven_day) — reabre às 09:00 de 02/12, além da espera máxima (6h)."
    assert "Continuar a sessão parada no limite" in rodada.reabertura_alem(linha)
    assert rodada.reabertura_alem("ralph: qualquer outra") == ""


def test_as_linhas_partidas_entre_pedacos_saem_inteiras() -> None:
    linhas = rodada.Linhas()
    assert linhas.completas("ralph: pausado") == []
    assert linhas.completas(" até 18:40\nseguinte") == ["ralph: pausado até 18:40"]


def test_a_aba_rodar_conta_o_tempo_da_pausa_que_o_laco_anuncia(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_rodar import AbaRodar

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaRodar(instalacao)
    aba.com_horario.setChecked(True)
    aba.retoma.setChecked(False)
    pedido = aba.pedido()
    assert pedido.iniciar_em == aba.horario.time().toString("HH:mm")
    assert pedido.espera_maxima == 0

    daqui_a_pouco = datetime.now() + timedelta(hours=1)
    aba.acompanha(
        f"ralph: limite de uso (five_hour) — pausado até {daqui_a_pouco:%H:%M de %d/%m}; …"
    )
    assert aba.relogio.isActive()
    assert "Pausado pelo limite de uso (five_hour)" in aba.situacao.text()
    aba.acompanha("ralph: retomando a sessão abc.")
    assert not aba.relogio.isActive()
    assert aba.situacao.text() == "Rodando."
    # O i das permissoes explica o bypass, o que o harness recusa e onde o time recusa o resto.
    assert "bypassPermissions" in aba.permissoes.toolTip()
    assert ".claude/settings.json do repositório" in aba.permissoes.toolTip()


def test_caractere_partido_entre_dois_pedacos_sai_inteiro() -> None:
    decodificador = rodada.Decodificador()
    bruto = "iteração\r\n".encode()
    corte = bruto.index("ç".encode()) + 1
    assert decodificador.texto(bruto[:corte]) + decodificador.texto(bruto[corte:]) == (
        "iteração\n"
    )


def test_a_aba_rodar_mostra_a_saida_do_laco_com_a_feature_escolhida(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_rodar import AbaRodar

    _feature(instalacao.repositorio, "001-calculadora")
    instalacao.laco.write_text(
        "#!/usr/bin/env bash\n"
        'echo "pedido: $*"\n'
        'echo "iteração 1 de ${*: -1} em $SPECIFY_FEATURE_DIRECTORY"\n'
        "exit 1\n",
        encoding="utf-8",
        newline="\n",
    )
    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaRodar(instalacao)
    # O consumidor de teste nao tem solution: a aba pergunta, e aqui a resposta e sim.
    monkeypatch.setattr(aba, "confirma_sem_portao", lambda _conferida: True)
    aba.ate.setCurrentIndex(aba.ate.findData(rodada.ATE_TAREFAS))
    aba.quantas.setValue(2)
    aba.inicia()
    assert aba.processo.waitForFinished(30000)
    QApplication.processEvents()
    aba.le_saida()
    # A fila de teste nao segue o template: sem leitura, o teto e o de sempre.
    assert f"pedido: --ate-tarefas 2 {rodada.TETO_PADRAO}" in aba.saida.toPlainText()
    assert (
        f"iteração 1 de {rodada.TETO_PADRAO} em specs/001-calculadora"
        in aba.saida.toPlainText()
    )
    assert "terminou com 1" in aba.situacao.text()
    assert aba.iniciar.isEnabled()


# ---- tarefas e logs ---------------------------------------------------------------------

FILA_DO_FIXTURE = (
    RAIZ
    / "fixture"
    / "consumidor"
    / "speckit"
    / "specs"
    / "001-calculadora"
    / "tasks.md"
)
# O log de depuracao guarda a saida do gancho como texto JSON: quebra, aspas e travessao
# escapados numa linha so.
GANCHO_RETEVE = (
    r'2026-11-29T08:01:03Z [ERROR] "Hook Stop (Stop) error: status code 2\nstderr:\n'
    r"build-gate: rodando testes em:\n  tests/Unit.csproj\n"
    r'build-gate: portao \u2014 dotnet build \"Prova.slnx\"\nfora do gancho"'
)
GANCHO_LIBEROU = (
    r'2026-11-29T08:01:32Z [DEBUG] "Hook Stop (Stop) success:\nstderr:\n'
    r'review: sem findings >= 0.8 (task-reviewer)."'
)
LOG_DOS_GANCHOS = f"{GANCHO_RETEVE}\nlinha que nao e de gancho\n{GANCHO_LIBEROU}\n"


@pytest.fixture
def com_sessoes(instalacao: Instalacao) -> Instalacao:
    raiz = instalacao.repositorio
    destino = raiz / "specs" / "001-calculadora"
    destino.mkdir(parents=True)
    destino.joinpath("tasks.md").write_text(
        FILA_DO_FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    logs = raiz / ".claude" / "harness" / "logs" / "001-calculadora" / "T002"
    logs.mkdir(parents=True)
    (logs / "s1.jsonl").write_text(
        '{"type":"system","subtype":"init","model":"m"}\n', encoding="utf-8"
    )
    (logs / "s1.log").write_text(LOG_DOS_GANCHOS, encoding="utf-8")
    estado = Estado.carrega(caminho(raiz, "001-calculadora"))
    estado.grava("T002", estado="bloqueada", tentativas=3, bloqueio="motivo")
    estado.fecha_sessao(
        "T002",
        "s1",
        inicio="2026-11-29T05:00:00-03:00",
        desfecho="bloqueada",
        trabalho_guardado="refs/harness/bloqueadas/001-calculadora/T002/s1",
        log_fluxo=".claude/harness/logs/001-calculadora/T002/s1.jsonl",
        log_ganchos=".claude/harness/logs/001-calculadora/T002/s1.log",
    )
    return instalacao


def test_as_tarefas_vem_na_ordem_da_fila_com_o_que_o_laco_registrou(
    com_sessoes: Instalacao,
) -> None:
    linhas = registros.tarefas(com_sessoes.repositorio, "specs/001-calculadora")
    assert [linha.id for linha in linhas][:3] == ["T001", "T002", "T003"]
    t002 = linhas[1]
    assert (t002.situacao, t002.tentativas, t002.bloqueio) == ("bloqueada", 3, "motivo")
    assert [s.rotulo for s in t002.sessoes] == ["2026-11-29T05:00:00-03:00 · bloqueada"]
    assert linhas[0].situacao == "aberta" and linhas[0].sessoes == []


def test_feature_sem_fila_nao_tem_tarefas(instalacao: Instalacao) -> None:
    assert registros.tarefas(instalacao.repositorio, "specs/nao-existe") == []


def test_as_mensagens_dos_ganchos_saem_desembrulhadas_do_log() -> None:
    assert registros.linhas_dos_ganchos(LOG_DOS_GANCHOS) == [
        "build-gate: rodando testes em:",
        "  tests/Unit.csproj",
        'build-gate: portao — dotnet build "Prova.slnx"',
        "review: sem findings >= 0.8 (task-reviewer).",
    ]


def test_a_execucao_junta_o_fluxo_e_os_ganchos(com_sessoes: Instalacao) -> None:
    linhas = registros.tarefas(com_sessoes.repositorio, "specs/001-calculadora")
    texto = registros.execucao(linhas[1].sessoes[0])
    assert texto.startswith("  · sessão iniciada  (m)\n")
    assert "── portão e revisores ──\nbuild-gate: rodando testes em:\n" in texto
    assert texto.endswith("review: sem findings >= 0.8 (task-reviewer).\n")


def test_log_que_sumiu_e_dito_em_vez_de_quebrar(com_sessoes: Instalacao) -> None:
    for log in (com_sessoes.harness / "logs").rglob("s1.*"):
        log.unlink()
    linhas = registros.tarefas(com_sessoes.repositorio, "specs/001-calculadora")
    texto = registros.execucao(linhas[1].sessoes[0])
    assert "o log do fluxo desta sessão não existe mais" in texto
    assert "o log dos ganchos desta sessão não existe mais" in texto


def test_a_aba_tarefas_mostra_a_ultima_sessao_da_tarefa_escolhida(
    com_sessoes: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_tarefas import AbaTarefas

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaTarefas(com_sessoes)
    aba.feature.setCurrentText("specs/001-calculadora")
    aba.recarrega()
    assert aba.tabela.item(1, 0).text() == "T002"
    assert aba.tabela.item(1, 4).text() == "motivo"
    aba.tabela.selectRow(1)
    assert aba.sessoes.count() == 1
    assert "review: sem findings" in aba.execucao.toPlainText()
    assert not aba.relogio.isActive()


def test_a_aba_tarefas_desbloqueia_so_a_bloqueada_e_diz_como_recuperar(
    com_sessoes: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication, QMessageBox

    from operacao.aba_tarefas import AbaTarefas

    _aplicacao = QApplication.instance() or QApplication([])
    perguntas: list[str] = []

    def confirma(*argumentos: object) -> QMessageBox.StandardButton:
        perguntas.append(str(argumentos[2]))
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", confirma)
    aba = AbaTarefas(com_sessoes)
    aba.feature.setCurrentText("specs/001-calculadora")
    aba.recarrega()
    aba.tabela.selectRow(0)
    assert not aba.desbloquear.isEnabled()
    aba.tabela.selectRow(1)
    assert aba.desbloquear.isEnabled()

    aba.desbloquear.click()

    assert perguntas and perguntas[0].startswith("T002 bloqueou por: motivo")
    assert [aba.tabela.item(1, c).text() for c in (1, 2, 3)] == ["aberta", "0", "1"]
    assert not aba.desbloquear.isEnabled()
    assert "T002 desbloqueada" in aba.situacao.text()
    assert (
        "git cherry-pick --no-commit refs/harness/bloqueadas/001-calculadora/T002/s1"
        in aba.situacao.text()
    )
    estado = Estado.carrega(caminho(com_sessoes.repositorio, "001-calculadora"))
    assert (estado.estado_de("T002"), estado.tentativas_de("T002")) == ("", 0)


# ---- conversa ---------------------------------------------------------------------------


def test_a_conversa_comeca_numa_copia_da_sessao() -> None:
    assert conversa.comando("abc") == "claude --resume abc --fork-session"


def test_cada_sistema_tem_um_caminho_para_o_terminal(tmp_path: Path) -> None:
    windows = conversa.terminal("abc", tmp_path, "win32")
    assert windows is not None and windows.programa == "cmd.exe"
    assert windows.argumentos[-1] == "claude --resume abc --fork-session"
    mac = conversa.terminal("abc", tmp_path, "darwin")
    assert mac is not None and mac.programa == "osascript"
    assert "claude --resume abc --fork-session" in mac.argumentos[-1]


def test_sem_terminal_conhecido_nao_ha_caminho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(conversa.shutil, "which", lambda _nome: None)
    assert conversa.terminal("abc", tmp_path, "linux") is None


def test_desligar_o_portao_pela_tela_vale_para_o_laco(instalacao: Instalacao) -> None:
    rodada.grava_so_laco(instalacao, True)
    assert instalacao.perfil().so_laco
    rodada.grava_so_laco(instalacao, False)
    assert not instalacao.perfil().so_laco
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert perfil.escolhas(texto) == {}


def test_religar_quando_o_perfil_declarado_desliga_grava_o_zero(
    instalacao: Instalacao,
) -> None:
    with instalacao.arquivo_do_perfil.open("a", encoding="utf-8") as arquivo:
        arquivo.write("PERFIL_SO_LACO=1\n")
    rodada.grava_so_laco(instalacao, False)
    assert not instalacao.perfil().so_laco
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert perfil.escolhas(texto) == {"PERFIL_SO_LACO": "0"}


def test_as_reprovacoes_por_tarefa_valem_para_o_portao(instalacao: Instalacao) -> None:
    rodada.grava_tentativas(instalacao, 5)
    assert instalacao.perfil().tentativas_teto == 5
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert perfil.escolhas(texto) == {"PERFIL_TENTATIVAS_TETO": "5"}
    # Voltar ao que o perfil declarado da tira a escolha, em vez de fixar o padrao.
    rodada.grava_tentativas(instalacao, 3)
    assert instalacao.perfil().tentativas_teto == 3
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert perfil.escolhas(texto) == {}


@pytest.mark.parametrize("teto", [0, -1, rodada.TENTATIVAS_MAXIMO + 1])
def test_reprovacoes_sem_teto_nao_sao_aceitas(
    instalacao: Instalacao, teto: int
) -> None:
    with pytest.raises(ValueError, match="reprovacoes por tarefa"):
        rodada.grava_tentativas(instalacao, teto)
    assert instalacao.perfil().tentativas_teto == 3


def test_a_aba_rodar_mostra_e_grava_as_reprovacoes_por_tarefa(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_rodar import AbaRodar

    _aplicacao = QApplication.instance() or QApplication([])
    with instalacao.arquivo_do_perfil.open("a", encoding="utf-8") as arquivo:
        arquivo.write("PERFIL_TENTATIVAS_TETO=4\n")
    aba = AbaRodar(instalacao)
    assert aba.tentativas.value() == 4
    assert aba.tentativas.minimum() == 1
    assert "limite de uso do plano" in aba.sobre_tentativas.toolTip()
    aba.tentativas.setValue(2)
    assert instalacao.perfil().tentativas_teto == 2
    assert "depois de 2 reprovações" in aba.situacao.text()
    aba.tentativas.setValue(1)
    assert "depois de 1 reprovação do portão" in aba.situacao.text()


# ---- regras de commit -------------------------------------------------------------------


def test_so_as_regras_que_mudaram_sao_gravadas_e_listas_voltam_como_listas(
    instalacao: Instalacao,
) -> None:
    atual = regras_de_commit.Mensagem.do_perfil(instalacao.perfil())
    escolhida = regras_de_commit.Mensagem(
        formato="conventional",
        modelo=atual.modelo,
        com_id=False,
        tipos=("Foundational=build", "*=feat"),
        rodapes=("tarefa",),
    )
    novas = regras_de_commit.mudancas(atual, escolhida)
    assert novas == {
        "PERFIL_COMMIT_FORMATO": "conventional",
        "PERFIL_COMMIT_TIPOS": ("Foundational=build", "*=feat"),
        "PERFIL_COMMIT_RODAPES": ("tarefa",),
    }
    instalacao.grava(novas)
    regras = instalacao.perfil().commit
    assert regras.tipos == ("Foundational=build", "*=feat")
    assert regras.rodapes == ("tarefa",)
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert "PERFIL_COMMIT_TIPOS=(Foundational=build '*=feat')" in texto


def test_tirar_todos_os_rodapes_grava_a_lista_vazia(instalacao: Instalacao) -> None:
    instalacao.grava({"PERFIL_COMMIT_RODAPES": ("tarefa", "sessao")})
    atual = regras_de_commit.Mensagem.do_perfil(instalacao.perfil())
    sem = regras_de_commit.Mensagem(
        atual.formato, atual.modelo, atual.com_id, atual.tipos, ()
    )
    instalacao.grava(regras_de_commit.mudancas(atual, sem))
    assert instalacao.perfil().commit.rodapes == ()


def test_a_previa_mostra_a_mensagem_como_vai_sair() -> None:
    mensagem = regras_de_commit.Mensagem(
        "conventional", "{titulo}", True, ("Tests=test", "*=feat"), ("tarefa",)
    )
    assert regras_de_commit.exemplo(mensagem) == (
        "test: T003 Escrever o teste `DeveSomar` em tests/SomaTests.cs\n\nTarefa: T003"
    )


def test_a_aba_de_regras_grava_o_formato_escolhido(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_regras import AbaRegras

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaRegras(instalacao)
    mensagem = aba.mensagem
    assert mensagem.formato.currentData() == "titulo"
    assert not mensagem.tipos.isEnabled()
    mensagem.formato.setCurrentIndex(mensagem.formato.findData("conventional"))
    mensagem.rodapes["sessao"].setChecked(True)
    assert mensagem.previa.toPlainText().startswith("test: Escrever o teste")
    aba.autoria.nome.setText("Laco")
    aba.autoria.email.setText("laco@local")
    aba.autoria.assinatura.setCurrentIndex(aba.autoria.assinatura.findData("nunca"))
    aba.grava()
    regras = instalacao.perfil().commit
    assert (regras.formato, regras.rodapes) == ("conventional", ("sessao",))
    assert (regras.autor_nome, regras.autor_email) == ("Laco", "laco@local")
    assert regras.assinatura == "nunca"


def test_autor_pela_metade_nao_e_gravado(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_regras import AbaRegras

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaRegras(instalacao)
    aba.autoria.nome.setText("Laco")
    aba.grava()
    assert aba.situacao.text().startswith("Não gravado: preencha o nome e o e-mail")
    assert instalacao.perfil().commit.autor_nome == ""


def test_esvaziar_o_autor_volta_a_herdar(instalacao: Instalacao) -> None:
    instalacao.grava(
        {"PERFIL_COMMIT_AUTOR_NOME": "Laco", "PERFIL_COMMIT_AUTOR_EMAIL": "laco@local"}
    )
    atual = regras_de_commit.Autoria.do_perfil(instalacao.perfil())
    vazia = regras_de_commit.Autoria("", "", atual.assinatura)
    instalacao.grava(regras_de_commit.mudancas_de_autoria(atual, vazia))
    assert instalacao.perfil().commit.autor_nome == ""


def test_branch_e_push_so_gravam_o_que_mudou(instalacao: Instalacao) -> None:
    atual = regras_de_commit.Ramo.do_perfil(instalacao.perfil())
    assert atual == regras_de_commit.Ramo("atual", (), "nunca", "origin")
    escolhido = regras_de_commit.Ramo("feature", ("main", "release/*"), "nunca", " ")
    novas = regras_de_commit.mudancas_de_ramo(atual, escolhido)
    assert novas == {
        "PERFIL_COMMIT_BRANCH": "feature",
        "PERFIL_BRANCHES_PROTEGIDAS": ("main", "release/*"),
    }
    instalacao.grava(novas)
    perfil_lido = instalacao.perfil()
    assert (perfil_lido.branch, perfil_lido.branches_protegidas) == (
        "feature",
        ("main", "release/*"),
    )


def test_o_tamanho_maximo_grava_zero_como_sem_teto(instalacao: Instalacao) -> None:
    atual = regras_de_commit.Tamanho.do_perfil(instalacao.perfil())
    assert atual == regras_de_commit.Tamanho(0, 0)
    novas = regras_de_commit.mudancas_de_tamanho(atual, regras_de_commit.Tamanho(5, 0))
    assert novas == {"PERFIL_COMMIT_MAX_ARQUIVOS": "5"}
    instalacao.grava(novas)
    assert instalacao.perfil().commit_max_arquivos == 5


def test_conferir_a_mensagem_sem_gancho_diz_que_qualquer_formato_serve(
    instalacao: Instalacao,
) -> None:
    import subprocess

    subprocess.run(["git", "init", "-q", str(instalacao.repositorio)], check=True)
    mensagem = regras_de_commit.Mensagem("titulo", "{titulo}", False, (), ())
    assert "não tem gancho commit-msg" in regras_de_commit.confere_com_o_gancho(
        instalacao.repositorio, mensagem
    )


def test_o_que_nunca_entra_no_commit_e_gravado_como_lista(
    instalacao: Instalacao,
) -> None:
    atual = regras_de_commit.ForaDoCommit.do_perfil(instalacao.perfil())
    assert "*/bin/*" in atual.ignoravel
    escolhido = regras_de_commit.ForaDoCommit(
        (*atual.ignoravel, "*.log"), ("relatorios/*",)
    )
    instalacao.grava(regras_de_commit.mudancas_fora_do_commit(atual, escolhido))
    lido = instalacao.perfil()
    assert lido.ignoravel[-1] == "*.log"
    assert lido.excluir == ("relatorios/*",)


def test_quem_commita_no_so_o_laco_e_gravado(instalacao: Instalacao) -> None:
    assert instalacao.perfil().so_laco_commit == "laco"
    instalacao.grava(regras_de_commit.mudancas_de_quem_commita("laco", "extensao-git"))
    assert instalacao.perfil().so_laco_commit == "extensao-git"
    assert regras_de_commit.mudancas_de_quem_commita("laco", "laco") == {}


def _consumidor_sem_harness(tmp_path: Path) -> Path:
    destino = tmp_path / "Loja"
    shutil.copytree(RAIZ / "fixture" / "consumidor" / "speckit", destino)
    git = ["git", "-C", str(destino)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "config", "user.email", "t@l"], check=True)
    subprocess.run([*git, "config", "user.name", "t"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "do time"], check=True)
    return destino


def _aba_instalar(monkeypatch: pytest.MonkeyPatch, pasta: Path) -> AbaInstalar:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao import dependencias
    from operacao.aba_instalar import AbaInstalar

    # Nenhum binario de verdade e consultado: a conferencia tem teste proprio.
    monkeypatch.setattr(
        dependencias,
        "confere",
        lambda raiz, descoberta: [
            dependencias.Dependencia(
                "gitleaks",
                dependencias.Estado.FALTA,
                "falta",
                "winget install gitleaks",
            )
        ],
    )
    _aplicacao = QApplication.instance() or QApplication([])
    return AbaInstalar(pasta)


def test_a_aba_instalar_recusa_pasta_que_nao_e_repositorio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    aba = _aba_instalar(monkeypatch, tmp_path)
    assert aba.situacao.text().startswith("Não dá para instalar aqui")
    assert not aba.instalar.isEnabled()


def test_a_aba_instalar_parte_do_modelo_e_instala_so_nesta_maquina(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor_sem_harness(tmp_path)
    aba = _aba_instalar(monkeypatch, raiz)
    instalados: list[Path] = []
    aba.instalado.connect(lambda raiz, _aviso: instalados.append(raiz))
    assert "Repositório Spec Kit" in aba.situacao.text()
    assert not aba.instalar.isEnabled()

    aba._roda_a_proposta(sem_agente=True)
    assert aba.processo.waitForFinished(120_000)
    assert 'PERFIL_ALVO="' in aba.textos["perfil.sh"].toPlainText()
    # Sem escolher onde o perfil fica, nao instala: nao ha padrao.
    assert not aba.instalar.isEnabled()

    aba.local.setChecked(True)
    assert aba.instalar.isEnabled()
    aba.instala()
    assert aba.processo.waitForFinished(300_000)
    assert instalados == [raiz], aba.relato.toPlainText()
    harness = raiz / ".claude" / "harness"
    assert (harness / "perfil-local" / "perfil.sh").is_file()
    assert (harness / "perfil.sh").is_file()
    assert (harness / "versao.json").is_file()
    status = subprocess.run(
        ["git", "-C", str(raiz), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert status == ""


def test_com_perfil_versionado_a_aba_usa_o_do_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor_sem_harness(tmp_path)
    (raiz / ".loopproof").mkdir()
    (raiz / ".loopproof" / "perfil.sh").write_bytes(PERFIL_DO_FIXTURE.read_bytes())
    aba = _aba_instalar(monkeypatch, raiz)
    assert not aba.do_time.isHidden()
    assert not aba.propor.isEnabled()
    assert aba.instalar.isEnabled()


def test_a_proposta_que_cita_trava_o_instalar_ate_ser_limpa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor_sem_harness(tmp_path)
    aba = _aba_instalar(monkeypatch, raiz)
    aba.local.setChecked(True)
    perfil_limpo = PERFIL_DO_FIXTURE.read_text(encoding="utf-8")
    aba.textos["perfil.sh"].setPlainText(perfil_limpo + "# ver FR-004\n")
    aba.textos["contrato.md"].setPlainText("# Contrato\n\n- A T008 vira sobrecarga.\n")
    aba.textos["precedentes.md"].setPlainText("# Precedentes\n")

    assert not aba.instalar.isEnabled()
    assert not aba.pendencias.isHidden()
    assert (
        "FR-004" in aba.pendencias.text()
        and "contrato.md:3: T008" in aba.pendencias.text()
    )

    aba.textos["perfil.sh"].setPlainText(perfil_limpo)
    aba.textos["contrato.md"].setPlainText("# Contrato\n")
    assert aba.pendencias.isHidden()
    assert aba.instalar.isEnabled()


def test_atualizar_parte_do_perfil_local_que_ja_esta_instalado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor_sem_harness(tmp_path)
    local = raiz / ".claude" / "harness" / "perfil-local"
    local.mkdir(parents=True)
    ajustado = PERFIL_DO_FIXTURE.read_text(encoding="utf-8") + "# ajuste do time\n"
    (local / "perfil.sh").write_bytes(ajustado.encode("utf-8"))
    (local / "contrato.md").write_bytes(b"# Contrato\n")
    (local / "precedentes.md").write_bytes(b"# Precedentes\n")
    (raiz / ".claude" / "harness" / "perfil.sh").write_bytes(ajustado.encode("utf-8"))

    aba = _aba_instalar(monkeypatch, raiz)
    assert aba.instalar.text() == "Atualizar"
    assert aba.textos["perfil.sh"].toPlainText() == ajustado
    assert aba.local.isChecked()
    assert aba.instalar.isEnabled()


# ---- auditoria --------------------------------------------------------------------------


def test_as_escolhas_da_auditoria_vem_do_perfil_com_os_padroes(
    instalacao: Instalacao,
) -> None:
    atual = auditar.Escolhas.do_perfil(instalacao.perfil())
    assert atual == auditar.Escolhas("sob-demanda", 0, "acumulado", "para")


def test_so_o_que_mudou_na_auditoria_e_gravado() -> None:
    atual = auditar.Escolhas()
    assert auditar.mudancas(atual, auditar.Escolhas()) == {}
    assert auditar.mudancas(atual, auditar.Escolhas("checkpoint", 5)) == {
        "PERFIL_AUDITORIA": "checkpoint"
    }
    assert auditar.mudancas(
        atual, auditar.Escolhas("a-cada", 3, "repositorio", "segue")
    ) == {
        "PERFIL_AUDITORIA": "a-cada",
        "PERFIL_AUDITORIA_A_CADA": "3",
        "PERFIL_AUDITORIA_ESCOPO": "repositorio",
        "PERFIL_AUDITORIA_ACHADO": "segue",
    }
    with pytest.raises(ValueError, match="quantas tarefas"):
        auditar.mudancas(atual, auditar.Escolhas("a-cada", 0))


def test_auditar_agora_le_como_pessoa_e_o_inteiro_e_pedido(
    instalacao: Instalacao,
) -> None:
    programa, argumentos = auditar.comando(instalacao)
    assert programa == sys.executable
    assert argumentos[0].endswith(".claude/harness/hooks/auditoria.py")
    assert argumentos[1:] == [
        "roda",
        "--raiz",
        instalacao.repositorio.as_posix(),
        "--quem",
        "pessoa",
    ]
    _, inteiro = auditar.comando(instalacao, repositorio_inteiro=True)
    assert inteiro[-2:] == ["--escopo", "repositorio"]


def test_o_ultimo_relatorio_vem_do_registro(instalacao: Instalacao) -> None:
    assert auditar.ultimo_relatorio(instalacao) is None
    pasta = instalacao.harness / "auditoria"
    pasta.mkdir()
    (pasta / "20261130-120000.md").write_text("# Auditoria\n", encoding="utf-8")
    ultima = {"relatorio": ".claude/harness/auditoria/20261130-120000.md"}
    (pasta / "registro.json").write_text(
        json.dumps({"base": "", "ultima": ultima}), encoding="utf-8"
    )
    assert auditar.ultimo_relatorio(instalacao) == pasta / "20261130-120000.md"


def test_a_aba_de_auditoria_grava_o_checkpoint_como_o_perfil_editado(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_auditoria import AbaAuditoria

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaAuditoria(instalacao)
    assert aba.quando.currentData() == "sob-demanda"
    assert not aba.a_cada.isVisibleTo(aba)
    aba.quando.setCurrentIndex(aba.quando.findData("checkpoint"))
    aba.achado.setCurrentIndex(aba.achado.findData("segue"))
    aba.grava()
    gravado = instalacao.perfil()
    assert (gravado.auditoria, gravado.auditoria_achado) == ("checkpoint", "segue")
    assert gravado.auditoria_escopo == "acumulado"
    texto = instalacao.arquivo_do_perfil.read_text(encoding="utf-8")
    assert "PERFIL_AUDITORIA_A_CADA" not in texto


def test_a_aba_de_auditoria_mostra_o_relatorio_quando_termina(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QApplication

    from operacao.aba_auditoria import AbaAuditoria

    _aplicacao = QApplication.instance() or QApplication([])
    pasta = instalacao.harness / "auditoria"
    pasta.mkdir()
    (pasta / "r.md").write_text("# Finding 1: AUTORIZACAO\n", encoding="utf-8")
    (pasta / "registro.json").write_text(
        json.dumps({"ultima": {"relatorio": ".claude/harness/auditoria/r.md"}}),
        encoding="utf-8",
    )
    aba = AbaAuditoria(instalacao)
    aba.terminou(1, QProcess.ExitStatus.NormalExit)
    assert "achado" in aba.situacao.text()
    assert "# Finding 1: AUTORIZACAO" in aba.saida.toPlainText()


def test_o_relogio_de_quem_espera() -> None:
    pytest.importorskip("PySide6")
    from operacao.ocupado import decorrido

    assert decorrido(0) == "0:00"
    assert decorrido(42.9) == "0:42"
    assert decorrido(725) == "12:05"
    assert decorrido(3723) == "1:02:03"


def test_a_auditoria_mostra_que_esta_ocupada_enquanto_roda(
    instalacao: Instalacao, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QApplication

    from operacao.aba_auditoria import AbaAuditoria

    _aplicacao = QApplication.instance() or QApplication([])
    aba = AbaAuditoria(instalacao)
    assert not aba.ocupado.isVisibleTo(aba)
    aba.ocupado.comeca("Auditando")
    assert aba.ocupado.isVisibleTo(aba)
    assert aba.ocupado.texto.text() == "Auditando… 0:00"
    aba.terminou(0, QProcess.ExitStatus.NormalExit)
    assert not aba.ocupado.isVisibleTo(aba)
