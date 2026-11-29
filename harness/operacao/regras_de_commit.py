"""As regras de commit vistas pela tela: o que o perfil diz hoje e o que gravar quando muda."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import mensagem as mensagem_do_commit
from mensagem import FORMATOS, Regras, gancho_de_mensagem, paragrafos
from perfil import Escolha, Perfil
from tarefas import le_fila

ROTULOS_DO_FORMATO = {
    "titulo": "Título da tarefa",
    "conventional": "Conventional Commits",
    "modelo": "Modelo livre",
}
ROTULOS_DOS_RODAPES = {"tarefa": "Tarefa: T003", "sessao": "Sessao: <id da sessão>"}

# A tarefa com que a tela mostra como a mensagem vai sair, antes de gravar.
EXEMPLO_DE_FILA = """\
# Tasks: Exemplo

## Phase 3: User Story 1 - Somar (Priority: P1)

### Tests for User Story 1

- [ ] T003 [P] [US1] Escrever o teste `DeveSomar` em tests/SomaTests.cs
"""


@dataclass(frozen=True)
class Mensagem:
    formato: str
    modelo: str
    com_id: bool
    tipos: tuple[str, ...]
    rodapes: tuple[str, ...]

    @classmethod
    def do_perfil(cls, perfil: Perfil) -> Mensagem:
        regras = perfil.commit
        return cls(
            regras.formato, regras.modelo, regras.com_id, regras.tipos, regras.rodapes
        )

    def regras(self) -> Regras:
        return Regras(
            formato=self.formato,
            modelo=self.modelo or "{titulo}",
            com_id=self.com_id,
            tipos=self.tipos,
            rodapes=self.rodapes,
        )


def mudancas(atual: Mensagem, escolhida: Mensagem) -> dict[str, Escolha]:
    """So as variaveis que mudaram, no formato que o bloco de escolhas do perfil grava."""
    if escolhida.formato not in FORMATOS:
        raise ValueError(f"formato desconhecido: {escolhida.formato}")
    novas: dict[str, Escolha] = {}
    if escolhida.formato != atual.formato:
        novas["PERFIL_COMMIT_FORMATO"] = escolhida.formato
    if escolhida.modelo.strip() and escolhida.modelo != atual.modelo:
        novas["PERFIL_COMMIT_MODELO"] = escolhida.modelo
    if escolhida.com_id != atual.com_id:
        novas["PERFIL_COMMIT_ID"] = "1" if escolhida.com_id else "0"
    if escolhida.tipos and escolhida.tipos != atual.tipos:
        novas["PERFIL_COMMIT_TIPOS"] = escolhida.tipos
    if escolhida.rodapes != atual.rodapes:
        novas["PERFIL_COMMIT_RODAPES"] = escolhida.rodapes
    return novas


ROTULOS_DA_ASSINATURA = {
    "herda": "Herda o git config",
    "nunca": "Nunca assinar",
    "exigir": "Exigir assinatura",
}


@dataclass(frozen=True)
class Autoria:
    nome: str
    email: str
    assinatura: str

    @classmethod
    def do_perfil(cls, perfil: Perfil) -> Autoria:
        regras = perfil.commit
        return cls(regras.autor_nome, regras.autor_email, regras.assinatura)


def mudancas_de_autoria(atual: Autoria, escolhida: Autoria) -> dict[str, Escolha]:
    """O nome e o e-mail vao juntos, os dois preenchidos ou os dois vazios."""
    nome, email = escolhida.nome.strip(), escolhida.email.strip()
    if bool(nome) != bool(email):
        raise ValueError(
            "preencha o nome e o e-mail juntos, ou deixe os dois vazios para herdar"
        )
    novas: dict[str, Escolha] = {}
    if (nome, email) != (atual.nome, atual.email):
        novas["PERFIL_COMMIT_AUTOR_NOME"] = nome
        novas["PERFIL_COMMIT_AUTOR_EMAIL"] = email
    if escolhida.assinatura != atual.assinatura:
        novas["PERFIL_COMMIT_ASSINATURA"] = escolhida.assinatura
    return novas


ROTULOS_DA_BRANCH = {
    "atual": "A branch atual",
    "feature": "Uma por feature (laco/<feature>)",
    "rodada": "Uma por rodada (laco/<feature>/<carimbo>)",
}
ROTULOS_DO_PUSH = {"nunca": "Nunca", "fim-da-rodada": "Ao fim da rodada"}


@dataclass(frozen=True)
class Ramo:
    modo: str
    protegidas: tuple[str, ...]
    push: str
    remoto: str

    @classmethod
    def do_perfil(cls, perfil: Perfil) -> Ramo:
        return cls(
            perfil.branch, perfil.branches_protegidas, perfil.push, perfil.push_remoto
        )


def mudancas_de_ramo(atual: Ramo, escolhido: Ramo) -> dict[str, Escolha]:
    novas: dict[str, Escolha] = {}
    if escolhido.modo != atual.modo:
        novas["PERFIL_COMMIT_BRANCH"] = escolhido.modo
    if escolhido.protegidas != atual.protegidas:
        novas["PERFIL_BRANCHES_PROTEGIDAS"] = escolhido.protegidas
    if escolhido.push != atual.push:
        novas["PERFIL_PUSH"] = escolhido.push
    remoto = escolhido.remoto.strip() or "origin"
    if remoto != atual.remoto:
        novas["PERFIL_PUSH_REMOTO"] = remoto
    return novas


@dataclass(frozen=True)
class Tamanho:
    arquivos: int
    linhas: int

    @classmethod
    def do_perfil(cls, perfil: Perfil) -> Tamanho:
        return cls(perfil.commit_max_arquivos, perfil.commit_max_linhas)


def mudancas_de_tamanho(atual: Tamanho, escolhido: Tamanho) -> dict[str, Escolha]:
    novas: dict[str, Escolha] = {}
    if escolhido.arquivos != atual.arquivos:
        novas["PERFIL_COMMIT_MAX_ARQUIVOS"] = str(escolhido.arquivos)
    if escolhido.linhas != atual.linhas:
        novas["PERFIL_COMMIT_MAX_LINHAS"] = str(escolhido.linhas)
    return novas


@dataclass(frozen=True)
class ForaDoCommit:
    ignoravel: tuple[str, ...]
    excluir: tuple[str, ...]

    @classmethod
    def do_perfil(cls, perfil: Perfil) -> ForaDoCommit:
        return cls(perfil.ignoravel, perfil.excluir)


def mudancas_fora_do_commit(
    atual: ForaDoCommit, escolhido: ForaDoCommit
) -> dict[str, Escolha]:
    novas: dict[str, Escolha] = {}
    if escolhido.ignoravel != atual.ignoravel:
        novas["PERFIL_IGNORAVEL"] = escolhido.ignoravel
    if escolhido.excluir != atual.excluir:
        novas["PERFIL_EXCLUIR"] = escolhido.excluir
    return novas


ROTULOS_DE_QUEM_COMMITA = {
    "laco": "O laço (o padrão)",
    "extensao-git": "A extensão git do Spec Kit",
}


def mudancas_de_quem_commita(atual: str, escolhido: str) -> dict[str, Escolha]:
    return {} if escolhido == atual else {"PERFIL_SO_LACO_COMMIT": escolhido}


def confere_com_o_gancho(raiz: Path, mensagem: Mensagem) -> str:
    """O que o `commit-msg` do repositorio diria da mensagem escolhida, na tarefa de exemplo."""
    if gancho_de_mensagem(raiz) is None:
        return "O repositório não tem gancho commit-msg: qualquer formato é aceito."
    tarefa = le_fila(EXEMPLO_DE_FILA).tarefa("T003")
    assert tarefa is not None
    motivo = mensagem_do_commit.confere_com_o_gancho(
        mensagem.regras(), raiz, tarefa, "001-exemplo"
    )
    return (
        f"Recusada: {motivo}." if motivo else "O gancho commit-msg aceita este formato."
    )


def exemplo(mensagem: Mensagem) -> str:
    """Como sai a mensagem de uma tarefa de teste de exemplo, com os rodapes pedidos."""
    tarefa = le_fila(EXEMPLO_DE_FILA).tarefa("T003")
    assert tarefa is not None
    return "\n\n".join(
        paragrafos(tarefa, mensagem.regras(), "001-exemplo", "<id da sessão>")
    )
