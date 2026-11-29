"""A janela principal da tela de operacao: uma aba por opcao."""

from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QScrollArea, QTabWidget, QWidget

from operacao.aba_modelos import AbaModelos
from operacao.aba_regras import AbaRegras
from operacao.aba_rodar import AbaRodar
from operacao.aba_tarefas import AbaTarefas
from operacao.instalacao import Instalacao


class Janela(QMainWindow):
    def __init__(self, instalacao: Instalacao, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"LoopProof — {instalacao.repositorio.name}")
        self.resize(960, 640)
        abas = QTabWidget()
        abas.addTab(AbaRodar(instalacao), "Rodar")
        abas.addTab(AbaTarefas(instalacao), "Tarefas")
        abas.addTab(AbaModelos(instalacao), "Modelos")
        abas.addTab(_rolavel(AbaRegras(instalacao)), "Regras de commit")
        self.setCentralWidget(abas)


def _rolavel(conteudo: QWidget) -> QScrollArea:
    """A aba que cresce com cada regra cabe em qualquer tela: rola em vez de espremer."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(conteudo)
    return area
