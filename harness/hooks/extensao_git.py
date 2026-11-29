"""Se a extensao `git` do Spec Kit commitaria durante o implement, por fora do portao.

A extensao registra ganchos `before_implement` e `after_implement` que rodam um script de
auto-commit (`git add .` e `git commit`). Ligado, o commit sai dentro da sessao do laco, antes
do portao, com tudo o que a arvore tiver e sem verificacao nenhuma — e a recusa de `git commit`
ao agente nao o segura, porque quem commita e o script, nao o comando que o agente digita.

O auto-commit vem desligado. A leitura segue a mesma regra do script da extensao: vale a chave
do evento, e na falta dela a chave `default`; o evento desligado explicitamente fica desligado
mesmo com `default` ligado. O arquivo e YAML, lido aqui so na forma que o template da extensao
escreve, sem biblioteca: o que roda no laco usa so a biblioteca padrao.
"""

from __future__ import annotations

import re
from pathlib import Path

CONFIGURACAO = Path(".specify") / "extensions" / "git" / "git-config.yml"
EVENTOS_DO_IMPLEMENT = ("before_implement", "after_implement")

CHAVE = re.compile(r"^(?P<recuo>\s*)(?P<nome>[A-Za-z_][\w-]*)\s*:\s*(?P<valor>.*)$")


def eventos_que_commitam(raiz: Path) -> list[str]:
    """Os eventos do implement com auto-commit ligado, na ordem em que acontecem."""
    arquivo = raiz / CONFIGURACAO
    if not arquivo.is_file():
        return []
    padrao, por_evento = _auto_commit(
        arquivo.read_text(encoding="utf-8", errors="replace")
    )
    return [evento for evento in EVENTOS_DO_IMPLEMENT if por_evento.get(evento, padrao)]


def _auto_commit(texto: str) -> tuple[bool, dict[str, bool]]:
    """O `default` e o `enabled` de cada evento dentro do bloco `auto_commit`."""
    padrao = False
    por_evento: dict[str, bool] = {}
    dentro = False
    recuo_do_evento: int | None = None
    evento: str | None = None
    for bruta in texto.splitlines():
        linha = bruta.split("#", 1)[0].rstrip()
        chave = CHAVE.match(linha)
        if not chave:
            continue
        recuo = len(chave.group("recuo"))
        nome, valor = chave.group("nome"), _valor(chave.group("valor"))
        if recuo == 0:
            dentro = nome == "auto_commit"
            recuo_do_evento, evento = None, None
            continue
        if not dentro:
            continue
        if recuo_do_evento is None:
            recuo_do_evento = recuo
        if recuo == recuo_do_evento:
            evento = None
            if nome == "default":
                padrao = valor == "true"
            else:
                evento = nome
        elif evento is not None and nome == "enabled" and valor in ("true", "false"):
            por_evento[evento] = valor == "true"
    return padrao, por_evento


def _valor(bruto: str) -> str:
    return bruto.strip().strip("\"'").lower()
