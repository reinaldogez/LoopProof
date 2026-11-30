"""A janela principal da tela de operacao: uma aba por opcao."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMainWindow, QScrollArea, QTabWidget, QWidget

from operacao import preparo
from operacao.aba_auditoria import AbaAuditoria
from operacao.aba_instalar import AbaInstalar
from operacao.aba_modelos import AbaModelos
from operacao.aba_regras import AbaRegras
from operacao.aba_rodar import AbaRodar
from operacao.aba_tarefas import AbaTarefas
from operacao.instalacao import Instalacao, acha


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
        abas.addTab(AbaAuditoria(instalacao), "Auditoria")
        # Atualizar e reinstalar sao do pacote e do clone, que trazem o instalador; a copia
        # instalada no repositorio nao o traz.
        if preparo.instalador() is not None:
            abas.addTab(_rolavel(AbaInstalar(instalacao.repositorio)), "Instalação")
        self.setCentralWidget(abas)


class JanelaDeInstalacao(QMainWindow):
    """A janela aberta fora de um repositorio instalado: so a aba de instalar."""

    def __init__(
        self, inicial: Path | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("LoopProof — instalar")
        self.resize(960, 720)
        self.seguinte: Janela | None = None
        aba = AbaInstalar(inicial)
        aba.instalado.connect(self._abre_a_operacao)
        self.setCentralWidget(_rolavel(aba))

    def _abre_a_operacao(self, raiz: Path) -> None:
        instalacao = acha(raiz)
        if instalacao is None:
            return
        self.seguinte = Janela(instalacao)
        self.seguinte.show()
        self.close()


def _rolavel(conteudo: QWidget) -> QScrollArea:
    """A aba que cresce com cada regra cabe em qualquer tela: rola em vez de espremer."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(conteudo)
    return area
