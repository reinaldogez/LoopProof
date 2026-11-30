"""Um `claude` falso que responde por agente, no fluxo de eventos do `claude --print`.

Serve a quem chama agentes pelo nome — o portao com os revisores, a auditoria com os eixos — e
fica fora dos testes de cada um para que os dois dublem o mesmo binario do mesmo jeito.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest

# Resposta que poe o agente no limite de uso do plano, com a reabertura declarada.
NO_LIMITE = "<limite>"
REABRE = 1_900_000_000


def fluxo_do_relatorio(relatorio: str) -> str:
    fim = {"type": "result", "is_error": False, "terminal_reason": "completed"}
    return json.dumps({**fim, "result": relatorio}) + "\n"


def fluxo_do_limite() -> str:
    info = {"status": "rejected", "resetsAt": REABRE, "rateLimitType": "seven_day"}
    fim = {"type": "result", "is_error": True, "terminal_reason": "api_error"}
    evento = {"type": "rate_limit_event", "rate_limit_info": info}
    return json.dumps(evento) + "\n" + json.dumps(fim) + "\n"


def instala(
    diretorio: Path,
    respostas: dict[str, str | None],
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Poe o `claude` falso em `diretorio`, na frente do caminho de busca.

    Resposta `None` e o agente indisponivel: o binario sai com erro. `NO_LIMITE` e o fluxo do
    limite de uso. O prompt que cada agente recebeu fica em `<dir>/<agente>.prompt`, e os
    argumentos em `<dir>/<agente>.args`.
    """
    diretorio.mkdir(exist_ok=True)
    casos = []
    for agente, resposta in respostas.items():
        if resposta is None:
            casos.append(f"  {agente}) exit 1 ;;")
            continue
        limitado = resposta == NO_LIMITE
        fluxo = fluxo_do_limite() if limitado else fluxo_do_relatorio(resposta)
        (diretorio / f"{agente}.resposta").write_text(fluxo, encoding="utf-8")
        saida = 1 if limitado else 0
        casos.append(f'  {agente}) cat "$aqui/{agente}.resposta"; exit {saida} ;;')
    script = (
        "#!/usr/bin/env bash\n"
        'aqui="$(cd "$(dirname "$0")" && pwd)"\n'
        'cat > "$aqui/$3.prompt"\n'
        'printf \'%s\\n\' "$@" > "$aqui/$3.args"\n'
        'case "$3" in\n' + "\n".join(casos) + "\n  *) exit 1 ;;\nesac\n"
    )
    claude = diretorio / "claude"
    claude.write_text(script, encoding="utf-8", newline="\n")
    claude.chmod(0o755)
    monkeypatch.setenv("PATH", f"{diretorio}{os.pathsep}{os.environ['PATH']}")
    return diretorio


# O que a fixture de cada teste devolve: instala o `claude` falso com estas respostas.
Instalador = Callable[[dict[str, str | None]], Path]
