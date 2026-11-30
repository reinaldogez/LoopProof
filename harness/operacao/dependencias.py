"""O que a maquina e o repositorio precisam ter para o laco rodar, conferido antes de instalar.

Cada conferencia diz o estado, o que achou e, quando falta, o comando de instalacao deste
sistema. A janela so mostra: quem instala o que falta e a pessoa, com o comando que ela le e
confirma. O `uv` e o PySide6 estao presentes por construcao — o `uv` abriu a janela e resolveu
o PySide6 —, e o `git` vem com o repositorio.
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import casca
import feature
import segredo

from operacao.descoberta import Descoberta


class Estado(Enum):
    OK = "ok"
    AVISO = "aviso"
    FALTA = "falta"


@dataclass(frozen=True)
class Dependencia:
    nome: str
    estado: Estado
    detalhe: str
    comando: str = ""


def sistema() -> str:
    return {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")


def _versao(*comando: str) -> str:
    """A primeira linha da saida do comando, ou vazio quando ele nao roda."""
    if shutil.which(comando[0]) is None:
        return ""
    try:
        concluido = subprocess.run(
            list(comando), capture_output=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if concluido.returncode != 0:
        return ""
    texto = concluido.stdout.decode("utf-8", "replace").strip()
    return texto.splitlines()[0].strip() if texto else ""


COMANDOS = {
    "bash": {"windows": "winget install Git.Git"},
    "claude": {
        "windows": "irm https://claude.ai/install.ps1 | iex",
        "macos": "curl -fsSL https://claude.ai/install.sh | bash",
        "linux": "curl -fsSL https://claude.ai/install.sh | bash",
    },
    "gitleaks": {
        "windows": "winget install gitleaks",
        "macos": "brew install gitleaks",
    },
    "dotnet": {
        "windows": "winget install Microsoft.DotNet.SDK.{maior}",
        "macos": "brew install --cask dotnet-sdk",
    },
    "speckit": {
        "windows": "uvx --from git+https://github.com/github/spec-kit.git specify init --here --integration claude",
        "macos": "uvx --from git+https://github.com/github/spec-kit.git specify init --here --integration claude",
        "linux": "uvx --from git+https://github.com/github/spec-kit.git specify init --here --integration claude",
    },
}


def comando(nome: str, **valores: str) -> str:
    return COMANDOS.get(nome, {}).get(sistema(), "").format(**valores)


def confere_bash() -> Dependencia:
    versao = _versao(casca.interpretador(), "--version")
    if not versao:
        return Dependencia(
            "bash",
            Estado.FALTA,
            "o bash nao roda; no Windows ele vem com o Git for Windows",
            comando("bash"),
        )
    return Dependencia("bash", Estado.OK, versao)


def confere_claude() -> Dependencia:
    versao = _versao("claude", "--version")
    if not versao:
        return Dependencia(
            "claude",
            Estado.FALTA,
            "o Claude Code nao esta no caminho de busca: o laco e os revisores rodam nele",
            comando("claude"),
        )
    return Dependencia("claude", Estado.OK, versao)


def confere_gitleaks(raiz: Path) -> Dependencia:
    binario = segredo.binario(raiz)
    if binario is None:
        return Dependencia(
            "gitleaks",
            Estado.FALTA,
            "sem ele o portao retem todo commit; a janela pode baixar a versao conferida "
            "para dentro da instalacao",
            comando("gitleaks"),
        )
    onde = "na instalacao" if binario != "gitleaks" else "no caminho de busca"
    return Dependencia("gitleaks", Estado.OK, f"{_versao(binario, 'version')} ({onde})")


def _sdks() -> list[str]:
    if shutil.which("dotnet") is None:
        return []
    try:
        concluido = subprocess.run(
            ["dotnet", "--list-sdks"], capture_output=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    texto = concluido.stdout.decode("utf-8", "replace")
    return [linha.split()[0] for linha in texto.splitlines() if linha.strip()]


def confere_dotnet(descoberta: Descoberta) -> Dependencia | None:
    """So quando o repositorio e .NET; o SDK do `global.json`, quando ele fixa um."""
    if not descoberta.dotnet:
        return None
    maior = (descoberta.sdk.split(".")[0] if descoberta.sdk else "") or "10"
    instalados = _sdks()
    if not instalados:
        return Dependencia(
            "dotnet",
            Estado.FALTA,
            "o SDK do .NET nao esta no caminho de busca: o portao compila e testa com ele",
            comando("dotnet", maior=maior),
        )
    if descoberta.sdk and descoberta.sdk not in instalados:
        return Dependencia(
            "dotnet",
            Estado.AVISO,
            f"o global.json pede o SDK {descoberta.sdk}; instalados: {', '.join(instalados)}",
            comando("dotnet", maior=maior),
        )
    return Dependencia("dotnet", Estado.OK, f"SDKs: {', '.join(instalados)}")


def confere_speckit(raiz: Path) -> Dependencia:
    try:
        forma = feature.forma_do_implement(raiz)
    except feature.ImplementAusente as ausente:
        return Dependencia("Spec Kit", Estado.FALTA, str(ausente), comando("speckit"))
    aviso = feature.aviso_de_versao(raiz)
    versao = feature.versao_do_repositorio(raiz) or "?"
    if aviso:
        return Dependencia("Spec Kit", Estado.AVISO, aviso)
    return Dependencia("Spec Kit", Estado.OK, f"{versao}, implement por {forma}")


def confere(raiz: Path, descoberta: Descoberta) -> list[Dependencia]:
    conferidas = [
        confere_bash(),
        confere_claude(),
        confere_gitleaks(raiz),
        confere_dotnet(descoberta),
        confere_speckit(raiz),
    ]
    return [dependencia for dependencia in conferidas if dependencia is not None]


@dataclass(frozen=True)
class Raiz:
    """Se a pasta escolhida pode receber o harness, e o que ja esta nela."""

    problemas: tuple[str, ...]
    instalado: bool
    versionado: bool
    versao_instalada: str


def confere_a_raiz(pasta: Path) -> Raiz:
    problemas = []
    if not (pasta / ".git").exists():
        problemas.append("nao e a raiz de um repositorio git (falta .git/ nesta pasta)")
    if not ((pasta / ".specify").is_dir() and (pasta / "specs").is_dir()):
        problemas.append(
            "nao e um consumidor do Spec Kit: faltam .specify/ e specs/ "
            "(rode o specify init antes)"
        )
    harness = pasta / ".claude" / "harness"
    return Raiz(
        problemas=tuple(problemas),
        instalado=(harness / "perfil.sh").is_file(),
        versionado=(pasta / ".loopproof" / "perfil.sh").is_file(),
        versao_instalada=_le_versao(harness / "versao.json"),
    )


def _le_versao(arquivo: Path) -> str:
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    versao = dados.get("versao", "") if isinstance(dados, dict) else ""
    return versao if isinstance(versao, str) and re.match(r"^[\w.+-]+$", versao) else ""
