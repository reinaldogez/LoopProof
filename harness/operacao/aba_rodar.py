"""A aba que manda o laco rodar e mostra a rodada enquanto ela acontece."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTime, QTimer
from PySide6.QtGui import QFontDatabase, QShowEvent, QTextCursor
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
    QTimeEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from operacao import manuais, prontidao, rodada
from operacao.instalacao import Instalacao
from operacao.ocupado import Ocupado

CONTINUAR = "Continuar a sessão parada no limite"
SUGERIDAS = (
    "O claude sugeriu como manual — a tarefa fica para uma pessoa e o laço a pula. "
    "Ele deduziu isso lendo o repositório, e pode ter errado. Até você aceitar, o laço "
    "tenta executá-la:"
)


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
        self.progresso = QLabel()
        self.progresso.setWordWrap(True)
        self.ver_fases = QToolButton()
        self.ver_fases.setText("Ver fases")
        self.ver_fases.setCheckable(True)
        self.ver_fases.setArrowType(Qt.ArrowType.RightArrow)
        self.ver_fases.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.fases = QLabel()
        self.fases.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.fases.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.fases.setVisible(False)
        self.ver_fases.toggled.connect(self.mostra_as_fases)

        # Rodar ate: o laco para no que foi pedido, e o teto de sessoes fica por baixo, com o
        # valor tirado do que o pedido alcanca na fila.
        self.lido: rodada.progresso.Progresso | None = None
        self.ate = QComboBox()
        for chave, rotulo in rodada.RODAR_ATE.items():
            self.ate.addItem(rotulo, chave)
        self.quantas = QSpinBox()
        self.quantas.setRange(1, 99)
        self.quantas.setValue(1)
        self.teto = QLabel()
        self.sobre_rodar_ate = QToolButton()
        self.sobre_rodar_ate.setText("ⓘ")
        self.sobre_rodar_ate.clicked.connect(
            lambda: QMessageBox.information(
                self, "Rodar até", self.sobre_rodar_ate.toolTip()
            )
        )
        self.ate.currentIndexChanged.connect(self.mostra_o_teto)
        self.quantas.valueChanged.connect(self.mostra_o_teto)
        self.feature.currentTextChanged.connect(self.mostra_o_progresso)
        self.mostra_o_progresso()

        self.tentativas = QSpinBox()
        self.tentativas.setRange(1, rodada.TENTATIVAS_MAXIMO)
        self.tentativas.setValue(instalacao.perfil().tentativas_teto)
        # Digitando, so o numero pronto e gravado, e nao cada algarismo no caminho.
        self.tentativas.setKeyboardTracking(False)
        self.tentativas.valueChanged.connect(self.grava_as_tentativas)
        self.sobre_tentativas = QToolButton()
        self.sobre_tentativas.setText("ⓘ")
        self.sobre_tentativas.setToolTip(rodada.TENTATIVAS)
        self.sobre_tentativas.clicked.connect(
            lambda: QMessageBox.information(
                self, "Reprovações por tarefa", rodada.TENTATIVAS
            )
        )

        self.so_laco = QCheckBox("Só o laço, sem o harness")
        self.so_laco.setChecked(instalacao.perfil().so_laco)
        self.so_laco.setToolTip(rodada.SEM_O_PORTAO)
        self.so_laco.toggled.connect(self.troca_o_portao)

        # Horario de inicio e retomada pelo limite de uso: a regra e do laco, a tela so passa as
        # opcoes e conta o tempo que ele diz que vai esperar.
        self.com_horario = QCheckBox("Começar às")
        self.horario = QTimeEdit(QTime.currentTime().addSecs(3600))
        self.horario.setDisplayFormat("HH:mm")
        self.horario.setEnabled(False)
        self.com_horario.toggled.connect(self.horario.setEnabled)
        self.com_horario.toggled.connect(self.mostra_o_aviso_da_espera)
        self.retoma = QCheckBox("Retomar quando o limite de uso reabrir")
        self.retoma.setChecked(True)
        self.espera_maxima = QSpinBox()
        self.espera_maxima.setRange(1, 24)
        self.espera_maxima.setValue(rodada.ESPERA_MAXIMA_PADRAO)
        self.espera_maxima.setSuffix(" h de espera máxima")
        self.retoma.toggled.connect(self.espera_maxima.setEnabled)
        self.retoma.toggled.connect(self.mostra_o_aviso_da_espera)
        self.continuar = QCheckBox(CONTINUAR)
        self.continuar.setToolTip(
            "Começa pela sessão que parou no limite de uso, com o trabalho dela na árvore, "
            "em vez de exigir a árvore limpa."
        )
        self.permissoes = QToolButton()
        self.permissoes.setText("ⓘ")
        self.permissoes.setToolTip(rodada.PERMISSOES)
        self.permissoes.clicked.connect(self.explica_as_permissoes)
        self.aviso_da_espera = QLabel(rodada.MAQUINA_LIGADA)
        self.aviso_da_espera.setWordWrap(True)
        self.espera: rodada.Espera | None = None
        self.relogio = QTimer(self)
        self.relogio.setInterval(1000)
        self.relogio.timeout.connect(self.conta_o_tempo)
        self.linhas = rodada.Linhas()

        self.iniciar = QPushButton("Iniciar")
        self.iniciar.clicked.connect(self.inicia)
        self.parar = QPushButton("Parar")
        self.parar.setEnabled(False)
        self.parar.clicked.connect(self.interrompe)

        self.sem_portao = QLabel()
        self.sem_portao.setWordWrap(True)
        self.sem_portao.setStyleSheet("color: #b3261e;")
        self.na_principal = QLabel()
        self.na_principal.setWordWrap(True)
        self.mostra_a_prontidao()

        self.sugeridas = QWidget()
        self.linhas_sugeridas = QVBoxLayout(self.sugeridas)
        self.linhas_sugeridas.setContentsMargins(0, 0, 0, 0)
        self.respostas: dict[str, tuple[QPushButton, QPushButton]] = {}
        self.mostra_as_sugeridas()

        self.ocupado = Ocupado()
        self.saida = QPlainTextEdit()
        self.saida.setReadOnly(True)
        self.saida.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.situacao = QLabel(
            "Cada iteração abre uma sessão do agente e consome o limite de uso do plano."
        )
        self.situacao.setWordWrap(True)

        formulario = QFormLayout()
        formulario.addRow("Feature", self.feature)
        progresso = QHBoxLayout()
        progresso.addWidget(self.progresso, stretch=1)
        progresso.addWidget(self.ver_fases)
        formulario.addRow("Progresso", progresso)
        formulario.addRow("", self.fases)
        rodar_ate = QHBoxLayout()
        rodar_ate.addWidget(self.ate)
        rodar_ate.addWidget(self.quantas)
        rodar_ate.addWidget(self.teto)
        rodar_ate.addWidget(self.sobre_rodar_ate)
        rodar_ate.addStretch()
        formulario.addRow("Rodar até", rodar_ate)
        reprovacoes = QHBoxLayout()
        reprovacoes.addWidget(self.tentativas)
        reprovacoes.addWidget(self.sobre_tentativas)
        reprovacoes.addStretch()
        formulario.addRow("Reprovações por tarefa", reprovacoes)
        formulario.addRow("", self.so_laco)
        inicio = QHBoxLayout()
        inicio.addWidget(self.com_horario)
        inicio.addWidget(self.horario)
        inicio.addStretch()
        formulario.addRow("Início", inicio)
        retomada = QHBoxLayout()
        retomada.addWidget(self.retoma)
        retomada.addWidget(self.espera_maxima)
        retomada.addStretch()
        formulario.addRow("Limite de uso", retomada)
        formulario.addRow("", self.continuar)
        formulario.addRow("", self.aviso_da_espera)
        permissoes = QHBoxLayout()
        permissoes.addWidget(QLabel(rodada.PERMISSOES_EM_UMA_LINHA))
        permissoes.addWidget(self.permissoes)
        permissoes.addStretch()
        formulario.addRow("Permissões", permissoes)
        self.mostra_o_aviso_da_espera()
        botoes = QHBoxLayout()
        botoes.addWidget(self.iniciar)
        botoes.addWidget(self.parar)
        botoes.addStretch()

        coluna = QVBoxLayout(self)
        coluna.addLayout(formulario)
        coluna.addWidget(self.sugeridas)
        coluna.addWidget(self.sem_portao)
        coluna.addWidget(self.na_principal)
        coluna.addLayout(botoes)
        coluna.addWidget(self.ocupado)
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
        self.mostra_a_prontidao()
        self.situacao.setText(
            "Portão desligado: o laço commita sem verificar nada."
            if ligado
            else "Portão ligado."
        )

    def recebe_aviso(self, aviso: str) -> None:
        """O que a instalacao concluiu, com o perfil relido: ela pode te-lo trocado."""
        self.mostra_a_prontidao()
        self.mostra_o_progresso()
        self.mostra_as_sugeridas()
        if aviso:
            self.situacao.setText(aviso)

    # ---- as manuais que o claude sugeriu --------------------------------------------------

    def pendentes(self) -> tuple[manuais.Sugestao, ...]:
        return manuais.pendentes(
            self.instalacao.repositorio, self.instalacao.perfil().manual
        )

    def mostra_as_sugeridas(self) -> None:
        while (item := self.linhas_sugeridas.takeAt(0)) is not None:
            if item.widget() is not None:
                item.widget().deleteLater()
        self.respostas = {}
        pendentes = self.pendentes()
        self.sugeridas.setVisible(bool(pendentes))
        if not pendentes:
            return
        cabecalho = QLabel(SUGERIDAS)
        cabecalho.setWordWrap(True)
        cabecalho.setStyleSheet("color: #8a4b00;")
        self.linhas_sugeridas.addWidget(cabecalho)
        for sugestao in pendentes:
            linha = QWidget()
            arranjo = QHBoxLayout(linha)
            arranjo.setContentsMargins(0, 0, 0, 0)
            texto = QLabel(
                f"• {sugestao.tarefa} — {sugestao.razao}"
                if sugestao.razao
                else f"• {sugestao.tarefa}"
            )
            texto.setWordWrap(True)
            aceitar = QPushButton("Aceitar")
            aceitar.clicked.connect(
                lambda _marcado=False, s=sugestao: self.aceita_a_sugerida(s)
            )
            recusar = QPushButton("Recusar")
            recusar.clicked.connect(
                lambda _marcado=False, s=sugestao: self.recusa_a_sugerida(s)
            )
            arranjo.addWidget(texto, stretch=1)
            arranjo.addWidget(aceitar)
            arranjo.addWidget(recusar)
            self.linhas_sugeridas.addWidget(linha)
            self.respostas[sugestao.tarefa] = (aceitar, recusar)

    def aceita_a_sugerida(self, sugestao: manuais.Sugestao) -> None:
        try:
            manuais.aceita(self.instalacao.repositorio, sugestao)
        except ValueError as erro:
            self.situacao.setText(f"Não marquei {sugestao.tarefa} como manual: {erro}.")
            return
        self.mostra_as_sugeridas()
        self.mostra_o_progresso()
        self.situacao.setText(
            f"{sugestao.tarefa} agora é manual: o laço a pula e ela fica para uma pessoa."
        )

    def recusa_a_sugerida(self, sugestao: manuais.Sugestao) -> None:
        manuais.recusa(self.instalacao.repositorio, sugestao)
        self.mostra_as_sugeridas()
        self.situacao.setText(f"{sugestao.tarefa} continua com o laço.")

    def pendentes_da_feature(self) -> tuple[manuais.Sugestao, ...]:
        escolhida = self.feature.currentText() or rodada.feature_apontada(
            self.instalacao.repositorio
        )
        nome = Path(escolhida).name
        return tuple(s for s in self.pendentes() if s.feature == nome)

    def confirma_sugeridas(self, pendentes: tuple[manuais.Sugestao, ...]) -> bool:
        """Iniciar sem responder e possivel, mas o laco gasta sessoes na tarefa sugerida."""
        lista = "\n".join(f"• {s.tarefa}" for s in pendentes)
        resposta = QMessageBox.question(
            self,
            "Tarefa sugerida como manual sem resposta",
            f"O claude sugeriu como manual, e você ainda não respondeu:\n{lista}\n\n"
            "Sem aceitar, o laço tenta executá-la, e cada tentativa consome o limite de uso "
            "do plano. Iniciar mesmo assim?",
        )
        return resposta == QMessageBox.StandardButton.Yes

    def mostra_o_progresso(self) -> None:
        lido = rodada.resumo(self.instalacao, self.feature.currentText())
        self.progresso.setText(lido.linha)
        self.fases.setText("\n".join(lido.fases))
        self.ver_fases.setEnabled(bool(lido.fases))
        self.lido = lido.lido
        self.mostra_o_teto()

    def mostra_o_teto(self) -> None:
        ate = self.ate.currentData()
        self.quantas.setEnabled(ate != rodada.ATE_FEATURE)
        teto = self.teto_de_iteracoes()
        self.teto.setText(f"teto de {teto} {'sessão' if teto == 1 else 'sessões'}")
        self.sobre_rodar_ate.setToolTip(rodada.explica_rodar_ate(teto))

    def teto_de_iteracoes(self) -> int:
        return rodada.teto_automatico(
            self.lido, self.ate.currentData(), self.quantas.value()
        )

    def mostra_as_fases(self, aberto: bool) -> None:
        self.fases.setVisible(aberto)
        self.ver_fases.setArrowType(
            Qt.ArrowType.DownArrow if aberto else Qt.ArrowType.RightArrow
        )

    def grava_as_tentativas(self, teto: int) -> None:
        rodada.grava_tentativas(self.instalacao, teto)
        self.situacao.setText(
            f"Uma tarefa fica bloqueada para uma pessoa olhar depois de {teto} "
            f"{'reprovação' if teto == 1 else 'reprovações'} do portão."
        )

    def showEvent(self, evento: QShowEvent) -> None:
        # A branch pode ter mudado fora da janela, e a branch dos commits na aba Regras.
        super().showEvent(evento)
        self.mostra_a_prontidao()

    def mostra_a_prontidao(self) -> prontidao.Prontidao:
        perfil = self.instalacao.perfil()
        conferida = prontidao.confere(self.instalacao.repositorio, perfil)
        self.sem_portao.setVisible(not conferida.pronta)
        self.sem_portao.setText("" if conferida.pronta else conferida.aviso())
        na_principal = prontidao.commita_na_principal(
            self.instalacao.repositorio, perfil
        )
        self.na_principal.setVisible(bool(na_principal))
        self.na_principal.setText(na_principal)
        return conferida

    def confirma_sem_portao(self, conferida: prontidao.Prontidao) -> bool:
        """Iniciar com o portao sem nada a verificar e possivel, mas nunca sem saber."""
        resposta = QMessageBox.question(
            self,
            "O portão não vai verificar nada",
            f"{conferida.aviso()}\n\nCada iteração consome o limite de uso do plano. "
            "Iniciar mesmo assim?",
        )
        return resposta == QMessageBox.StandardButton.Yes

    def explica_as_permissoes(self) -> None:
        QMessageBox.information(self, "Permissões do agente do laço", rodada.PERMISSOES)

    def mostra_o_aviso_da_espera(self) -> None:
        self.aviso_da_espera.setVisible(
            self.com_horario.isChecked() or self.retoma.isChecked()
        )

    def pedido(self) -> rodada.Pedido:
        return rodada.Pedido(
            self.feature.currentText(),
            self.teto_de_iteracoes(),
            ate=self.ate.currentData(),
            quantas=self.quantas.value(),
            iniciar_em=(
                self.horario.time().toString("HH:mm")
                if self.com_horario.isChecked()
                else ""
            ),
            espera_maxima=self.espera_maxima.value() if self.retoma.isChecked() else 0,
            retomar=self.continuar.isChecked(),
        )

    def inicia(self) -> None:
        # O perfil pode ter mudado desde que a aba abriu, pela aba Instalação ou a mão.
        conferida = self.mostra_a_prontidao()
        if not conferida.pronta and not self.confirma_sem_portao(conferida):
            return
        self.mostra_as_sugeridas()
        pendentes = self.pendentes_da_feature()
        if pendentes and not self.confirma_sugeridas(pendentes):
            return
        # A fila pode ter andado fora da janela, e o teto sai do que ainda falta nela.
        self.mostra_o_progresso()
        pedido = self.pedido()
        ambiente = QProcessEnvironment.systemEnvironment()
        for nome, valor in pedido.ambiente().items():
            ambiente.insert(nome, valor)
        self.processo.setProcessEnvironment(ambiente)
        self.decodificador = rodada.Decodificador()
        self.linhas = rodada.Linhas()
        self.saida.clear()
        self.situacao.setText(
            f"Rodando {pedido.feature or 'a feature apontada'} até "
            f"{rodada.descreve_ate(pedido.ate, pedido.quantas)}, "
            f"com teto de {pedido.iteracoes} sessões."
        )
        self.iniciar.setEnabled(False)
        self.parar.setEnabled(True)
        self.ocupado.comeca("Rodando")
        self.processo.start(pedido.programa(), pedido.argumentos(self.instalacao))

    def le_saida(self) -> None:
        pedaco = bytes(self.processo.readAllStandardOutput().data())
        texto = self.decodificador.texto(pedaco)
        self.saida.moveCursor(QTextCursor.MoveOperation.End)
        self.saida.insertPlainText(texto)
        self.saida.ensureCursorVisible()
        for linha in self.linhas.completas(texto):
            self.acompanha(linha)

    def acompanha(self, linha: str) -> None:
        """A situacao da rodada segue o que o laco diz: espera comecando, acabando, ou alem.

        O progresso da feature e relido quando o laco anuncia um commit ou um bloqueio.
        """
        if rodada.mudou_a_fila(linha):
            self.mostra_o_progresso()
        espera = rodada.espera_que_comeca(linha, datetime.now())
        if espera is not None:
            self.espera = espera
            self.conta_o_tempo()
            self.relogio.start()
        elif rodada.espera_acabou(linha):
            self.espera = None
            self.relogio.stop()
            self.situacao.setText("Rodando.")
        elif aviso := rodada.reabertura_alem(linha):
            self.situacao.setText(aviso)

    def conta_o_tempo(self) -> None:
        if self.espera is not None:
            self.situacao.setText(rodada.contagem(self.espera, datetime.now()))

    def terminou(self, saida: int, estado: QProcess.ExitStatus) -> None:
        self.ocupado.termina()
        self.mostra_o_progresso()
        self.iniciar.setEnabled(True)
        self.parar.setEnabled(False)
        self.espera = None
        self.relogio.stop()
        if estado == QProcess.ExitStatus.CrashExit:
            self.situacao.setText("O laço foi interrompido antes de terminar.")
            return
        final = f"O laço terminou com {saida}: {rodada.significado(saida)}."
        aviso = rodada.reabertura_alem(self.saida.toPlainText())
        self.situacao.setText(f"{final} {aviso}" if aviso else final)

    def interrompe(self) -> None:
        resposta = QMessageBox.question(
            self,
            "Parar o laço",
            "A sessão em andamento é cortada no meio. O trabalho dela fica na árvore e os "
            "marcadores de turno podem ficar; a próxima rodada exige a árvore limpa. Parar?",
        )
        if resposta == QMessageBox.StandardButton.Yes:
            self.processo.kill()
