"""A aba das regras de commit: cada regra e uma variavel de perfil, mostrada e gravada aqui."""

from __future__ import annotations

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from operacao import regras_de_commit
from operacao.instalacao import Instalacao
from operacao.regras_de_commit import Mensagem


class AbaRegras(QWidget):
    def __init__(self, instalacao: Instalacao, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.instalacao = instalacao

        self.formato = QComboBox()
        for chave, rotulo in regras_de_commit.ROTULOS_DO_FORMATO.items():
            self.formato.addItem(rotulo, chave)
        self.modelo = QLineEdit()
        self.modelo.setPlaceholderText(
            "{id} {titulo} — campos: id, titulo, feature, historia, fase"
        )
        self.com_id = QCheckBox("Pôr o id da tarefa no título")
        self.tipos = QLineEdit()
        self.tipos.setPlaceholderText("Tests=test Setup=chore *=feat")
        self.rodapes = {
            chave: QCheckBox(rotulo)
            for chave, rotulo in regras_de_commit.ROTULOS_DOS_RODAPES.items()
        }
        self.previa = QPlainTextEdit()
        self.previa.setReadOnly(True)
        self.previa.setMaximumHeight(90)
        self.previa.setFont(
            QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        )
        self.situacao = QLabel()
        self.situacao.setWordWrap(True)

        for sinal in (
            self.formato.currentIndexChanged,
            self.modelo.textChanged,
            self.com_id.toggled,
            self.tipos.textChanged,
            *(caixa.toggled for caixa in self.rodapes.values()),
        ):
            sinal.connect(self.atualiza_previa)

        rodapes = QHBoxLayout()
        for caixa in self.rodapes.values():
            rodapes.addWidget(caixa)
        rodapes.addStretch()

        formulario = QFormLayout()
        formulario.addRow("Formato", self.formato)
        formulario.addRow("Modelo", self.modelo)
        formulario.addRow("", self.com_id)
        formulario.addRow("Tipo por seção ou fase", self.tipos)
        formulario.addRow("Rodapés", rodapes)
        formulario.addRow("Como sai", self.previa)
        mensagem = QGroupBox("Mensagem")
        mensagem.setLayout(formulario)

        gravar = QPushButton("Gravar no perfil")
        gravar.clicked.connect(self.grava)
        aviso = QLabel(
            "Quem commita é sempre o portão, ou o laço com o portão desligado: as regras dizem "
            "como, nunca abrem outro caminho de commit. Com o portão desligado, o rodapé "
            '"Portao: desligado" entra sempre.'
        )
        aviso.setWordWrap(True)

        coluna = QVBoxLayout(self)
        coluna.addWidget(mensagem)
        coluna.addWidget(gravar)
        coluna.addWidget(aviso)
        coluna.addWidget(self.situacao)
        coluna.addStretch()
        self.recarrega()

    def escolhida(self) -> Mensagem:
        return Mensagem(
            formato=self.formato.currentData(),
            modelo=self.modelo.text(),
            com_id=self.com_id.isChecked(),
            tipos=tuple(self.tipos.text().split()),
            rodapes=tuple(c for c, caixa in self.rodapes.items() if caixa.isChecked()),
        )

    def recarrega(self) -> None:
        atual = Mensagem.do_perfil(self.instalacao.perfil())
        self.formato.setCurrentIndex(self.formato.findData(atual.formato))
        self.modelo.setText(atual.modelo)
        self.com_id.setChecked(atual.com_id)
        self.tipos.setText(" ".join(atual.tipos))
        for chave, caixa in self.rodapes.items():
            caixa.setChecked(chave in atual.rodapes)
        self.atualiza_previa()

    def atualiza_previa(self) -> None:
        escolhida = self.escolhida()
        self.modelo.setEnabled(escolhida.formato == "modelo")
        self.com_id.setEnabled(escolhida.formato != "modelo")
        self.tipos.setEnabled(escolhida.formato == "conventional")
        self.previa.setPlainText(regras_de_commit.exemplo(escolhida))

    def grava(self) -> None:
        atual = Mensagem.do_perfil(self.instalacao.perfil())
        novas = regras_de_commit.mudancas(atual, self.escolhida())
        if not novas:
            self.situacao.setText("Nada mudou.")
            return
        self.instalacao.grava(novas)
        self.recarrega()
        self.situacao.setText("Gravado: " + ", ".join(novas))
