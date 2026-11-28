"""O que faria o implement do Spec Kit parar para perguntar, numa rodada sem humano.

O implement para e pede confirmacao quando uma checklist da feature tem item aberto, e o
planejamento com `NEEDS CLARIFICATION` sobrando e uma pergunta que ninguem respondeu. Numa
sessao `claude -p` nao ha quem responda: a sessao gastaria o turno esperando, ou seguiria com
um palpite. O laco confere antes de abrir sessao e diz o que falta.

Bloco de codigo e comentario HTML ficam de fora: e onde os templates do Spec Kit trazem
exemplo e instrucao, e nenhum dos dois e pergunta em aberto.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from feature import Feature

ITEM_ABERTO = re.compile(r"^\s*- \[ \]")
DUVIDA_ABERTA = re.compile(r"NEEDS CLARIFICATION")
PLANEJAMENTO = ("spec.md", "plan.md")


@dataclass(frozen=True)
class Pendencia:
    arquivo: str
    linha: int
    motivo: str
    texto: str

    def __str__(self) -> str:
        return f"{self.arquivo}:{self.linha}: {self.motivo} — {self.texto}"


def pendencias(feature: Feature) -> list[Pendencia]:
    """Os itens que impedem a rodada, na ordem: checklists, depois spec.md e plan.md."""
    achados: list[Pendencia] = []
    checklists = feature.diretorio / "checklists"
    for arquivo in sorted(checklists.glob("*.md")):
        achados.extend(
            _procura(feature.raiz, arquivo, ITEM_ABERTO, "item de checklist aberto")
        )
    for nome in PLANEJAMENTO:
        arquivo = feature.diretorio / nome
        if arquivo.is_file():
            achados.extend(
                _procura(feature.raiz, arquivo, DUVIDA_ABERTA, "NEEDS CLARIFICATION")
            )
    return achados


def _procura(
    raiz: Path, arquivo: Path, padrao: re.Pattern[str], motivo: str
) -> Iterator[Pendencia]:
    texto = arquivo.read_text(encoding="utf-8", errors="replace")
    relativo = _relativo(raiz, arquivo)
    for numero, linha in _linhas_de_texto(texto):
        if padrao.search(linha):
            yield Pendencia(relativo, numero, motivo, linha.strip())


def _linhas_de_texto(texto: str) -> Iterator[tuple[int, str]]:
    """As linhas fora de bloco de codigo e de comentario HTML, com o numero de cada uma."""
    em_cerca = False
    em_comentario = False
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if linha.lstrip().startswith("```"):
            em_cerca = not em_cerca
            continue
        if em_cerca:
            continue
        if em_comentario or linha.lstrip().startswith("<!--"):
            em_comentario = "-->" not in linha
            continue
        yield numero, linha


def _relativo(raiz: Path, arquivo: Path) -> str:
    try:
        return arquivo.relative_to(raiz).as_posix()
    except ValueError:
        return arquivo.as_posix()
