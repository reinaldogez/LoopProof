"""A mensagem do commit de uma tarefa, pelas regras que o perfil declara.

Quem commita e sempre o portao, ou o laco quando o portao esta desligado; as regras dizem so
como a mensagem sai. Elas importam alem de gosto: um time com gancho `commit-msg` que exige um
formato recusaria a mensagem fora dele, e a tarefa bloquearia em tres tentativas sem defeito
nenhum no codigo.

Tres formatos:
  * `titulo` — a descricao da tarefa, como o `tasks.md` a escreve (o padrao);
  * `conventional` — `tipo: descricao`, com o tipo tirado de uma tabela por fase ou secao;
  * `modelo` — um texto livre com os campos `{id}`, `{titulo}`, `{feature}`, `{historia}` e
    `{fase}`.

Os rodapes vao num paragrafo proprio, no formato de trailer do git, para quem le o historico
achar a tarefa e a sessao de cada commit.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from tarefas import Tarefa

FORMATOS = ("titulo", "conventional", "modelo")
RODAPES = ("tarefa", "sessao")
RODAPE_SEM_PORTAO = "Portao: desligado"
# A ordem conta: a primeira chave contida na secao ou na fase da tarefa da o tipo, e `*` vale
# para todas. Tarefa de teste vive na secao "Tests for User Story N"; preparacao, na fase
# "Setup".
TIPOS_PADRAO = ("Tests=test", "Setup=chore", "*=feat")


class _CamposConhecidos(dict[str, str]):
    """Campo que o modelo cita e que nao existe fica escrito como esta, e nao derruba o commit."""

    def __missing__(self, chave: str) -> str:
        return "{" + chave + "}"


@dataclass(frozen=True)
class Regras:
    formato: str = "titulo"
    modelo: str = "{titulo}"
    com_id: bool = False
    tipos: tuple[str, ...] = TIPOS_PADRAO
    rodapes: tuple[str, ...] = ()


def tipo(tarefa: Tarefa, tipos: tuple[str, ...]) -> str:
    """O tipo do Conventional Commits pela primeira regra que casa com a secao ou a fase."""
    onde = f"{tarefa.secao or ''} {tarefa.fase}".casefold()
    for regra in tipos:
        chave, igual, valor = regra.partition("=")
        if not igual:
            continue
        if chave == "*" or chave.casefold() in onde:
            return valor
    return "feat"


def titulo(tarefa: Tarefa, regras: Regras, feature: str) -> str:
    if regras.formato == "modelo":
        campos = _CamposConhecidos(
            id=tarefa.id,
            titulo=tarefa.descricao,
            feature=feature,
            historia=tarefa.historia or "",
            fase=tarefa.fase,
        )
        return regras.modelo.format_map(campos)
    corpo = f"{tarefa.id} {tarefa.descricao}" if regras.com_id else tarefa.descricao
    if regras.formato == "conventional":
        return f"{tipo(tarefa, regras.tipos)}: {corpo}"
    return corpo


def rodapes(tarefa: Tarefa, regras: Regras, sessao: str, sem_portao: bool) -> list[str]:
    linhas = []
    if "tarefa" in regras.rodapes:
        linhas.append(f"Tarefa: {tarefa.id}")
    if "sessao" in regras.rodapes and sessao:
        linhas.append(f"Sessao: {sessao}")
    if sem_portao:
        linhas.append(RODAPE_SEM_PORTAO)
    return linhas


def paragrafos(
    tarefa: Tarefa,
    regras: Regras,
    feature: str,
    sessao: str = "",
    sem_portao: bool = False,
) -> list[str]:
    """A mensagem em paragrafos, cada um para um `-m` do `git commit`."""
    finais = rodapes(tarefa, regras, sessao, sem_portao)
    cabeca = titulo(tarefa, regras, feature)
    return [cabeca, "\n".join(finais)] if finais else [cabeca]


def de_valores(
    escalares: Mapping[str, str], listas: Mapping[str, tuple[str, ...]]
) -> Regras:
    """As regras lidas do perfil; formato ou rodape desconhecido e erro de quem declarou."""
    formato = escalares.get("PERFIL_COMMIT_FORMATO") or "titulo"
    if formato not in FORMATOS:
        raise ValueError(
            f"PERFIL_COMMIT_FORMATO={formato!r} nao e um formato: use {', '.join(FORMATOS)}"
        )
    pedidos = tuple(r for r in listas.get("PERFIL_COMMIT_RODAPES", ()) if r)
    estranhos = [r for r in pedidos if r not in RODAPES]
    if estranhos:
        raise ValueError(
            f"PERFIL_COMMIT_RODAPES tem {', '.join(estranhos)}: use {', '.join(RODAPES)}"
        )
    return Regras(
        formato=formato,
        modelo=escalares.get("PERFIL_COMMIT_MODELO") or "{titulo}",
        com_id=escalares.get("PERFIL_COMMIT_ID") == "1",
        tipos=tuple(t for t in listas.get("PERFIL_COMMIT_TIPOS", ()) if t)
        or TIPOS_PADRAO,
        rodapes=pedidos,
    )
