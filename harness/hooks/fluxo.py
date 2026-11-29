"""Traducao do fluxo de eventos de uma sessao do agente para texto legivel.

Uso:
    claude -p ... --output-format stream-json | uv run --no-project --quiet fluxo.py
    uv run --no-project --quiet fluxo.py <sessao.jsonl>

O mesmo texto serve ao terminal do laco, ao vivo, e a tela de quem opera, que le o log de uma
sessao ja encerrada. Os pedacos de texto do agente saem colados, como chegam; ferramenta,
resultado de ferramenta, inicio, nova tentativa de API e fim abrem e fecham a propria linha.
Linha que nao e objeto JSON e descartada: o fluxo e de terceiro e pode trazer ruido.
"""

from __future__ import annotations

import io
import json
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import TextIO

import limite

TAMANHO_DO_RESULTADO = 150
CAMPOS_DO_ALVO = ("file_path", "command", "pattern", "path")


def renderiza(evento: dict[str, object]) -> str:
    """O texto de um evento, ou vazio para o que nao interessa a quem le."""
    tipo = evento.get("type")
    if tipo == "stream_event":
        return _texto_parcial(evento)
    if tipo == "assistant":
        return "".join(_ferramenta(uso) for uso in _conteudo(evento, "tool_use"))
    if tipo == "user":
        return "".join(_resultado(bloco) for bloco in _conteudo(evento, "tool_result"))
    if tipo == "system":
        return _sistema(evento)
    if tipo == "result":
        return _fim(evento)
    if tipo == "rate_limit_event":
        return _limite(evento)
    return ""


def _limite(evento: dict[str, object]) -> str:
    """So o limite estourado interessa a quem le; o permitido vem em toda sessao."""
    declarado = limite.do_evento(evento)
    if declarado is None or not declarado.estourado:
        return ""
    janela = f" ({declarado.tipo})" if declarado.tipo else ""
    quando = (
        f", reabre às {limite.legivel(declarado.reabre)}"
        if declarado.reabre is not None
        else ", sem dizer quando reabre"
    )
    return f"\n⏸ limite de uso estourado{janela}{quando}\n"


def legivel(linhas: Iterable[str]) -> Iterator[str]:
    """O texto de cada linha do fluxo, na ordem, sem o que nao e evento."""
    for linha in linhas:
        evento = _evento(linha)
        if evento is None:
            continue
        texto = renderiza(evento)
        if texto:
            yield texto


def _evento(linha: str) -> dict[str, object] | None:
    try:
        evento = json.loads(linha)
    except json.JSONDecodeError:
        return None
    return evento if isinstance(evento, dict) else None


def _texto_parcial(evento: dict[str, object]) -> str:
    delta = _dicionario(_dicionario(evento.get("event")).get("delta"))
    if delta.get("type") != "text_delta":
        return ""
    return str(delta.get("text") or "")


def _conteudo(evento: dict[str, object], tipo: str) -> list[dict[str, object]]:
    blocos = _dicionario(evento.get("message")).get("content")
    if not isinstance(blocos, list):
        return []
    return [b for b in blocos if isinstance(b, dict) and b.get("type") == tipo]


def _ferramenta(uso: dict[str, object]) -> str:
    entrada = _dicionario(uso.get("input"))
    alvo = next((str(entrada[c]) for c in CAMPOS_DO_ALVO if entrada.get(c)), "")
    return f"\n  → {uso.get('name', '')}  {alvo}\n"


def _resultado(bloco: dict[str, object]) -> str:
    conteudo = bloco.get("content")
    if isinstance(conteudo, list):
        texto = " ".join(
            str(parte.get("text") or "")
            for parte in conteudo
            if isinstance(parte, dict)
        )
    else:
        texto = "" if conteudo is None else str(conteudo)
    achatado = " ".join(texto.split())
    return f"      ← {achatado[:TAMANHO_DO_RESULTADO]}\n"


def _sistema(evento: dict[str, object]) -> str:
    subtipo = evento.get("subtype")
    if subtipo == "init":
        return f"  · sessão iniciada  ({evento.get('model') or '?'})\n"
    if subtipo == "api_retry":
        tentativa = evento.get("attempt") or "?"
        teto = evento.get("max_retries") or "?"
        return f"\n  · nova tentativa de API ({tentativa}/{teto})\n"
    return ""


def _fim(evento: dict[str, object]) -> str:
    segundos = _numero(evento.get("duration_ms")) // 1000
    custo = evento.get("total_cost_usd") or 0
    return f"\n  · fim: {evento.get('subtype')}  {int(segundos)}s  US$ {custo}\n"


def _dicionario(valor: object) -> dict[str, object]:
    return valor if isinstance(valor, dict) else {}


def _numero(valor: object) -> float:
    return float(valor) if isinstance(valor, int | float) else 0.0


def _linhas_ao_vivo(entrada: TextIO) -> Iterator[str]:
    """Uma linha de cada vez, assim que chega: o laco mostra a sessao enquanto ela corre."""
    while linha := entrada.readline():
        yield linha


def main(argv: list[str]) -> int:
    for fluxo in (sys.stdin, sys.stdout):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    if len(argv) > 1:
        print(__doc__, file=sys.stderr)
        return 1
    if argv:
        texto = Path(argv[0]).read_text(encoding="utf-8", errors="replace")
        sys.stdout.write("".join(legivel(texto.splitlines())))
        return 0
    for pedaco in legivel(_linhas_ao_vivo(sys.stdin)):
        sys.stdout.write(pedaco)
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
