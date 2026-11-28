"""Qual tarefa o laco executa agora, pelas regras de ordem do proprio Spec Kit.

A regra e a primeira tarefa aberta na ordem do arquivo. O Spec Kit nao declara o que fazer
quando ela nao pode andar — o implement dele faz a feature inteira numa sessao —, entao o laco
so passa a frente pelo que o Spec Kit ja diz sobre independencia:

- a proxima tarefa e paralela (`[P]`);
- e de outra historia, e a impedida tem historia — fase sem historia, como Setup e
  Foundational, bloqueia tudo o que vem depois;
- e nao cita a impedida em `(depends on ...)`.

Impedida e a tarefa bloqueada pelo teto de tentativas ou declarada manual no perfil. Passar a
frente de mais de uma exige que a proxima seja independente de todas as que ficaram para tras.

O desfecho e um de tres: uma tarefa a executar; a fila concluida, quando nao ha nada aberto ou
so ha manuais segurando o que sobrou; ou a fila parada, quando uma bloqueada segura o resto —
o desbloqueio e humano.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from estado import BLOQUEADA, EM_ANDAMENTO, Estado
from tarefas import Fila, Tarefa


class Desfecho(Enum):
    EXECUTAR = "executar"
    CONCLUIDA = "concluida"
    PARADA = "parada"


@dataclass(frozen=True)
class Selecao:
    desfecho: Desfecho
    tarefa: Tarefa | None = None
    impedidas: tuple[Tarefa, ...] = ()
    motivo: str = ""
    bloqueios: dict[str, str] = field(default_factory=dict)


def _motivo_para_nao_passar(
    proxima: Tarefa | None, para_tras: list[Tarefa]
) -> str | None:
    """Por que a proxima nao pode passar a frente das impedidas; `None` quando pode."""
    ultima = para_tras[-1]
    if proxima is None:
        return f"nao ha tarefa aberta depois de {ultima.id}"
    sem_historia = next((t for t in para_tras if t.historia is None), None)
    if sem_historia is not None:
        return f"{sem_historia.id} nao pertence a historia nenhuma, e a fase dela segura as seguintes"
    if not proxima.paralela:
        return f"a proxima, {proxima.id}, nao e paralela"
    mesma = next((t for t in para_tras if t.historia == proxima.historia), None)
    if proxima.historia is None or mesma is not None:
        return f"a proxima, {proxima.id}, e da mesma historia de {(mesma or ultima).id}"
    citada = next((t for t in para_tras if t.id in proxima.dependencias), None)
    if citada is not None:
        return f"a proxima, {proxima.id}, depende de {citada.id}"
    return None


def seleciona(fila: Fila, estado: Estado, manuais: frozenset[str]) -> Selecao:
    abertas = fila.abertas()
    if not abertas:
        return Selecao(Desfecho.CONCLUIDA)

    # Tarefa ja em andamento e retomada antes de qualquer escolha: o trabalho dela pode estar
    # na arvore, e escolher outra o deixaria sem dono.
    retomada = next(
        (t for t in abertas if estado.estado_de(t.id) == EM_ANDAMENTO), None
    )
    if retomada is not None and retomada.id not in manuais:
        return Selecao(Desfecho.EXECUTAR, tarefa=retomada)

    def impedida(tarefa: Tarefa) -> bool:
        return tarefa.id in manuais or estado.estado_de(tarefa.id) == BLOQUEADA

    para_tras: list[Tarefa] = []
    for posicao, tarefa in enumerate(abertas):
        if para_tras:
            motivo = _motivo_para_nao_passar(tarefa, para_tras)
            if motivo is not None:
                return _encerra(para_tras, motivo, estado)
        if not impedida(tarefa):
            return Selecao(Desfecho.EXECUTAR, tarefa=tarefa, impedidas=tuple(para_tras))
        para_tras.append(tarefa)
        if posicao == len(abertas) - 1:
            return _encerra(
                para_tras, _motivo_para_nao_passar(None, para_tras) or "", estado
            )
    return Selecao(Desfecho.CONCLUIDA)


def _encerra(para_tras: list[Tarefa], motivo: str, estado: Estado) -> Selecao:
    bloqueadas = {
        t.id: estado.bloqueio_de(t.id)
        for t in para_tras
        if estado.estado_de(t.id) == BLOQUEADA
    }
    desfecho = Desfecho.PARADA if bloqueadas else Desfecho.CONCLUIDA
    return Selecao(
        desfecho, impedidas=tuple(para_tras), motivo=motivo, bloqueios=bloqueadas
    )
