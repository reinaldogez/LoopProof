"""Em que branch o laco commita, onde ele se recusa a commitar, e o push ao fim da rodada.

Tres modos de branch:
  * `atual` — a branch em que a rodada comeca (o padrao);
  * `feature` — `laco/<feature>`, criada na primeira rodada e retomada nas seguintes;
  * `rodada` — `laco/<feature>/<carimbo>`, uma por rodada.

As branches protegidas sao padroes de nome (`main`, `release/*`): o laco nao comeca nelas, e o
push nunca as alcanca. O push e sair da maquina, e por isso vem desligado salvo escolha
explicita.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import Path

MODOS = ("atual", "feature", "rodada")
PUSHES = ("nunca", "fim-da-rodada")
PREFIXO = "laco"


class RamoRecusado(RuntimeError):
    """O laco nao pode commitar na branch em que a rodada ficaria."""


def _git(raiz: Path, *argumentos: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )


def atual(raiz: Path) -> str:
    """A branch do HEAD; vazio quando o HEAD esta solto."""
    return _git(raiz, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()


def principal_do_remoto(raiz: Path, remoto: str) -> str:
    """A branch para a qual o HEAD do remoto aponta; vazio sem remoto ou sem essa informacao."""
    apontada = _git(
        raiz, "symbolic-ref", "--quiet", "--short", f"refs/remotes/{remoto}/HEAD"
    ).stdout.strip()
    return apontada.removeprefix(f"{remoto}/")


def nome_do_laco(modo: str, feature: str, carimbo: str) -> str | None:
    """A branch que o modo pede; `None` quando o modo e ficar na atual."""
    if modo == "feature":
        return f"{PREFIXO}/{feature}"
    if modo == "rodada":
        return f"{PREFIXO}/{feature}/{carimbo}"
    return None


def protegida(nome: str, protegidas: Sequence[str]) -> bool:
    return any(fnmatchcase(nome, padrao) for padrao in protegidas if padrao)


def prepara(
    raiz: Path, modo: str, feature: str, carimbo: str, protegidas: Sequence[str]
) -> str:
    """Poe a arvore na branch da rodada e a devolve; recusa branch protegida ou HEAD solto."""
    destino = nome_do_laco(modo, feature, carimbo)
    if destino is not None and destino != atual(raiz):
        existe = _git(raiz, "rev-parse", "--verify", "--quiet", f"refs/heads/{destino}")
        troca = (
            ["switch", destino] if existe.returncode == 0 else ["switch", "-c", destino]
        )
        trocou = _git(raiz, *troca)
        if trocou.returncode != 0:
            raise RamoRecusado(
                f"nao consegui ir para a branch {destino}: {trocou.stderr.strip()}"
            )
    nome = atual(raiz)
    if not nome:
        raise RamoRecusado("o HEAD esta solto: o laco so commita numa branch")
    if protegida(nome, protegidas):
        raise RamoRecusado(
            f"a branch {nome} e protegida no perfil: o laco nao commita nela "
            "(escolha outra, ou PERFIL_COMMIT_BRANCH=feature)"
        )
    return nome


def empurra(raiz: Path, remoto: str, protegidas: Sequence[str]) -> str:
    """Envia a branch atual ao remoto; devolve o que dizer, ou levanta quando nao pode."""
    nome = atual(raiz)
    if not nome:
        raise RamoRecusado("o HEAD esta solto: nao ha branch para enviar")
    if protegida(nome, protegidas):
        raise RamoRecusado(f"a branch {nome} e protegida: o laco nunca envia para ela")
    enviado = _git(raiz, "push", "--set-upstream", remoto, nome)
    if enviado.returncode != 0:
        raise RamoRecusado(
            f"o push de {nome} para {remoto} falhou: {enviado.stderr.strip()}"
        )
    return f"{nome} enviada para {remoto}"
