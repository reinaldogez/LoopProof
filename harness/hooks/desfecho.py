"""Classificacao do fim de uma sessao do laco que nao commitou, lida do fluxo de eventos.

Uso:
    uv run --no-project --quiet desfecho.py <fluxo.jsonl>

Imprime duas linhas: a classe do fim e o detalhe do evento de fim, com os quatro campos
separados por tabulacao e `-` no que faltar.

A pergunta que o laco precisa responder nao e qual falha de API aconteceu, e sim se a culpa
foi da tarefa. Isso tem dois valores, e a lista de falhas de API tem muitos e cresce do lado
de fora. Classificar por status numerico ou por texto de mensagem acoplaria o laco a strings
de terceiro e mandaria todo tipo novo para o lado errado, em silencio.

Por isso os dois discriminantes sao estruturais. Nenhum le status nem texto: um pergunta se
houve evento de assistente, o outro se o proprio evento de fim se declarou erro. Um limite de
gasto, uma sobrecarga e um tipo que ainda nao existe caem todos do mesmo lado. O que nao casar
com nenhum dos dois continua indistinto de proposito: chutar "a tarefa falhou" para o caso
desconhecido e o defeito que esta classificacao conserta.
"""

from __future__ import annotations

import io
import json
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

TAMANHO_DO_TEXTO = 200
FIM_NORMAL = "completed"


class Fim(Enum):
    SEM_INICIO = "sem-inicio"
    CORTADA = "cortada"
    INDISTINTO = "indistinto"


@dataclass(frozen=True)
class Detalhe:
    """Os campos do evento de fim, transcritos sem interpretacao.

    Registrar nao e classificar: a decisao e estrutural justamente para nao depender destes
    valores, e um status desconhecido e gravado igual. O texto e achatado numa linha e
    truncado, porque o destino e um registro de uma linha por iteracao.
    """

    status: str = "-"
    erro: str = "-"
    motivo: str = "-"
    texto: str = "-"

    def linha(self) -> str:
        return f"{self.status}\t{self.erro}\t{self.motivo}\t{self.texto}"


def eventos(texto: str) -> list[dict[str, object]]:
    """Os eventos do fluxo, uma linha por evento; linha que nao e objeto JSON e descartada."""
    lidos = []
    for linha in texto.splitlines():
        try:
            evento = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if isinstance(evento, dict):
            lidos.append(evento)
    return lidos


def _evento_de_fim(lidos: list[dict[str, object]]) -> dict[str, object] | None:
    return next((e for e in lidos if e.get("type") == "result"), None)


def produziu_trabalho(lidos: list[dict[str, object]]) -> bool:
    """Houve ao menos um evento de assistente; sem nenhum, a sessao nunca comecou."""
    return any(e.get("type") == "assistant" for e in lidos)


def fim_foi_erro(lidos: list[dict[str, object]]) -> bool:
    """O evento de fim se declarou erro.

    `subtype` nao serve para isto: vale "success" mesmo quando a sessao morreu por erro de
    API. Quem carrega o fato sao `is_error` e `terminal_reason`. O motivo de fim vem em toda
    sessao, e `completed` e o unico valor que diz que ela terminou por conta propria; qualquer
    outro, inclusive um que ainda nao exista, cai do lado do ambiente.
    """
    return any(
        e.get("type") == "result"
        and (e.get("is_error") is True or _motivo_anormal(e.get("terminal_reason")))
        for e in lidos
    )


def _motivo_anormal(motivo: object) -> bool:
    return bool(motivo) and motivo != FIM_NORMAL


def classifica(lidos: list[dict[str, object]]) -> Fim:
    if not produziu_trabalho(lidos):
        return Fim.SEM_INICIO
    if fim_foi_erro(lidos):
        return Fim.CORTADA
    return Fim.INDISTINTO


def _transcreve(valor: object) -> str:
    if valor is None or valor == "":
        return "-"
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
    return texto.replace("\n", " ").replace("\t", " ")


def detalhe(lidos: list[dict[str, object]]) -> Detalhe:
    fim = _evento_de_fim(lidos)
    if fim is None:
        return Detalhe()
    return Detalhe(
        status=_transcreve(fim.get("api_error_status")),
        erro=_transcreve(fim.get("error")),
        motivo=_transcreve(fim.get("terminal_reason")),
        texto=_transcreve(fim.get("result"))[:TAMANHO_DO_TEXTO],
    )


def main(argv: list[str]) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(newline="\n", encoding="utf-8")
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 1
    arquivo = Path(argv[0])
    texto = (
        arquivo.read_text(encoding="utf-8", errors="replace")
        if arquivo.is_file()
        else ""
    )
    lidos = eventos(texto)
    print(classifica(lidos).value)
    print(detalhe(lidos).linha())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
