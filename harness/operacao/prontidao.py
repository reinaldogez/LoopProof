"""Se o portao instalado vai verificar alguma coisa, conferido antes de a janela dizer pronto.

O portao nao passa nada por omissao, mas ha dois perfis em que ele nao verifica nada e a
rodada so descobre isso depois de gastar uma sessao: sem solution nem projeto .NET ele libera o
turno sem commit, e sem suite declarada ele retem todo turno. A conferencia usa o mesmo
`acha_alvo` do portao, para que a janela e o portao nunca discordem sobre o que ha para
compilar.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import ramo
from perfil import Perfil
from portao import acha_alvo

PRINCIPAIS = ("main", "master")

SEM_ALVO = (
    "Não achei solution nem projeto .NET neste repositório, e o portão hoje só sabe compilar "
    "e testar .NET. Sem eles, ele libera cada turno sem verificar nada e sem commitar, e o "
    "laço para na primeira iteração sem commit, depois de gastar a sessão. Se uma tarefa da "
    "fila cria a solution, o portão passa a verificar a partir dela."
)
SEM_SUITE = (
    "O perfil não declara suíte de teste, e o portão retém todo turno até ela ser declarada "
    "em PERFIL_SUITES, ou até PERFIL_SUITES_MODO=nenhuma dizer que o repositório ainda não "
    "tem teste."
)


@dataclass(frozen=True)
class Prontidao:
    """Os motivos pelos quais o portao nao vai verificar nada; vazio quando vai."""

    motivos: tuple[str, ...] = ()

    @property
    def pronta(self) -> bool:
        return not self.motivos

    def aviso(self) -> str:
        return "O portão não vai verificar nada:\n" + "\n".join(
            f"• {motivo}" for motivo in self.motivos
        )


def commita_na_principal(raiz: Path, perfil: Perfil) -> str:
    """O aviso de que o laco vai commitar direto na branch principal; vazio quando nao vai.

    A principal e `main`, `master` ou a que o HEAD do remoto do push aponta. Branch protegida
    nao avisa aqui: nela a rodada nem comeca, e o proprio laco diz por que.
    """
    if perfil.branch != "atual":
        return ""
    nome = ramo.atual(raiz)
    if not nome or ramo.protegida(nome, perfil.branches_protegidas):
        return ""
    principais = {*PRINCIPAIS, ramo.principal_do_remoto(raiz, perfil.push_remoto)}
    if nome not in principais:
        return ""
    return (
        f"O laço vai commitar direto na {nome}, a branch em que o repositório está. Para ele "
        "commitar numa branch própria e você levar o trabalho por pull request, troque a "
        "branch dos commits na aba Regras de commit."
    )


def suites_ausentes(raiz: Path, perfil: Perfil) -> list[str]:
    return [suite for suite in perfil.suites if not (raiz / suite).is_file()]


def confere(raiz: Path, perfil: Perfil) -> Prontidao:
    """O que impede o portao de verificar, lido como o portao leria.

    No modo so o laco o portao nao roda por escolha do time, que ja e avisada ao lado dela.
    """
    if perfil.so_laco:
        return Prontidao()
    motivos: list[str] = []
    if acha_alvo(raiz, perfil.alvo) is None:
        motivos.append(SEM_ALVO)
    if perfil.suites_modo != "nenhuma":
        if not perfil.suites:
            motivos.append(SEM_SUITE)
        elif ausentes := suites_ausentes(raiz, perfil):
            motivos.append(
                "Suíte declarada no perfil que não existe no disco: "
                + ", ".join(ausentes)
                + ". O portão retém todo turno até o perfil apontar a suíte certa."
            )
    return Prontidao(tuple(motivos))
