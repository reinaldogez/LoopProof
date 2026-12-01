"""O progresso de uma feature do Spec Kit, fase a fase, como o laco o ve.

Uma fase termina para o laco quando nao resta nela tarefa que ele possa executar: tarefa manual
o time faz por fora, e tarefa bloqueada espera uma pessoa; as duas continuam contadas como o que
falta, mas nao seguram a fase. E a mesma leitura que a janela mostra ao escolher a feature e que
o laco usa para parar no fim de um numero de fases.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import estado as estado_do_laco
from tarefas import Fila, Tarefa, le_fila

CABECALHO = re.compile(r"^## Phase (?P<numero>\d+):\s*(?P<nome>.*)$")
# O nome curto da fase: o que vem antes do titulo da historia e do parentese de prioridade.
CORTE_DO_NOME = re.compile(r"\s+-\s+|\s*\(")
SEM_FASE = "Fora de fase"


@dataclass(frozen=True)
class Fase:
    titulo: str
    numero: int
    nome: str
    checkpoint: str
    total: int
    concluidas: int
    manuais: int
    bloqueadas: int

    @property
    def faltam(self) -> int:
        return self.total - self.concluidas

    @property
    def do_laco(self) -> int:
        """As abertas que o laco executaria, contando as bloqueadas, que sao dele."""
        return self.faltam - self.manuais

    @property
    def executaveis(self) -> int:
        return self.do_laco - self.bloqueadas

    @property
    def fechada_para_o_laco(self) -> bool:
        return self.executaveis == 0

    @property
    def curto(self) -> str:
        return CORTE_DO_NOME.split(self.nome, maxsplit=1)[0].strip() or self.nome


@dataclass(frozen=True)
class Progresso:
    fases: tuple[Fase, ...]

    def _soma(self, campo: str) -> int:
        return sum(getattr(fase, campo) for fase in self.fases)

    @property
    def total(self) -> int:
        return self._soma("total")

    @property
    def concluidas(self) -> int:
        return self._soma("concluidas")

    @property
    def manuais(self) -> int:
        return self._soma("manuais")

    @property
    def bloqueadas(self) -> int:
        return self._soma("bloqueadas")

    @property
    def faltam(self) -> int:
        return self.total - self.concluidas

    @property
    def do_laco(self) -> int:
        return self.faltam - self.manuais

    @property
    def executaveis(self) -> int:
        return self._soma("executaveis")

    def atual(self) -> Fase | None:
        """A primeira fase em que o laco ainda tem o que executar."""
        return next((f for f in self.fases if not f.fechada_para_o_laco), None)

    def abertas_para_o_laco(self) -> list[Fase]:
        return [f for f in self.fases if not f.fechada_para_o_laco]

    def linha(self) -> str:
        """`Fase 3 de 9 (User Story 1) · 5 de 17 tarefas concluídas · faltam 12: ...`."""
        atual = self.atual()
        partes = [
            f"Fase {atual.numero} de {len(self.fases)} ({atual.curto})"
            if atual is not None
            else "Nada mais para o laço nesta feature",
            f"{self.concluidas} de {self.total} tarefas concluídas",
        ]
        if self.faltam:
            partes.append(
                f"faltam {self.faltam}: {self.do_laco} do laço, "
                f"{self.manuais} {'manual' if self.manuais == 1 else 'manuais'}"
            )
        if self.bloqueadas:
            partes.append(
                f"{self.bloqueadas} {'bloqueada' if self.bloqueadas == 1 else 'bloqueadas'}"
            )
        return " · ".join(partes)

    def linhas_das_fases(self) -> list[str]:
        linhas = []
        for fase in self.fases:
            sinal = (
                "✔" if fase.faltam == 0 else ("·" if fase.fechada_para_o_laco else "○")
            )
            extras = []
            if fase.manuais:
                extras.append(
                    f"{fase.manuais} manual" + ("" if fase.manuais == 1 else "is")
                )
            if fase.bloqueadas:
                extras.append(
                    f"{fase.bloqueadas} bloqueada"
                    + ("" if fase.bloqueadas == 1 else "s")
                )
            resto = f" ({', '.join(extras)})" if extras else ""
            linhas.append(
                f"{sinal} Fase {fase.numero}: {fase.nome} — "
                f"{fase.concluidas} de {fase.total}{resto}"
            )
            if fase.checkpoint:
                linhas.append(f"    {fase.checkpoint}")
        return linhas


def _numero_e_nome(titulo: str, posicao: int) -> tuple[int, str]:
    casado = CABECALHO.match(titulo)
    if casado is None:
        return posicao, titulo or SEM_FASE
    return int(casado["numero"]), casado["nome"].strip()


def _fase(
    titulo: str,
    posicao: int,
    tarefas: list[Tarefa],
    checkpoint: str,
    manuais: frozenset[str],
    bloqueadas: frozenset[str],
) -> Fase:
    numero, nome = _numero_e_nome(titulo, posicao)
    abertas = [t for t in tarefas if not t.marcada]
    return Fase(
        titulo=titulo,
        numero=numero,
        nome=nome,
        checkpoint=checkpoint,
        total=len(tarefas),
        concluidas=len(tarefas) - len(abertas),
        manuais=sum(t.id in manuais for t in abertas),
        bloqueadas=sum(t.id in bloqueadas and t.id not in manuais for t in abertas),
    )


def calcula(fila: Fila, manuais: Iterable[str], bloqueadas: Iterable[str]) -> Progresso:
    """O progresso da fila; `manuais` e `bloqueadas` sao ids de tarefa desta feature."""
    por_fase: dict[str, list[Tarefa]] = {}
    for tarefa in fila.tarefas:
        por_fase.setdefault(tarefa.fase, []).append(tarefa)
    manuais_ = frozenset(manuais)
    bloqueadas_ = frozenset(bloqueadas)
    return Progresso(
        tuple(
            _fase(
                titulo,
                posicao,
                tarefas,
                fila.checkpoints.get(titulo, ""),
                manuais_,
                bloqueadas_,
            )
            for posicao, (titulo, tarefas) in enumerate(por_fase.items(), start=1)
        )
    )


def manuais_da_feature(manuais: Iterable[str], feature: str) -> frozenset[str]:
    """Os ids do perfil que sao desta feature: `<feature>/<id>`, porque os ids recomecam."""
    prefixo = f"{feature}/"
    return frozenset(m.removeprefix(prefixo) for m in manuais if m.startswith(prefixo))


def da_feature(raiz: Path, diretorio: Path, manuais: Iterable[str]) -> Progresso:
    """O progresso lido do `tasks.md` e do estado do laco; levanta como `le_fila` levanta."""
    fila = le_fila((diretorio / "tasks.md").read_text(encoding="utf-8"))
    estado = estado_do_laco.Estado.carrega(estado_do_laco.caminho(raiz, diretorio.name))
    return calcula(
        fila,
        manuais_da_feature(manuais, diretorio.name),
        estado.com_estado(estado_do_laco.BLOQUEADA),
    )
