"""A aba com as tarefas da feature, as sessoes de cada uma e a execucao legivel de cada sessao."""

from __future__ import annotations

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from operacao import conversa, registros, rodada
from operacao.instalacao import Instalacao

COLUNAS = ("Tarefa", "Situação", "Tentativas", "Sessões", "Descrição")
DESBLOQUEAR = (
    "Devolve a tarefa bloqueada ao laço, aberta e com as tentativas zeradas. Faça isso depois "
    "de resolver a causa — no código, no ambiente ou na própria tarefa no tasks.md —, ou o "
    "laço vai reprová-la de novo e gastar o limite de uso nisso. As sessões anteriores e os "
    "logs delas ficam."
)
# Enquanto a sessao escolhida nao termina, o painel relê o log neste intervalo.
INTERVALO_AO_VIVO_MS = 2000


class AbaTarefas(QWidget):
    def __init__(self, instalacao: Instalacao, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.instalacao = instalacao
        self.linhas: list[registros.LinhaDaTarefa] = []

        self.feature = QComboBox()
        self.feature.addItems(rodada.features(instalacao.repositorio))
        apontada = rodada.feature_apontada(instalacao.repositorio)
        if apontada:
            self.feature.setCurrentText(apontada)
        self.feature.currentTextChanged.connect(self.recarrega)
        atualizar = QPushButton("Atualizar")
        atualizar.clicked.connect(self.recarrega)
        self.abrir = QPushButton("Abrir a sessão no Claude Code")
        self.abrir.setEnabled(False)
        self.abrir.clicked.connect(self.abre_conversa)
        self.desbloquear = QPushButton("Desbloquear a tarefa")
        self.desbloquear.setEnabled(False)
        self.desbloquear.setToolTip(DESBLOQUEAR)
        self.desbloquear.clicked.connect(self.desbloqueia)
        self.situacao = QLabel()
        self.situacao.setWordWrap(True)
        self.situacao.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self.tabela = QTableWidget(0, len(COLUNAS))
        self.tabela.setHorizontalHeaderLabels(COLUNAS)
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabela.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.verticalHeader().setVisible(False)
        self.tabela.horizontalHeader().setSectionResizeMode(
            len(COLUNAS) - 1, QHeaderView.ResizeMode.Stretch
        )
        self.tabela.itemSelectionChanged.connect(self.mostra_sessoes)

        self.sessoes = QListWidget()
        self.sessoes.currentRowChanged.connect(self.mostra_execucao)

        self.execucao = QPlainTextEdit()
        self.execucao.setReadOnly(True)
        self.execucao.setFont(
            QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        )

        self.relogio = QTimer(self)
        self.relogio.setInterval(INTERVALO_AO_VIVO_MS)
        self.relogio.timeout.connect(self.acompanha)

        topo = QFormLayout()
        topo.addRow("Feature", self.feature)
        divisao = QSplitter(Qt.Orientation.Vertical)
        divisao.addWidget(self.tabela)
        divisao.addWidget(self.sessoes)
        divisao.addWidget(self.execucao)
        divisao.setSizes([200, 80, 320])

        botoes = QHBoxLayout()
        botoes.addWidget(atualizar)
        botoes.addWidget(self.abrir)
        botoes.addWidget(self.desbloquear)
        botoes.addStretch()

        coluna = QVBoxLayout(self)
        coluna.addLayout(topo)
        coluna.addLayout(botoes)
        coluna.addWidget(divisao, stretch=1)
        coluna.addWidget(self.situacao)
        self.recarrega()

    def recarrega(self) -> None:
        self.linhas = registros.tarefas(
            self.instalacao.repositorio, self.feature.currentText()
        )
        self.tabela.setRowCount(len(self.linhas))
        for indice, linha in enumerate(self.linhas):
            valores = (
                linha.id,
                linha.situacao,
                str(linha.tentativas),
                str(len(linha.sessoes)),
                linha.bloqueio or linha.descricao,
            )
            for coluna, valor in enumerate(valores):
                self.tabela.setItem(indice, coluna, QTableWidgetItem(valor))
        self.tabela.resizeColumnsToContents()
        self.sessoes.clear()
        self.execucao.clear()
        self.desbloquear.setEnabled(False)

    def tarefa_escolhida(self) -> registros.LinhaDaTarefa | None:
        linhas = self.tabela.selectionModel().selectedRows()
        return self.linhas[linhas[0].row()] if linhas else None

    def sessao_escolhida(self) -> registros.Sessao | None:
        tarefa = self.tarefa_escolhida()
        indice = self.sessoes.currentRow()
        if tarefa is None or not 0 <= indice < len(tarefa.sessoes):
            return None
        return tarefa.sessoes[indice]

    def mostra_sessoes(self) -> None:
        self.sessoes.clear()
        self.execucao.clear()
        tarefa = self.tarefa_escolhida()
        self.desbloquear.setEnabled(tarefa is not None and tarefa.bloqueada)
        if tarefa is None:
            return
        self.sessoes.addItems([s.rotulo for s in tarefa.sessoes])
        if tarefa.sessoes:
            self.sessoes.setCurrentRow(len(tarefa.sessoes) - 1)

    def mostra_execucao(self) -> None:
        sessao = self.sessao_escolhida()
        self.abrir.setEnabled(sessao is not None and bool(sessao.sessao))
        if sessao is None:
            self.relogio.stop()
            return
        self.execucao.setPlainText(registros.execucao(sessao))
        if sessao.desfecho:
            self.relogio.stop()
        else:
            self.relogio.start()

    def acompanha(self) -> None:
        """Relê a sessao em andamento, sem perder a posicao de quem esta lendo mais acima."""
        sessao = self.sessao_escolhida()
        if sessao is None:
            self.relogio.stop()
            return
        barra = self.execucao.verticalScrollBar()
        no_fim = barra.value() == barra.maximum()
        self.execucao.setPlainText(registros.execucao(sessao))
        if no_fim:
            barra.setValue(barra.maximum())

    def desbloqueia(self) -> None:
        """Devolve a tarefa bloqueada escolhida ao laco, depois de confirmar."""
        tarefa = self.tarefa_escolhida()
        if tarefa is None or not tarefa.bloqueada:
            return
        resposta = QMessageBox.question(
            self,
            "Desbloquear a tarefa",
            f"{tarefa.id} bloqueou por: {tarefa.bloqueio}\n\n{DESBLOQUEAR}\n\nDesbloquear?",
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        try:
            guardado = registros.desbloqueia(
                self.instalacao.repositorio, self.feature.currentText(), tarefa.id
            )
        except (OSError, ValueError) as erro:
            self.situacao.setText(f"Não desbloqueei {tarefa.id}: {erro}.")
            return
        self.recarrega()
        texto = f"{tarefa.id} desbloqueada: volta para o laço na próxima rodada."
        if guardado:
            texto += (
                " O trabalho da última sessão ficou guardado. Para terminar a tarefa à mão "
                f"a partir dele: {registros.recupera(guardado)} — e commite antes de soltar "
                "o laço, que não começa com a árvore suja."
            )
        self.situacao.setText(texto)

    def abre_conversa(self) -> None:
        """Abre a sessao escolhida numa conversa nova, depois de avisar do custo."""
        sessao = self.sessao_escolhida()
        if sessao is None:
            return
        resposta = QMessageBox.question(
            self,
            "Abrir no Claude Code",
            "A conversa consome o limite de uso do plano. A sessão original do laço não é "
            "alterada: a conversa começa numa cópia dela. Abrir?",
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        linha = conversa.comando(sessao.sessao)
        QApplication.clipboard().setText(linha)
        aberto = conversa.terminal(sessao.sessao, self.instalacao.repositorio)
        if (
            aberto is not None
            and QProcess.startDetached(
                aberto.programa, aberto.argumentos, str(self.instalacao.repositorio)
            )[0]
        ):
            self.situacao.setText(f"Aberto num terminal: {linha}")
            return
        self.situacao.setText(
            "Não consegui abrir um terminal aqui. O comando está na área de transferência; "
            f"cole-o num terminal na raiz do repositório: {linha}"
        )
