"""O clique que deixa o loop pronto para rodar: as decisoes dele e o encadeamento na aba.

O `claude` e um falso na frente do caminho de busca: o `propor` o acha pela casca do bash, e o
binario de verdade nunca e alcancado. A conferencia de dependencias responde fixa, para que nada
seja baixado.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from operacao import dependencias, preparo, prontidao, pronto, proposta
from operacao.dependencias import Dependencia, Estado
from operacao.descoberta import descobre

if TYPE_CHECKING:
    from operacao.aba_instalar import AbaInstalar
    from operacao.janela import Janela

RAIZ = Path(__file__).resolve().parents[2]
PERFIL_DO_FIXTURE = RAIZ / "fixture" / "perfis" / "speckit.perfil.sh"
MARCA_DA_PROPOSTA = "PERFIL_TENTATIVAS_TETO=4"


# ---- as decisoes, sem janela --------------------------------------------------------------


def test_o_perfil_existente_e_o_versionado_antes_do_local(tmp_path: Path) -> None:
    assert pronto.perfil_existente(tmp_path) == ""
    local = preparo.pasta_do_perfil(tmp_path, preparo.Lugar.LOCAL)
    local.mkdir(parents=True)
    (local / "perfil.sh").write_text("x\n", encoding="utf-8")
    assert pronto.perfil_existente(tmp_path) == "local"
    versionado = preparo.pasta_do_perfil(tmp_path, preparo.Lugar.VERSIONADO)
    versionado.mkdir()
    (versionado / "perfil.sh").write_text("x\n", encoding="utf-8")
    assert pronto.perfil_existente(tmp_path) == "versionado"


def test_o_motivo_sem_proposta_e_o_que_o_propor_disse() -> None:
    saida = (
        "propor: nome do repositorio: Loja\n"
        "propor: sem proposta do agente — o binario `claude` nao esta no caminho de busca\n"
        "propor: ficaram os modelos com o que a descoberta achou\n"
    )
    assert pronto.motivo_sem_proposta(saida, 3) == (
        "o binario `claude` nao esta no caminho de busca"
    )
    assert pronto.motivo_sem_proposta("", 9) == "a proposta terminou com a saída 9"


def test_so_o_que_falta_de_verdade_conta_como_pendencia() -> None:
    conferidas = [
        Dependencia("bash", Estado.OK, "ok"),
        Dependencia("dotnet", Estado.AVISO, "versao diferente"),
        Dependencia("claude", Estado.FALTA, "nao achei"),
    ]
    assert pronto.faltas_da_maquina(conferidas) == ["falta claude: nao achei"]
    assert not pronto.precisa_do_gitleaks(conferidas)
    assert pronto.precisa_do_gitleaks([Dependencia("gitleaks", Estado.FALTA, "")])


def test_pronto_so_quando_o_portao_verifica_e_nada_falta() -> None:
    feito, texto = pronto.conclusao(prontidao.Prontidao(), [], "")
    assert feito and texto == "Pronto para rodar."
    feito, texto = pronto.conclusao(
        prontidao.Prontidao((prontidao.SEM_ALVO,)),
        ["falta claude: x"],
        "Ficou o modelo.",
    )
    assert not feito
    assert texto.startswith("Instalado, mas ainda não está pronto para rodar:")
    assert f"• {prontidao.SEM_ALVO}" in texto
    assert "• falta claude: x" in texto
    assert texto.endswith("\nFicou o modelo.")


def test_o_i_diz_o_custo_e_do_que_se_abre_mao() -> None:
    assert "uns 3 minutos" in pronto.EXPLICA
    assert "só nesta máquina" in pronto.EXPLICA
    assert "depois de instalado, e não antes" in pronto.EXPLICA
    assert "para você aceitar ou recusar" in pronto.EXPLICA


# ---- o clique na aba ----------------------------------------------------------------------


def _consumidor(tmp_path: Path, dotnet: bool = True) -> Path:
    destino = tmp_path / "Loja"
    shutil.copytree(RAIZ / "fixture" / "consumidor" / "speckit", destino)
    # O .NET do fixture e materializado a parte; aqui basta o que a descoberta e o portao leem.
    if dotnet:
        (destino / "Loja.slnx").write_text("<Solution />\n", encoding="utf-8")
        teste = destino / "tests" / "Loja.Tests" / "Loja.Tests.csproj"
        teste.parent.mkdir(parents=True)
        teste.write_text(
            '<Project><ItemGroup><PackageReference Include="Microsoft.NET.Test.Sdk" />'
            "</ItemGroup></Project>\n",
            encoding="utf-8",
        )
    git = ["git", "-C", str(destino)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "config", "user.email", "t@l"], check=True)
    subprocess.run([*git, "config", "user.name", "t"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "do time"], check=True)
    return destino


def _claude_falso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, perfil: str | None
) -> Path:
    """Responde a proposta com o perfil dado; `None` e o agente que sai com erro."""
    diretorio = tmp_path / "bin"
    diretorio.mkdir()
    saida = "exit 1"
    if perfil is not None:
        relatorio = (
            f"<<<perfil.sh\n{perfil}<<<fim\n"
            "<<<contrato.md\n# Contrato do repositório — Loja\n<<<fim\n"
            "<<<precedentes.md\n# Precedentes\n<<<fim\n"
        )
        fim = {"type": "result", "is_error": False, "terminal_reason": "completed"}
        (diretorio / "resposta").write_text(
            json.dumps({**fim, "result": relatorio}) + "\n", encoding="utf-8"
        )
        saida = 'cat "$aqui/resposta"'
    script = (
        "#!/usr/bin/env bash\n"
        'aqui="$(cd "$(dirname "$0")" && pwd)"\n'
        'cat > "$aqui/pedido"\n'
        f"{saida}\n"
    )
    claude = diretorio / "claude"
    claude.write_bytes(script.encode("utf-8"))
    claude.chmod(0o755)
    monkeypatch.setenv("PATH", f"{diretorio}{os.pathsep}{os.environ['PATH']}")
    return diretorio


def _perfil_proposto(raiz: Path, extra: str = "") -> str:
    modelo = proposta.modelos(descobre(raiz)).perfil
    return f"{modelo}{extra}{MARCA_DA_PROPOSTA}\n"


def _aba(monkeypatch: pytest.MonkeyPatch, raiz: Path) -> AbaInstalar:
    pytest.importorskip("PySide6")
    monkeypatch.setenv(
        "QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen")
    )
    from PySide6.QtWidgets import QApplication

    from operacao.aba_instalar import AbaInstalar

    monkeypatch.setattr(
        dependencias,
        "confere",
        lambda _raiz, _descoberta: [Dependencia("gitleaks", Estado.OK, "ok")],
    )
    _aplicacao = QApplication.instance() or QApplication([])
    return AbaInstalar(raiz)


def _clica_e_espera(aba: AbaInstalar) -> list[tuple[Path, str]]:
    emitidos: list[tuple[Path, str]] = []
    aba.instalado.connect(lambda raiz, aviso: emitidos.append((raiz, aviso)))
    aba.deixa_pronto()
    # Instalar, propor e reinstalar: cada fim comeca o passo seguinte.
    for _ in range(4):
        if aba.processo.state() == aba.processo.ProcessState.NotRunning:
            break
        assert aba.processo.waitForFinished(300_000), aba.relato.toPlainText()
    assert aba.processo.state() == aba.processo.ProcessState.NotRunning
    return emitidos


def _perfil_instalado(raiz: Path) -> str:
    return (raiz / ".claude" / "harness" / "perfil.sh").read_text(encoding="utf-8")


def _arvore_limpa(raiz: Path) -> bool:
    status = subprocess.run(
        ["git", "-C", str(raiz), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return status == ""


def test_proposta_limpa_reinstala_com_ela_e_abre_o_rodar_pronto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor(tmp_path)
    bin_ = _claude_falso(tmp_path, monkeypatch, _perfil_proposto(raiz))
    aba = _aba(monkeypatch, raiz)
    assert aba.deixar_pronto.isEnabled()
    emitidos = _clica_e_espera(aba)

    assert (bin_ / "pedido").is_file(), "a proposta chamou o claude"
    assert MARCA_DA_PROPOSTA in _perfil_instalado(raiz), aba.relato.toPlainText()
    local = preparo.pasta_do_perfil(raiz, preparo.Lugar.LOCAL) / "perfil.sh"
    assert MARCA_DA_PROPOSTA in local.read_text(encoding="utf-8")
    assert len(emitidos) == 1 and emitidos[0][0] == raiz
    assert emitidos[0][1] == (
        "Pronto para rodar.\nO perfil é o que a sessão do claude propôs."
    )
    assert _arvore_limpa(raiz)
    assert aba.deixar_pronto.isEnabled()


def test_sem_proposta_fica_o_modelo_e_a_tela_diz_por_que(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor(tmp_path)
    _claude_falso(tmp_path, monkeypatch, None)
    aba = _aba(monkeypatch, raiz)
    emitidos = _clica_e_espera(aba)

    assert MARCA_DA_PROPOSTA not in _perfil_instalado(raiz)
    assert 'PERFIL_ALVO="' in _perfil_instalado(raiz)
    assert len(emitidos) == 1
    aviso = emitidos[0][1]
    assert aviso.startswith("Pronto para rodar.\nSem a proposta do claude (")
    assert aviso.endswith("ficou o perfil escrito a partir da árvore.")
    assert _arvore_limpa(raiz)


def test_proposta_com_citacao_espera_ser_limpa_com_o_modelo_instalado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor(tmp_path)
    citando = _perfil_proposto(raiz, "# Limite pedido em FR-003.\n")
    _claude_falso(tmp_path, monkeypatch, citando)
    aba = _aba(monkeypatch, raiz)
    emitidos = _clica_e_espera(aba)

    assert emitidos == []
    assert MARCA_DA_PROPOSTA not in _perfil_instalado(raiz)
    assert "FR-003" in aba.textos["perfil.sh"].toPlainText()
    assert not aba.pendencias.isHidden()
    assert aba.local.isChecked()
    assert not aba.instalar.isEnabled()
    assert "limpe as linhas marcadas" in aba.relato.toPlainText()


def test_com_perfil_versionado_o_clique_so_instala_sem_propor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor(tmp_path)
    proposta.modelos(descobre(raiz)).grava(raiz / ".loopproof")
    git = ["git", "-C", str(raiz)]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "perfil do time"], check=True)
    bin_ = _claude_falso(tmp_path, monkeypatch, _perfil_proposto(raiz))
    aba = _aba(monkeypatch, raiz)
    emitidos = _clica_e_espera(aba)

    assert not (bin_ / "pedido").exists(), "o claude nao foi chamado"
    assert len(emitidos) == 1
    assert "já tem perfil (versionado)" in aba.relato.toPlainText()
    assert not preparo.pasta_do_perfil(raiz, preparo.Lugar.LOCAL).exists()


def test_sem_dotnet_o_clique_guarda_a_proposta_e_nao_diz_pronto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor(tmp_path, dotnet=False)
    bin_ = _claude_falso(tmp_path, monkeypatch, _perfil_proposto(raiz))
    aba = _aba(monkeypatch, raiz)
    emitidos = _clica_e_espera(aba)

    # A proposta vale mesmo sem o portao saber usa-la: fica instalada para quando souber.
    assert (bin_ / "pedido").is_file()
    assert MARCA_DA_PROPOSTA in _perfil_instalado(raiz)
    assert len(emitidos) == 1
    aviso = emitidos[0][1]
    assert aviso.startswith("Instalado, mas ainda não está pronto para rodar:")
    assert f"• {prontidao.SEM_ALVO}" in aviso
    assert aviso.endswith("O perfil é o que a sessão do claude propôs.")


def test_instalacao_que_falha_para_o_clique_sem_dizer_pronto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor(tmp_path)
    # Perfil versionado sem contrato nem precedentes: o instalador recusa.
    (raiz / ".loopproof").mkdir()
    (raiz / ".loopproof" / "perfil.sh").write_bytes(PERFIL_DO_FIXTURE.read_bytes())
    bin_ = _claude_falso(tmp_path, monkeypatch, _perfil_proposto(raiz))
    aba = _aba(monkeypatch, raiz)
    emitidos = _clica_e_espera(aba)

    assert emitidos == []
    assert not (bin_ / "pedido").exists()
    assert "a instalação falhou" in aba.relato.toPlainText()
    assert "Pronto para rodar" not in aba.relato.toPlainText()
    assert aba.deixar_pronto.isEnabled()


MANUAL = '  "001-calculadora/T009"  # o endereco do broker so o time sabe\n'


def _clique_com_manual(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, str, Janela]:
    raiz = _consumidor(tmp_path)
    perfil = _perfil_proposto(raiz)
    assert "PERFIL_MANUAL=()\n" in perfil
    _claude_falso(
        tmp_path,
        monkeypatch,
        perfil.replace("PERFIL_MANUAL=()\n", f"PERFIL_MANUAL=(\n{MANUAL})\n"),
    )
    aba = _aba(monkeypatch, raiz)
    from operacao.instalacao import acha
    from operacao.janela import Janela

    emitidos = _clica_e_espera(aba)
    assert len(emitidos) == 1, aba.relato.toPlainText()
    instalacao = acha(raiz)
    assert instalacao is not None
    return raiz, emitidos[0][1], Janela(instalacao, emitidos[0][1])


def _manuais_instaladas(raiz: Path) -> tuple[str, ...]:
    from operacao.instalacao import Instalacao

    return Instalacao(raiz).perfil().manual


def test_manual_proposta_no_clique_vira_sugestao_que_o_rodar_aceita(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz, aviso, janela = _clique_com_manual(tmp_path, monkeypatch)
    rodar = janela.rodar

    assert aviso == (
        "Pronto para rodar.\nO perfil é o que a sessão do claude propôs.\n"
        "O claude sugeriu 1 tarefa como manual; aceite ou recuse na aba Rodar. "
        "Até lá, o laço as executa."
    )
    assert MARCA_DA_PROPOSTA in _perfil_instalado(raiz)
    assert _manuais_instaladas(raiz) == ()
    assert not rodar.sugeridas.isHidden()
    assert "1 manual" not in rodar.progresso.text()

    aceitar, _ = rodar.respostas["001-calculadora/T009"]
    aceitar.click()

    assert _manuais_instaladas(raiz) == ("001-calculadora/T009",)
    assert "o endereco do broker so o time sabe" in _perfil_instalado(raiz)
    assert rodar.sugeridas.isHidden()
    assert "1 manual" in rodar.progresso.text()
    assert rodar.situacao.text().startswith("001-calculadora/T009 agora é manual")
    assert _arvore_limpa(raiz)


def test_iniciar_com_sugestao_sem_resposta_pergunta_e_recusar_tira(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz, _aviso, janela = _clique_com_manual(tmp_path, monkeypatch)
    rodar = janela.rodar
    perguntas: list[tuple[str, ...]] = []
    iniciados: list[object] = []
    monkeypatch.setattr(rodar, "confirma_sem_portao", lambda _conferida: True)
    monkeypatch.setattr(
        rodar,
        "confirma_sugeridas",
        lambda pendentes: perguntas.append(tuple(s.tarefa for s in pendentes)) or False,
    )
    monkeypatch.setattr(rodar.processo, "start", lambda *a: iniciados.append(a))

    rodar.inicia()
    assert perguntas == [("001-calculadora/T009",)]
    assert iniciados == []

    _, recusar = rodar.respostas["001-calculadora/T009"]
    recusar.click()
    assert rodar.sugeridas.isHidden()
    assert _manuais_instaladas(raiz) == ()
    assert rodar.situacao.text() == "001-calculadora/T009 continua com o laço."
    rodar.inicia()
    assert perguntas == [("001-calculadora/T009",)]
    assert len(iniciados) == 1


def test_a_janela_abre_no_rodar_com_o_que_o_clique_concluiu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _consumidor(tmp_path)
    _claude_falso(tmp_path, monkeypatch, None)
    aba = _aba(monkeypatch, raiz)
    from operacao.instalacao import acha
    from operacao.janela import Janela

    _clica_e_espera(aba)
    instalacao = acha(raiz)
    assert instalacao is not None
    janela = Janela(instalacao, "Pronto para rodar.\nSem a proposta do claude (x).")
    assert janela.abas.currentWidget() is janela.rodar
    assert janela.rodar.situacao.text().startswith("Pronto para rodar.")
    janela._volta_ao_rodar(raiz, "Instalado, mas ainda não está pronto para rodar:")
    assert janela.rodar.situacao.text().startswith("Instalado, mas")
