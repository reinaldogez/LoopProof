"""A aba que manda o laco rodar e mostra a rodada enquanto ela acontece."""

from __future__ import annotations

from PySide6.QtCore import QProcess, QProcessEnvironment
from PySide6.QtGui import QFontDatabase, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from operacao import rodada
from operacao.instalacao import Instalacao


class AbaRodar(QWidget):
    def __init__(self, instalacao: Instalacao, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.instalacao = instalacao
        self.decodificador = rodada.Decodificador()
        self.processo = QProcess(self)
        self.processo.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.processo.setWorkingDirectory(str(instalacao.repositorio))
        self.processo.readyReadStandardOutput.connect(self.le_saida)
        self.processo.finished.connect(self.terminou)

        self.feature = QComboBox()
        self.feature.addItems(rodada.features(instalacao.repositorio))
        apontada = rodada.feature_apontada(instalacao.repositorio)
        if apontada:
            self.feature.setCurrentText(apontada)

        self.iteracoes = QSpinBox()
        self.iteracoes.setRange(1, 99)
        self.iteracoes.setValue(rodada.TETO_PADRAO)

        self.so_laco = QCheckBox("Só o laço, sem o harness")
        self.so_laco.setChecked(instalacao.perfil().so_laco)
        self.so_laco.setToolTip(rodada.SEM_O_PORTAO)
        self.so_laco.toggled.connect(self.troca_o_portao)

        self.iniciar = QPushButton("Iniciar")
        self.iniciar.clicked.connect(self.inicia)
        self.parar = QPushButton("Parar")
        self.parar.setEnabled(False)
        self.parar.clicked.connect(self.interrompe)

        self.saida = QPlainTextEdit()
        self.saida.setReadOnly(True)
        self.saida.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.situacao = QLabel(
            "Cada iteração abre uma sessão do agente e consome o limite de uso do plano."
        )
        self.situacao.setWordWrap(True)

        formulario = QFormLayout()
        formulario.addRow("Feature", self.feature)
        formulario.addRow("Teto de iterações", self.iteracoes)
        formulario.addRow("", self.so_laco)
        botoes = QHBoxLayout()
        botoes.addWidget(self.iniciar)
        botoes.addWidget(self.parar)
        botoes.addStretch()

        coluna = QVBoxLayout(self)
        coluna.addLayout(formulario)
        coluna.addLayout(botoes)
        coluna.addWidget(self.situacao)
        coluna.addWidget(self.saida, stretch=1)

    def troca_o_portao(self, ligado: bool) -> None:
        """Grava a escolha no perfil; ligar o modo sem portao pede confirmacao."""
        if ligado:
            resposta = QMessageBox.question(
                self, "Rodar só o laço", f"{rodada.SEM_O_PORTAO}\n\nDesligar o portão?"
            )
            if resposta != QMessageBox.StandardButton.Yes:
                self.so_laco.blockSignals(True)
                self.so_laco.setChecked(False)
                self.so_laco.blockSignals(False)
                return
        rodada.grava_so_laco(self.instalacao, ligado)
        self.situacao.setText(
            "Portão desligado: o laço commita sem verificar nada."
            if ligado
            else "Portão ligado."
        )

    def pedido(self) -> rodada.Pedido:
        return rodada.Pedido(self.feature.currentText(), self.iteracoes.value())

    def inicia(self) -> None:
        pedido = self.pedido()
        ambiente = QProcessEnvironment.systemEnvironment()
        for nome, valor in pedido.ambiente().items():
            ambiente.insert(nome, valor)
        self.processo.setProcessEnvironment(ambiente)
        self.decodificador = rodada.Decodificador()
        self.saida.clear()
        self.situacao.setText(
            f"Rodando {pedido.feature or 'a feature apontada'}, "
            f"até {pedido.iteracoes} iterações."
        )
        self.iniciar.setEnabled(False)
        self.parar.setEnabled(True)
        self.processo.start(pedido.programa(), pedido.argumentos(self.instalacao))

    def le_saida(self) -> None:
        pedaco = bytes(self.processo.readAllStandardOutput().data())
        self.saida.moveCursor(QTextCursor.MoveOperation.End)
        self.saida.insertPlainText(self.decodificador.texto(pedaco))
        self.saida.ensureCursorVisible()

    def terminou(self, saida: int, estado: QProcess.ExitStatus) -> None:
        self.iniciar.setEnabled(True)
        self.parar.setEnabled(False)
        if estado == QProcess.ExitStatus.CrashExit:
            self.situacao.setText("O laço foi interrompido antes de terminar.")
            return
        self.situacao.setText(
            f"O laço terminou com {saida}: {rodada.significado(saida)}."
        )

    def interrompe(self) -> None:
        resposta = QMessageBox.question(
            self,
            "Parar o laço",
            "A sessão em andamento é cortada no meio. O trabalho dela fica na árvore e os "
            "marcadores de turno podem ficar; a próxima rodada exige a árvore limpa. Parar?",
        )
        if resposta == QMessageBox.StandardButton.Yes:
            self.processo.kill()
