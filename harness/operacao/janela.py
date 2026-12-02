"""A janela principal da tela de operacao: uma aba por opcao."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMainWindow, QScrollArea, QTabWidget, QWidget

from operacao import preparo
from operacao.aba_auditoria import AbaAuditoria
from operacao.aba_modelos import AbaModelos
from operacao.aba_regras import AbaRegras
from operacao.aba_rodar import AbaRodar
from operacao.aba_tarefas import AbaTarefas
from operacao.instalacao import Instalacao, acha


class Janela(QMainWindow):
    def __init__(
        self, instalacao: Instalacao, aviso: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"LoopProof — {instalacao.repositorio.name}")
        self.resize(960, 640)
        abas = QTabWidget()
        self.rodar = AbaRodar(instalacao)
        if aviso:
            self.rodar.recebe_aviso(aviso)
        abas.addTab(self.rodar, "Rodar")
        abas.addTab(AbaTarefas(instalacao), "Tarefas")
        abas.addTab(AbaModelos(instalacao), "Modelos")
        abas.addTab(_rolavel(AbaRegras(instalacao)), "Regras de commit")
        abas.addTab(AbaAuditoria(instalacao), "Auditoria")
        # Atualizar e reinstalar sao do pacote e do clone, que trazem o instalador; a copia
        # instalada no repositorio nao o traz, e a aba que o importa nem pode ser carregada
        # ali.
        if preparo.instalador() is not None:
            from operacao.aba_instalar import AbaInstalar

            instalar = AbaInstalar(instalacao.repositorio)
            instalar.instalado.connect(self._volta_ao_rodar)
            abas.addTab(_rolavel(instalar), "Instalação")
        self.abas = abas
        self.setCentralWidget(abas)

    def _volta_ao_rodar(self, _raiz: Path, aviso: str) -> None:
        """Depois de reinstalar, a aba Rodar rele o perfil novo e mostra o que o clique disse."""
        self.abas.setCurrentWidget(self.rodar)
        self.rodar.recebe_aviso(aviso)


class JanelaDeInstalacao(QMainWindow):
    """A janela aberta fora de um repositorio instalado: so a aba de instalar."""

    def __init__(
        self, inicial: Path | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("LoopProof — instalar")
        self.resize(960, 720)
        from operacao.aba_instalar import AbaInstalar

        self.seguinte: Janela | None = None
        aba = AbaInstalar(inicial)
        aba.instalado.connect(self._abre_a_operacao)
        self.setCentralWidget(_rolavel(aba))

    def _abre_a_operacao(self, raiz: Path, aviso: str) -> None:
        instalacao = acha(raiz)
        if instalacao is None:
            return
        self.seguinte = Janela(instalacao, aviso)
        self.seguinte.show()
        self.close()


def _rolavel(conteudo: QWidget) -> QScrollArea:
    """A aba que cresce com cada regra cabe em qualquer tela: rola em vez de espremer."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(conteudo)
    return area
