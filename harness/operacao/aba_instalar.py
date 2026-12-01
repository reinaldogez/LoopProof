"""A aba em que quem instala aponta o repositorio, ve o que falta, escolhe o perfil e instala.

A tela so mostra e pergunta. Conferir, propor, gravar e instalar sao dos modulos ao lado e do
instalador, que sao os mesmos que o comando `loopproof` roda sem janela.
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import instalar
from operacao import (
    baixa_gitleaks,
    dependencias,
    manuais,
    modelos,
    preparo,
    prontidao,
    pronto,
    proposta,
    terminal,
)
from operacao.dependencias import Estado
from operacao.descoberta import descobre
from operacao.instalacao import Instalacao
from operacao.ocupado import Ocupado

ENTRADA = preparo.HARNESS / "entrada.py"
SINAIS = {Estado.OK: "✔", Estado.AVISO: "⚠", Estado.FALTA: "✘"}
EXPLICA_LUGAR = (
    "Só nesta máquina: os três arquivos ficam em .claude/harness/, fora do git, e ninguém do "
    "time vê nada. Versionado: ficam em .loopproof/, o time revisa no pull request e todos "
    "rodam o mesmo perfil. Não há padrão: a escolha é de quem instala."
)


class AbaInstalar(QWidget):
    # O repositorio instalado e a frase que a aba Rodar mostra ao abrir; vazia no caminho
    # detalhado, que nao conclui nada alem de instalar.
    instalado = Signal(Path, str)

    def __init__(
        self, inicial: Path | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.raiz: Path | None = None
        self.saida_da_proposta = Path(tempfile.mkdtemp(prefix="loopproof-proposta-"))
        self.processo = QProcess(self)
        self.processo.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        # O Python filho escreve no cano com a codificacao do sistema, que no Windows nao e
        # UTF-8; a tela le UTF-8.
        ambiente = QProcessEnvironment.systemEnvironment()
        ambiente.insert("PYTHONUTF8", "1")
        self.processo.setProcessEnvironment(ambiente)
        self.processo.readyReadStandardOutput.connect(self._le_o_processo)
        self.processo.finished.connect(self._terminou)
        self._ao_terminar = self._terminou_a_proposta

        self.caminho = QLineEdit()
        self.caminho.setPlaceholderText("pasta raiz do repositório")
        self.caminho.editingFinished.connect(
            lambda: self.carrega(Path(self.caminho.text()))
        )
        escolher = QPushButton("Escolher pasta…")
        escolher.clicked.connect(self._escolhe)
        linha = QHBoxLayout()
        linha.addWidget(self.caminho)
        linha.addWidget(escolher)

        # O clique unico, antes do caminho detalhado, que continua abaixo para quem quiser.
        self.deixar_pronto = QPushButton(pronto.ROTULO)
        self.deixar_pronto.clicked.connect(self.deixa_pronto)
        sobre_o_clique = QToolButton()
        sobre_o_clique.setText("ⓘ")
        sobre_o_clique.setToolTip(pronto.EXPLICA)
        sobre_o_clique.clicked.connect(
            lambda: QMessageBox.information(self, pronto.ROTULO, pronto.EXPLICA)
        )
        self.parar_a_proposta = QPushButton("Parar a proposta e ficar com o modelo")
        self.parar_a_proposta.setVisible(False)
        self.parar_a_proposta.clicked.connect(self._para_a_proposta)
        um_clique = QHBoxLayout()
        um_clique.addWidget(self.deixar_pronto)
        um_clique.addWidget(sobre_o_clique)
        um_clique.addWidget(self.parar_a_proposta)
        um_clique.addStretch()
        self.no_clique = False
        self.propor_no_clique = False
        self.proposta_parada = False
        self.nota_do_clique = ""
        self.saida_do_processo = ""

        self.situacao = QLabel()
        self.situacao.setWordWrap(True)

        self.grade = QGridLayout()
        caixa_maquina = QGroupBox("O que a máquina e o repositório têm")
        caixa_maquina.setLayout(self.grade)

        self.caixa_perfil = QGroupBox("Perfil do repositório")
        self.modelo = QComboBox()
        self.modelo.setEditable(True)
        self.modelo.addItems(["", *modelos.MODELOS_CONHECIDOS])
        self.modelo.setToolTip("Vazio: o modelo padrão do Claude Code.")
        self.propor = QPushButton(
            "Propor com o claude (uma sessão, gasta limite de uso)"
        )
        self.propor.clicked.connect(lambda: self._roda_a_proposta(sem_agente=False))
        do_modelo = QPushButton("Começar do modelo")
        do_modelo.clicked.connect(lambda: self._roda_a_proposta(sem_agente=True))
        botoes = QHBoxLayout()
        botoes.addWidget(QLabel("Modelo da proposta:"))
        botoes.addWidget(self.modelo)
        botoes.addWidget(self.propor)
        botoes.addWidget(do_modelo)
        self.textos = {nome: QPlainTextEdit() for nome in proposta.ARQUIVOS}
        abas = QTabWidget()
        for nome, editor in self.textos.items():
            editor.textChanged.connect(self._atualiza_o_botao)
            abas.addTab(editor, nome)
        self.local = QRadioButton("Só nesta máquina (.claude/harness/, fora do git)")
        self.versionado = QRadioButton(
            "Versionado em .loopproof/ (o time revisa e usa o mesmo)"
        )
        self.lugar = QButtonGroup(self)
        self.lugar.addButton(self.local)
        self.lugar.addButton(self.versionado)
        self.lugar.buttonToggled.connect(lambda *_: self._atualiza_o_botao())
        explica = QLabel(EXPLICA_LUGAR)
        explica.setWordWrap(True)
        self.do_time = QLabel()
        self.do_time.setWordWrap(True)
        coluna_perfil = QVBoxLayout(self.caixa_perfil)
        coluna_perfil.addWidget(self.do_time)
        coluna_perfil.addLayout(botoes)
        coluna_perfil.addWidget(abas)
        self.pendencias = QLabel()
        self.pendencias.setWordWrap(True)
        self.pendencias.setStyleSheet("color: #b3261e;")
        coluna_perfil.addWidget(self.pendencias)
        coluna_perfil.addWidget(self.local)
        coluna_perfil.addWidget(self.versionado)
        coluna_perfil.addWidget(explica)

        self.instalar = QPushButton("Instalar")
        self.instalar.clicked.connect(self.instala)
        self.ocupado = Ocupado()
        self.relato = QPlainTextEdit()
        self.relato.setReadOnly(True)

        coluna = QVBoxLayout(self)
        coluna.addLayout(linha)
        coluna.addLayout(um_clique)
        coluna.addWidget(self.situacao)
        coluna.addWidget(caixa_maquina)
        coluna.addWidget(self.caixa_perfil)
        coluna.addWidget(self.instalar)
        coluna.addWidget(self.ocupado)
        coluna.addWidget(self.relato)
        if inicial is not None:
            self.carrega(inicial)
        else:
            self._atualiza_o_botao()

    # ---- a pasta e o que falta ------------------------------------------------------------

    def _escolhe(self) -> None:
        pasta = QFileDialog.getExistingDirectory(self, "Pasta raiz do repositório")
        if pasta:
            self.carrega(Path(pasta))

    def carrega(self, pasta: Path) -> None:
        self.caminho.setText(str(pasta))
        conferida = dependencias.confere_a_raiz(pasta)
        if conferida.problemas:
            self.raiz = None
            self.situacao.setText(
                "Não dá para instalar aqui: " + "; ".join(conferida.problemas)
            )
            self._mostra_dependencias([])
            self._atualiza_o_botao()
            return
        self.raiz = pasta
        oferecida = instalar.versao_do_harness() or "?"
        if conferida.instalado:
            self.situacao.setText(
                f"O harness já está instalado aqui (versão {conferida.versao_instalada or '?'}); "
                f"esta janela instala a {oferecida}. Reinstalar conserva as escolhas gravadas "
                "pela tela."
            )
            self.instalar.setText("Atualizar")
        else:
            self.situacao.setText(
                f"Repositório Spec Kit; esta janela instala a versão {oferecida}."
            )
            self.instalar.setText("Instalar")
        self._mostra_dependencias(dependencias.confere(pasta, descobre(pasta)))
        self._mostra_o_perfil(conferida.versionado)
        self._atualiza_o_botao()

    def _mostra_dependencias(self, conferidas: list[dependencias.Dependencia]) -> None:
        while self.grade.count():
            item = self.grade.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for linha, dependencia in enumerate(conferidas):
            self.grade.addWidget(QLabel(SINAIS[dependencia.estado]), linha, 0)
            self.grade.addWidget(QLabel(dependencia.nome), linha, 1)
            detalhe = QLabel(dependencia.detalhe)
            detalhe.setWordWrap(True)
            self.grade.addWidget(detalhe, linha, 2)
            acoes = QHBoxLayout()
            if dependencia.nome == "gitleaks" and dependencia.estado is Estado.FALTA:
                baixar = QPushButton(f"Baixar a {baixa_gitleaks.VERSAO} conferida")
                baixar.clicked.connect(self._baixa_o_gitleaks)
                acoes.addWidget(baixar)
            if dependencia.comando and dependencia.estado is not Estado.OK:
                copiar = QPushButton("Copiar comando")
                copiar.setToolTip(dependencia.comando)
                copiar.clicked.connect(
                    lambda _=False, texto=dependencia.comando: (
                        QGuiApplication.clipboard().setText(texto)
                    )
                )
                acoes.addWidget(copiar)
                abrir = QPushButton("Abrir terminal")
                abrir.setToolTip(
                    "Abre um terminal com o comando, que só roda quando você confirma."
                )
                abrir.clicked.connect(
                    lambda _=False, texto=dependencia.comando: self._abre_terminal(
                        texto
                    )
                )
                acoes.addWidget(abrir)
            recheca = QPushButton("Conferir de novo")
            recheca.clicked.connect(lambda: self.raiz and self.carrega(self.raiz))
            acoes.addWidget(recheca)
            caixa = QWidget()
            caixa.setLayout(acoes)
            self.grade.addWidget(caixa, linha, 3)

    def _baixa_o_gitleaks(self) -> None:
        if self.raiz is None:
            return
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            baixado = baixa_gitleaks.baixa(self.raiz)
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.relato.appendPlainText(
            f"gitleaks {baixa_gitleaks.VERSAO} gravado em {baixado.caminho}"
            if baixado.caminho
            else f"gitleaks não foi baixado: {baixado.motivo}"
        )
        self.carrega(self.raiz)

    def _abre_terminal(self, comando: str) -> None:
        motivo = terminal.abre(comando)
        if motivo:
            QGuiApplication.clipboard().setText(comando)
            self.relato.appendPlainText(f"{motivo}; o comando foi copiado: {comando}")

    # ---- o perfil -------------------------------------------------------------------------

    def _mostra_o_perfil(self, versionado: bool) -> None:
        self.do_time.setVisible(versionado)
        for controle in (
            self.propor,
            self.local,
            self.versionado,
            *self.textos.values(),
        ):
            controle.setEnabled(not versionado)
        if versionado:
            self.do_time.setText(
                "O repositório já versiona o perfil em .loopproof/: a instalação usa esse, "
                "e mudá-lo é um commit do time."
            )
            return
        # Atualizar parte do perfil local que ja esta aqui, e nao de um em branco: gerar de
        # novo sobrescreveria o que foi ajustado nele desde a instalacao.
        if self.raiz is None:
            return
        local = preparo.pasta_do_perfil(self.raiz, preparo.Lugar.LOCAL)
        if (local / "perfil.sh").is_file():
            for nome, texto in preparo.le_arquivos(local).como_dicionario().items():
                self.textos[nome].setPlainText(texto)
            self.local.setChecked(True)
            self.do_time.setVisible(True)
            self.do_time.setText(
                "O perfil desta máquina já está aqui, em .claude/harness/perfil-local/: "
                "atualizar o reinstala como está nas abas abaixo."
            )

    def _roda_a_proposta(
        self,
        sem_agente: bool,
        ao_terminar: Callable[[int], None] | None = None,
    ) -> None:
        if self.raiz is None or not self._livre():
            return
        argumentos = [
            str(ENTRADA),
            "propor",
            str(self.raiz),
            str(self.saida_da_proposta),
        ]
        if sem_agente:
            argumentos.append("--sem-agente")
        elif self.modelo.currentText().strip():
            argumentos += ["--modelo", self.modelo.currentText().strip()]
        self.relato.appendPlainText(
            "propondo o perfil numa sessão do claude que só lê o repositório…"
            if not sem_agente
            else "preenchendo os modelos com o que a descoberta achou…"
        )
        self._ao_terminar = ao_terminar or self._terminou_a_proposta
        self.ocupado.comeca(
            "Preenchendo os modelos" if sem_agente else "Propondo o perfil com o claude"
        )
        self._comeca(argumentos)

    def _terminou_a_proposta(self, saida: int) -> None:
        if saida in preparo.SAIDAS_COM_ARQUIVOS:
            arquivos = preparo.le_arquivos(self.saida_da_proposta)
            for nome, texto in arquivos.como_dicionario().items():
                self.textos[nome].setPlainText(texto)

    def _arquivos(self) -> proposta.Arquivos:
        return proposta.Arquivos(
            *(self.textos[nome].toPlainText() for nome in proposta.ARQUIVOS)
        )

    def _lugar(self) -> preparo.Lugar | None:
        if self.local.isChecked():
            return preparo.Lugar.LOCAL
        if self.versionado.isChecked():
            return preparo.Lugar.VERSIONADO
        return None

    # ---- instalar -------------------------------------------------------------------------

    def pendentes(self) -> list[str]:
        """O que ainda impede gravar o texto editado: linha que nao e atribuicao e citacao.

        So o que se confere sem rodar nada, porque roda a cada tecla; carregar o perfil fica
        para a gravacao, que confere tudo de novo antes de escrever.
        """
        if not self.textos["perfil.sh"].toPlainText().strip():
            return []
        arquivos = self._arquivos()
        return [
            *(
                f"perfil.sh: {linha}"
                for linha in proposta.linhas_proibidas(arquivos.perfil)
            ),
            *proposta.citacoes(arquivos),
        ]

    def _mostra_pendencias(self, pendentes: list[str]) -> None:
        self.pendencias.setVisible(bool(pendentes))
        self.pendencias.setText(
            "Antes de instalar, reescreva com a razão técnica, sem citar o planejamento:\n"
            + "\n".join(f"• {pendente}" for pendente in pendentes)
        )

    def _pronto(self) -> bool:
        if self.raiz is None or preparo.instalador() is None:
            return False
        if self.processo.state() != QProcess.ProcessState.NotRunning:
            return False
        if dependencias.confere_a_raiz(self.raiz).versionado:
            return True
        return (
            self._lugar() is not None
            and bool(self.textos["perfil.sh"].toPlainText().strip())
            and not self.pendentes()
        )

    def _atualiza_o_botao(self) -> None:
        self._mostra_pendencias(self.pendentes())
        self.instalar.setEnabled(self._pronto())
        self.deixar_pronto.setEnabled(
            self.raiz is not None
            and preparo.instalador() is not None
            and self._livre()
            and not self.no_clique
        )

    def instala(self) -> None:
        if not self._pronto() or self.raiz is None:
            return
        if not dependencias.confere_a_raiz(self.raiz).versionado:
            lugar = self._lugar()
            assert lugar is not None
            motivo = preparo.grava(self.raiz, self._arquivos(), lugar)
            if motivo:
                self.relato.appendPlainText(f"não instalei: {motivo}")
                return
        self._roda_o_instalador(self._terminou_a_instalacao)

    def _roda_o_instalador(self, ao_terminar: Callable[[int], None]) -> None:
        """Instala com o perfil que esta no repositorio, versionado ou desta maquina."""
        assert self.raiz is not None
        # O instalador roda no mesmo Python desta janela, e nao pela casca `instalar.sh`: a
        # casca chama `uv run`, e pelo `uvx` o instalador mora no cache do `uv`, de onde o `uv`
        # se recusa a rodar projeto.
        self.relato.appendPlainText("instalando…")
        self._ao_terminar = ao_terminar
        self.ocupado.comeca("Instalando")
        self._comeca(
            [
                str(ENTRADA),
                "instalar",
                instalar.DO_REPOSITORIO,
                self.raiz.as_posix(),
            ]
        )

    def _terminou_a_instalacao(self, saida: int) -> None:
        if saida == 0 and self.raiz is not None:
            self.relato.appendPlainText("instalado; abrindo as abas de operação.")
            self.instalado.emit(self.raiz, "")
            return
        self._diz_que_a_instalacao_falhou(saida)

    def _diz_que_a_instalacao_falhou(self, saida: int) -> None:
        self.relato.appendPlainText(
            f"a instalação falhou (saída {saida}); o motivo está nas linhas acima."
        )

    # ---- o clique unico -------------------------------------------------------------------

    def deixa_pronto(self) -> None:
        """Perfil, gitleaks e instalacao agora; a proposta do `claude` depois, ja instalado."""
        if self.raiz is None or not self._livre():
            return
        self.no_clique = True
        self.nota_do_clique = ""
        self.proposta_parada = False
        existente = pronto.perfil_existente(self.raiz)
        self.propor_no_clique = not existente
        if existente:
            self.relato.appendPlainText(
                f"o repositório já tem perfil ({existente}); o clique instala com ele."
            )
        else:
            arquivos = proposta.modelos(descobre(self.raiz))
            motivo = preparo.grava(self.raiz, arquivos, preparo.Lugar.LOCAL)
            if motivo:
                self.relato.appendPlainText(f"não instalei: {motivo}")
                self.no_clique = False
                return
            for nome, texto in arquivos.como_dicionario().items():
                self.textos[nome].setPlainText(texto)
            self.local.setChecked(True)
            self.relato.appendPlainText(
                "perfil escrito com o que a árvore mostra, só nesta máquina, em "
                ".claude/harness/perfil-local/."
            )
        if pronto.precisa_do_gitleaks(
            dependencias.confere(self.raiz, descobre(self.raiz))
        ):
            self._baixa_o_gitleaks()
        self._roda_o_instalador(self._clique_instalou)

    def _clique_instalou(self, saida: int) -> None:
        if saida != 0:
            # Sem instalacao nao ha perfil instalado a conferir: o clique para aqui.
            self._diz_que_a_instalacao_falhou(saida)
            self.no_clique = False
            return
        if not self.propor_no_clique:
            self._conclui_o_clique(emite=True)
            return
        self.relato.appendPlainText(
            "instalado com o perfil escrito a partir da árvore. Agora uma sessão do claude lê "
            "o repositório e propõe um perfil melhor (uns 3 minutos); parar mantém o que já "
            "está instalado."
        )
        self.parar_a_proposta.setVisible(True)
        self._roda_a_proposta(sem_agente=False, ao_terminar=self._clique_propos)

    def _para_a_proposta(self) -> None:
        self.proposta_parada = True
        self.processo.kill()

    def _clique_propos(self, saida: int) -> None:
        self.parar_a_proposta.setVisible(False)
        self._terminou_a_proposta(saida)
        if self.proposta_parada:
            self.nota_do_clique = "A proposta do claude foi parada; ficou o perfil escrito a partir da árvore."
        elif saida == 0 and self.raiz is not None:
            # As manuais da proposta ficam como sugestao: no clique ninguem le o perfil antes.
            gravado = manuais.grava_sem_as_manuais(self.raiz, self._arquivos())
            if not gravado.motivo:
                self.nota_do_clique = "\n".join(
                    parte
                    for parte in (
                        "O perfil é o que a sessão do claude propôs.",
                        manuais.nota(gravado),
                    )
                    if parte
                )
                self._roda_o_instalador(self._clique_reinstalou)
                return
            self.nota_do_clique = (
                f"A proposta do claude não foi gravada ({gravado.motivo}); ficou o perfil "
                "escrito a partir da árvore."
            )
        elif saida == preparo.SAIDA_COM_CITACAO:
            # A proposta fica nas abas, com as linhas marcadas; ate ela ser limpa e instalada
            # pelo botao Atualizar, vale o que ja esta instalado.
            self.relato.appendPlainText(
                "a proposta do claude cita o planejamento: limpe as linhas marcadas abaixo e "
                "clique em Atualizar para ela valer; até lá vale o perfil escrito a partir da "
                "árvore, que já está instalado."
            )
            self._conclui_o_clique(emite=False)
            return
        else:
            motivo = pronto.motivo_sem_proposta(self.saida_do_processo, saida)
            self.nota_do_clique = (
                f"Sem a proposta do claude ({motivo}); ficou o perfil escrito a partir da "
                "árvore."
            )
        self._conclui_o_clique(emite=True)

    def _clique_reinstalou(self, saida: int) -> None:
        if saida != 0:
            # A primeira instalacao, com o modelo, continua no lugar.
            self._diz_que_a_instalacao_falhou(saida)
            self.nota_do_clique = (
                "A reinstalação com a proposta do claude falhou; vale o que já estava "
                "instalado."
            )
        self._conclui_o_clique(emite=saida == 0)

    def _conclui_o_clique(self, emite: bool) -> None:
        self.no_clique = False
        if self.raiz is None:
            return
        raiz = self.raiz
        conferida = prontidao.confere(raiz, Instalacao(raiz).perfil())
        faltas = pronto.faltas_da_maquina(dependencias.confere(raiz, descobre(raiz)))
        _, texto = pronto.conclusao(conferida, faltas, self.nota_do_clique)
        self.relato.appendPlainText(texto)
        # Sem emitir, a aba fica como esta: com citacao, a proposta marcada continua nas abas
        # para ser limpa, e recarregar a trocaria pelo perfil instalado.
        if emite:
            self.carrega(raiz)
            self.instalado.emit(raiz, texto)
        else:
            self._atualiza_o_botao()

    # ---- o processo -----------------------------------------------------------------------

    def _livre(self) -> bool:
        return self.processo.state() == QProcess.ProcessState.NotRunning

    def _comeca(self, argumentos: list[str]) -> None:
        self.saida_do_processo = ""
        self.processo.start(sys.executable, argumentos)
        self._atualiza_o_botao()

    def _le_o_processo(self) -> None:
        texto = bytes(self.processo.readAllStandardOutput().data()).decode(
            "utf-8", "replace"
        )
        self.saida_do_processo += texto
        self.relato.appendPlainText(texto.rstrip("\n"))

    def _terminou(self, saida: int, _estado: QProcess.ExitStatus) -> None:
        self.ocupado.termina()
        self._ao_terminar(saida)
        self._atualiza_o_botao()
