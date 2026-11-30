"""O sinal de que algo demorado esta rodando: uma barra animada e o tempo que ja passou.

Sem ele, entre o clique e o fim de uma auditoria, de uma rodada ou de uma instalacao, a janela
fica parada, e quem opera nao sabe se ela travou, se ja acabou ou se ainda esta trabalhando.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QWidget


def decorrido(segundos: float) -> str:
    """`0:42`, `12:05`, `1:02:03`: o relogio de quem espera, sem casa decimal."""
    total = int(segundos)
    horas, resto = divmod(total, 3600)
    minutos, segundos_ = divmod(resto, 60)
    if horas:
        return f"{horas}:{minutos:02d}:{segundos_:02d}"
    return f"{minutos}:{segundos_:02d}"


class Ocupado(QWidget):
    """Escondido em repouso; `comeca` mostra a barra e o relogio, `termina` os esconde."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.barra = QProgressBar()
        # Sem minimo e maximo, a barra fica em movimento continuo: o fim nao e conhecido.
        self.barra.setRange(0, 0)
        self.barra.setMaximumWidth(160)
        self.barra.setMaximumHeight(14)
        self.barra.setTextVisible(False)
        self.texto = QLabel()
        self.inicio = 0.0
        self.o_que = ""
        self.relogio = QTimer(self)
        self.relogio.setInterval(1000)
        self.relogio.timeout.connect(self.atualiza)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.addWidget(self.barra)
        linha.addWidget(self.texto)
        linha.addStretch()
        self.hide()

    def comeca(self, o_que: str) -> None:
        self.o_que = o_que
        self.inicio = time.monotonic()
        self.atualiza()
        self.relogio.start()
        self.show()

    def termina(self) -> None:
        self.relogio.stop()
        self.hide()

    def atualiza(self) -> None:
        self.texto.setText(f"{self.o_que}… {decorrido(time.monotonic() - self.inicio)}")
