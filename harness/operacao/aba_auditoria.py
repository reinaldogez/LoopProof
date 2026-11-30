"""A aba da auditoria de seguranca: quando o laco audita, o que ela le, o que faz com um achado,
e o botao que audita agora."""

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
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from operacao import auditar
from operacao.instalacao import Instalacao
from operacao.ocupado import Ocupado


def _explicacao(pai: QWidget, titulo: str, texto: str) -> QToolButton:
    botao = QToolButton()
    botao.setText("ⓘ")
    botao.setToolTip(texto)
    botao.clicked.connect(lambda: QMessageBox.information(pai, titulo, texto))
    return botao


def _combo(rotulos: dict[str, str]) -> QComboBox:
    combo = QComboBox()
    for chave, rotulo in rotulos.items():
        combo.addItem(rotulo, chave)
    return combo


def _linha(*widgets: QWidget) -> QHBoxLayout:
    linha = QHBoxLayout()
    for widget in widgets:
        linha.addWidget(widget)
    linha.addStretch()
    return linha


class AbaAuditoria(QWidget):
    def __init__(self, instalacao: Instalacao, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.instalacao = instalacao
        self.processo = QProcess(self)
        self.processo.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.processo.setWorkingDirectory(str(instalacao.repositorio))
        self.processo.readyReadStandardOutput.connect(self.le_saida)
        self.processo.finished.connect(self.terminou)

        self.quando = _combo(auditar.ROTULOS_DO_QUANDO)
        self.a_cada = QSpinBox()
        self.a_cada.setRange(1, 999)
        self.a_cada.setSuffix(" tarefas")
        self.quando.currentIndexChanged.connect(self.mostra_o_a_cada)
        self.escopo = _combo(auditar.ROTULOS_DO_ESCOPO)
        self.achado = _combo(auditar.ROTULOS_DO_ACHADO)

        por_que = QLabel(
            "O revisor do portão lê uma tarefa por vez; a auditoria lê o que várias "
            "tarefas compuseram."
        )
        # A frase fica fora do formulario, numa linha propria e sem quebra: dentro dele, o
        # rotulo que quebra linha ganha a largura da coluna de rotulos e sai cortado.
        topo = QHBoxLayout()
        topo.addWidget(por_que)
        topo.addWidget(_explicacao(self, "Por que auditar", auditar.POR_QUE))
        topo.addStretch()
        formulario = QFormLayout()
        formulario.addRow(
            "Quando o laço audita",
            _linha(
                self.quando,
                self.a_cada,
                _explicacao(self, "Quando o laço audita", auditar.QUANDO),
            ),
        )
        formulario.addRow(
            "O que ela lê",
            _linha(self.escopo, _explicacao(self, "O que ela lê", auditar.ESCOPO)),
        )
        formulario.addRow(
            "Com um achado",
            _linha(self.achado, _explicacao(self, "Com um achado", auditar.ACHADO)),
        )
        gravar = QPushButton("Gravar no perfil")
        gravar.clicked.connect(self.grava)

        self.inteiro = QCheckBox("Ler o repositório inteiro desta vez")
        self.auditar = QPushButton("Auditar agora")
        self.auditar.clicked.connect(self.audita)
        self.parar = QPushButton("Parar")
        self.parar.setEnabled(False)
        self.parar.clicked.connect(self.processo.kill)
        self.ocupado = Ocupado()
        self.situacao = QLabel()
        self.situacao.setWordWrap(True)
        self.saida = QPlainTextEdit()
        self.saida.setReadOnly(True)
        self.saida.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))

        coluna = QVBoxLayout(self)
        coluna.addLayout(topo)
        coluna.addLayout(formulario)
        coluna.addLayout(_linha(gravar))
        coluna.addLayout(_linha(self.auditar, self.inteiro, self.parar))
        coluna.addWidget(self.ocupado)
        coluna.addWidget(self.situacao)
        coluna.addWidget(self.saida, stretch=1)
        self.recarrega()

    def recarrega(self) -> None:
        atual = auditar.Escolhas.do_perfil(self.instalacao.perfil())
        self.quando.setCurrentIndex(self.quando.findData(atual.quando))
        self.a_cada.setValue(max(atual.a_cada, 1))
        self.escopo.setCurrentIndex(self.escopo.findData(atual.escopo))
        self.achado.setCurrentIndex(self.achado.findData(atual.achado))
        self.mostra_o_a_cada()

    def mostra_o_a_cada(self) -> None:
        self.a_cada.setVisible(self.quando.currentData() == "a-cada")

    def escolhida(self) -> auditar.Escolhas:
        return auditar.Escolhas(
            self.quando.currentData(),
            self.a_cada.value(),
            self.escopo.currentData(),
            self.achado.currentData(),
        )

    def grava(self) -> None:
        atual = auditar.Escolhas.do_perfil(self.instalacao.perfil())
        try:
            novas = auditar.mudancas(atual, self.escolhida())
        except ValueError as erro:
            self.situacao.setText(f"Não gravado: {erro}.")
            return
        if not novas:
            self.situacao.setText("Nada mudou.")
            return
        self.instalacao.grava(novas)
        self.recarrega()
        self.situacao.setText("Gravado: " + ", ".join(novas))

    def audita(self) -> None:
        inteiro = self.inteiro.isChecked()
        sobre = (
            "o repositório inteiro"
            if inteiro or self.escopo.currentData() == "repositorio"
            else "o que mudou desde a última auditoria limpa"
        )
        resposta = QMessageBox.question(
            self, "Auditar agora", auditar.CONFIRMA.format(escopo=sobre)
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        programa, argumentos = auditar.comando(self.instalacao, inteiro)
        ambiente = QProcessEnvironment.systemEnvironment()
        ambiente.insert("PYTHONDONTWRITEBYTECODE", "1")
        ambiente.insert("PYTHONIOENCODING", "utf-8")
        self.processo.setProcessEnvironment(ambiente)
        self.saida.clear()
        self.situacao.setText(f"Auditando {sobre}.")
        self.auditar.setEnabled(False)
        self.parar.setEnabled(True)
        self.ocupado.comeca(f"Auditando {sobre}")
        self.processo.start(programa, argumentos)

    def le_saida(self) -> None:
        texto = bytes(self.processo.readAllStandardOutput().data()).decode(
            "utf-8", errors="replace"
        )
        self.saida.moveCursor(QTextCursor.MoveOperation.End)
        self.saida.insertPlainText(texto)
        self.saida.ensureCursorVisible()

    def terminou(self, saida: int, estado: QProcess.ExitStatus) -> None:
        self.auditar.setEnabled(True)
        self.parar.setEnabled(False)
        self.ocupado.termina()
        if estado == QProcess.ExitStatus.CrashExit:
            self.situacao.setText("A auditoria foi interrompida antes de terminar.")
            return
        self.situacao.setText(
            f"A auditoria terminou com {saida}: {auditar.significado(saida)}."
        )
        relatorio = auditar.ultimo_relatorio(self.instalacao)
        if saida in (0, 1) and relatorio is not None:
            self.saida.appendPlainText(
                f"\n— {relatorio.relative_to(self.instalacao.repositorio).as_posix()} —\n"
            )
            self.saida.appendPlainText(relatorio.read_text(encoding="utf-8"))
