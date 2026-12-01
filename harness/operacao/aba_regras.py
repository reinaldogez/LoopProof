"""A aba das regras de commit: cada regra e uma variavel de perfil, mostrada e gravada aqui.

Cada grupo de regras e uma caixa propria, que sabe se mostrar a partir do perfil e dizer o que
mudou; a aba so junta os grupos e grava o que todos mudaram de uma vez.
"""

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
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from operacao import regras_de_commit
from operacao.instalacao import Instalacao
from operacao.regras_de_commit import (
    Autoria,
    ForaDoCommit,
    Mensagem,
    Ramo,
    Tamanho,
)
from perfil import Escolha, Perfil


class GrupoMensagem(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Mensagem", parent)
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
        self.previa.setMaximumHeight(80)
        self.previa.setFont(
            QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        )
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
        formulario = QFormLayout(self)
        formulario.addRow("Formato", self.formato)
        formulario.addRow("Modelo", self.modelo)
        formulario.addRow("", self.com_id)
        formulario.addRow("Tipo por seção ou fase", self.tipos)
        formulario.addRow("Rodapés", rodapes)
        formulario.addRow("Como sai", self.previa)

    def escolhida(self) -> Mensagem:
        return Mensagem(
            formato=self.formato.currentData(),
            modelo=self.modelo.text(),
            com_id=self.com_id.isChecked(),
            tipos=tuple(self.tipos.text().split()),
            rodapes=tuple(c for c, caixa in self.rodapes.items() if caixa.isChecked()),
        )

    def mostra(self, perfil: Perfil) -> None:
        atual = Mensagem.do_perfil(perfil)
        self.formato.setCurrentIndex(self.formato.findData(atual.formato))
        self.modelo.setText(atual.modelo)
        self.com_id.setChecked(atual.com_id)
        self.tipos.setText(" ".join(atual.tipos))
        for chave, caixa in self.rodapes.items():
            caixa.setChecked(chave in atual.rodapes)
        self.atualiza_previa()

    def mudancas(self, perfil: Perfil) -> dict[str, Escolha]:
        return regras_de_commit.mudancas(Mensagem.do_perfil(perfil), self.escolhida())

    def atualiza_previa(self) -> None:
        escolhida = self.escolhida()
        self.modelo.setEnabled(escolhida.formato == "modelo")
        self.com_id.setEnabled(escolhida.formato != "modelo")
        self.tipos.setEnabled(escolhida.formato == "conventional")
        self.previa.setPlainText(regras_de_commit.exemplo(escolhida))


class GrupoAutoria(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Autor e assinatura", parent)
        self.nome = QLineEdit()
        self.nome.setPlaceholderText("vazio herda o git config de quem roda")
        self.email = QLineEdit()
        self.email.setPlaceholderText("vazio herda o git config de quem roda")
        self.assinatura = QComboBox()
        for chave, rotulo in regras_de_commit.ROTULOS_DA_ASSINATURA.items():
            self.assinatura.addItem(rotulo, chave)
        aviso = QLabel(
            "Com assinatura, o laço confere antes da rodada que ela funciona sem pedir "
            "senha: o portão commita de dentro de um gancho, sem terminal."
        )
        aviso.setWordWrap(True)
        formulario = QFormLayout(self)
        formulario.addRow("Nome do autor", self.nome)
        formulario.addRow("E-mail do autor", self.email)
        formulario.addRow("Assinatura", self.assinatura)
        formulario.addRow("", aviso)

    def mostra(self, perfil: Perfil) -> None:
        atual = Autoria.do_perfil(perfil)
        self.nome.setText(atual.nome)
        self.email.setText(atual.email)
        self.assinatura.setCurrentIndex(self.assinatura.findData(atual.assinatura))

    def mudancas(self, perfil: Perfil) -> dict[str, Escolha]:
        escolhida = Autoria(
            self.nome.text(), self.email.text(), self.assinatura.currentData()
        )
        return regras_de_commit.mudancas_de_autoria(
            Autoria.do_perfil(perfil), escolhida
        )


class GrupoRamo(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Branch e push", parent)
        self.modo = QComboBox()
        for chave, rotulo in regras_de_commit.ROTULOS_DA_BRANCH.items():
            self.modo.addItem(rotulo, chave)
        self.protegidas = QLineEdit()
        self.protegidas.setPlaceholderText("main master release/*")
        self.push = QComboBox()
        for chave, rotulo in regras_de_commit.ROTULOS_DO_PUSH.items():
            self.push.addItem(rotulo, chave)
        self.remoto = QLineEdit()
        aviso = QLabel(
            "Em branch protegida o laço não começa a rodada, e o push nunca vai para ela. "
            "Push é sair da máquina: fica desligado salvo escolha explícita."
        )
        aviso.setWordWrap(True)
        formulario = QFormLayout(self)
        formulario.addRow("Branch dos commits", self.modo)
        formulario.addRow("Branches protegidas", self.protegidas)
        formulario.addRow("Push", self.push)
        formulario.addRow("Remoto", self.remoto)
        formulario.addRow("", aviso)

    def mostra(self, perfil: Perfil) -> None:
        atual = Ramo.do_perfil(perfil)
        self.modo.setCurrentIndex(self.modo.findData(atual.modo))
        self.protegidas.setText(" ".join(atual.protegidas))
        self.push.setCurrentIndex(self.push.findData(atual.push))
        self.remoto.setText(atual.remoto)

    def mudancas(self, perfil: Perfil) -> dict[str, Escolha]:
        escolhido = Ramo(
            self.modo.currentData(),
            tuple(self.protegidas.text().split()),
            self.push.currentData(),
            self.remoto.text(),
        )
        return regras_de_commit.mudancas_de_ramo(Ramo.do_perfil(perfil), escolhido)


class GrupoTamanho(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Tamanho máximo do commit de uma tarefa", parent)
        self.arquivos = _teto()
        self.linhas = _teto()
        aviso = QLabel(
            "Acima disso o portão retém e conta tentativa, com a lista do que entrou: é a "
            "trava contra o agente que reescreve o repositório numa tarefa pequena."
        )
        aviso.setWordWrap(True)
        formulario = QFormLayout(self)
        formulario.addRow("Arquivos", self.arquivos)
        formulario.addRow("Linhas acrescentadas e removidas", self.linhas)
        formulario.addRow("", aviso)

    def mostra(self, perfil: Perfil) -> None:
        atual = Tamanho.do_perfil(perfil)
        self.arquivos.setValue(atual.arquivos)
        self.linhas.setValue(atual.linhas)

    def mudancas(self, perfil: Perfil) -> dict[str, Escolha]:
        escolhido = Tamanho(self.arquivos.value(), self.linhas.value())
        return regras_de_commit.mudancas_de_tamanho(
            Tamanho.do_perfil(perfil), escolhido
        )


class GrupoForaDoCommit(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("O que nunca entra no commit", parent)
        self.ignoravel = QLineEdit()
        self.excluir = QLineEdit()
        aviso = QLabel(
            "Ignorável: saída de compilação e afins, que nunca entra no commit de uma tarefa "
            "nem suja a árvore para o laço; o estado do harness e do Spec Kit já fica de fora "
            "sempre. Exclusão local: linhas a mais no .git/info/exclude, que escondem o "
            "arquivo do git nesta máquina — nunca esconda o que o time versiona. A exclusão "
            "só vale depois de reinstalar o harness, que é quem a escreve."
        )
        aviso.setWordWrap(True)
        formulario = QFormLayout(self)
        formulario.addRow("Ignorável", self.ignoravel)
        formulario.addRow("Exclusão local", self.excluir)
        formulario.addRow("", aviso)

    def mostra(self, perfil: Perfil) -> None:
        atual = ForaDoCommit.do_perfil(perfil)
        self.ignoravel.setText(" ".join(atual.ignoravel))
        self.excluir.setText(" ".join(atual.excluir))

    def mudancas(self, perfil: Perfil) -> dict[str, Escolha]:
        escolhido = ForaDoCommit(
            tuple(self.ignoravel.text().split()), tuple(self.excluir.text().split())
        )
        return regras_de_commit.mudancas_fora_do_commit(
            ForaDoCommit.do_perfil(perfil), escolhido
        )


class GrupoSoLaco(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Quem commita no modo só o laço", parent)
        self.quem = QComboBox()
        for chave, rotulo in regras_de_commit.ROTULOS_DE_QUEM_COMMITA.items():
            self.quem.addItem(rotulo, chave)
        aviso = QLabel(
            "Com a extensão, o laço deixa de exigir o auto-commit dela desligado e confere "
            "que cada sessão deixou um commit só, com o [X] da tarefa. Só vale com o portão "
            "desligado, na aba Rodar."
        )
        aviso.setWordWrap(True)
        formulario = QFormLayout(self)
        formulario.addRow("Quem commita", self.quem)
        formulario.addRow("", aviso)

    def mostra(self, perfil: Perfil) -> None:
        self.quem.setCurrentIndex(self.quem.findData(perfil.so_laco_commit))

    def mudancas(self, perfil: Perfil) -> dict[str, Escolha]:
        return regras_de_commit.mudancas_de_quem_commita(
            perfil.so_laco_commit, self.quem.currentData()
        )


def _teto() -> QSpinBox:
    campo = QSpinBox()
    campo.setRange(0, 100000)
    campo.setSpecialValueText("sem teto")
    return campo


class AbaRegras(QWidget):
    def __init__(self, instalacao: Instalacao, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.instalacao = instalacao
        self.mensagem = GrupoMensagem()
        self.autoria = GrupoAutoria()
        self.ramo = GrupoRamo()
        self.tamanho = GrupoTamanho()
        self.fora = GrupoForaDoCommit()
        self.so_laco = GrupoSoLaco()
        self.grupos = (
            self.mensagem,
            self.autoria,
            self.ramo,
            self.tamanho,
            self.fora,
            self.so_laco,
        )
        self.situacao = QLabel()
        self.situacao.setWordWrap(True)

        gravar = QPushButton("Gravar no perfil")
        gravar.clicked.connect(self.grava)
        conferir = QPushButton(
            "Conferir a mensagem com o gancho commit-msg do repositório"
        )
        conferir.clicked.connect(self.confere_com_o_gancho)
        aviso = QLabel(
            "Quem commita é sempre o portão, ou o laço com o portão desligado: as regras dizem "
            "como, nunca abrem outro caminho de commit. Com o portão desligado, o rodapé "
            '"Portao: desligado" entra sempre.'
        )
        aviso.setWordWrap(True)

        coluna = QVBoxLayout(self)
        for grupo in self.grupos:
            coluna.addWidget(grupo)
        coluna.addWidget(conferir)
        coluna.addWidget(gravar)
        coluna.addWidget(aviso)
        coluna.addWidget(self.situacao)
        coluna.addStretch()
        self.recarrega()

    def recarrega(self) -> None:
        perfil = self.instalacao.perfil()
        for grupo in self.grupos:
            grupo.mostra(perfil)

    def confere_com_o_gancho(self) -> None:
        """A mensagem escolhida, antes de gravar, contra o gancho do repositorio."""
        self.situacao.setText(
            regras_de_commit.confere_com_o_gancho(
                self.instalacao.repositorio, self.mensagem.escolhida()
            )
        )

    def grava(self) -> None:
        perfil = self.instalacao.perfil()
        try:
            novas = {
                nome: valor
                for grupo in self.grupos
                for nome, valor in grupo.mudancas(perfil).items()
            }
        except ValueError as erro:
            self.situacao.setText(f"Não gravado: {erro}.")
            return
        if not novas:
            self.situacao.setText("Nada mudou.")
            return
        self.instalacao.grava(novas)
        self.recarrega()
        self.situacao.setText("Gravado: " + ", ".join(novas))
