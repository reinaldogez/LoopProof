"""Os campos que os ganchos leem da carga JSON que o agente entrega na entrada padrao.

Uso:
    uv run --no-project --quiet carga.py arquivo < carga.json

Imprime o caminho do arquivo que a ferramenta tocou, ou nada quando a carga nao traz um.

Os ganchos liam a carga com `jq` quando havia, e com um extrator proprio quando nao havia — e
o extrator errava justamente onde a carga traz o mesmo nome de campo em mais de um objeto: um
`session_id` aninhado antes do de topo era lido no lugar dele, e um id de sessao trocado faz o
marcador da propria sessao parecer de outra. Aqui a carga e lida inteira, e cada campo e
pedido pelo objeto a que pertence.
"""

from __future__ import annotations

import io
import json
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Carga:
    sessao: str = ""
    reentrada: bool = False
    arquivo: str = ""


def _texto(objeto: object, chave: str) -> str:
    valor = objeto.get(chave) if isinstance(objeto, dict) else None
    return valor if isinstance(valor, str) else ""


def le(texto: str) -> Carga:
    """A carga lida; carga ausente ou que nao e objeto JSON le como vazia."""
    try:
        dados = json.loads(texto) if texto.strip() else {}
    except json.JSONDecodeError:
        dados = {}
    if not isinstance(dados, dict):
        dados = {}
    return Carga(
        sessao=_texto(dados, "session_id"),
        reentrada=dados.get("stop_hook_active") is True,
        arquivo=_texto(dados.get("tool_input"), "file_path"),
    )


def main(argv: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n", encoding="utf-8")
    if argv != ["arquivo"]:
        print(__doc__, file=sys.stderr)
        return 1
    entrada = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    print(le(entrada).arquivo)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
