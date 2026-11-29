"""A aba em que quem opera escolhe o modelo de cada ferramenta."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from operacao import modelos
from operacao.instalacao import Instalacao


class AbaModelos(QWidget):
    def __init__(self, instalacao: Instalacao, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.instalacao = instalacao
        self.campos: dict[str, QComboBox] = {}
        self.situacao = QLabel()
        self.situacao.setWordWrap(True)

        formulario = QFormLayout()
        for ferramenta in modelos.ferramentas(instalacao.perfil()):
            campo = QComboBox()
            campo.setEditable(True)
            campo.addItems(modelos.MODELOS_CONHECIDOS)
            self.campos[ferramenta.variavel] = campo
            formulario.addRow(ferramenta.rotulo, campo)

        gravar = QPushButton("Gravar no perfil")
        gravar.clicked.connect(self.grava)

        aviso = QLabel(
            "Vale a partir da próxima iteração do laço. O perfil instalado guarda a escolha "
            "num bloco próprio, no fim do arquivo; editar o perfil à mão tem o mesmo efeito."
        )
        aviso.setWordWrap(True)

        coluna = QVBoxLayout(self)
        coluna.addLayout(formulario)
        coluna.addWidget(gravar)
        coluna.addWidget(aviso)
        coluna.addWidget(self.situacao)
        coluna.addStretch()
        self.recarrega()

    def recarrega(self) -> None:
        """Mostra o que o perfil instalado da a cada ferramenta agora."""
        for ferramenta in modelos.ferramentas(self.instalacao.perfil()):
            self.campos[ferramenta.variavel].setCurrentText(ferramenta.modelo)

    def grava(self) -> None:
        atuais = modelos.ferramentas(self.instalacao.perfil())
        escolhidos = {nome: campo.currentText() for nome, campo in self.campos.items()}
        novas = modelos.mudancas(atuais, escolhidos)
        if not novas:
            self.situacao.setText("Nada mudou.")
            return
        self.instalacao.grava(novas)
        self.recarrega()
        self.situacao.setText(
            "Gravado: "
            + ", ".join(f"{nome} = {valor}" for nome, valor in novas.items())
        )
