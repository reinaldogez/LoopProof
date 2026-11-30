"""Qual modelo do Claude cada ferramenta do laco usa."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from perfil import Perfil

# Sugestoes da lista; o campo aceita qualquer outro nome, como um alias ou um modelo novo.
MODELOS_CONHECIDOS = (
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
    "claude-fable-5-2",
)


@dataclass(frozen=True)
class Ferramenta:
    rotulo: str
    variavel: str
    modelo: str


def ferramentas(perfil: Perfil) -> list[Ferramenta]:
    """As ferramentas, com o modelo que o perfil instalado da a cada uma hoje."""
    return [
        Ferramenta("Agente do laço", "PERFIL_MODELO_LACO", perfil.modelo_laco),
        Ferramenta(
            "Revisor de segurança",
            "PERFIL_MODELO_REVISOR_SEGURANCA",
            perfil.modelo_revisor_seguranca,
        ),
        Ferramenta(
            "Revisor de tarefa",
            "PERFIL_MODELO_REVISOR_TAREFA",
            perfil.modelo_revisor_tarefa,
        ),
        Ferramenta(
            "Auditoria de segurança",
            "PERFIL_MODELO_AUDITORIA",
            perfil.modelo_auditoria,
        ),
    ]


def mudancas(atuais: list[Ferramenta], escolhidos: Mapping[str, str]) -> dict[str, str]:
    """So o que mudou: gravar o que ja valia fixaria no perfil um padrao que pode mudar."""
    return {
        f.variavel: escolhidos[f.variavel].strip()
        for f in atuais
        if escolhidos.get(f.variavel, f.modelo).strip() not in ("", f.modelo)
    }
