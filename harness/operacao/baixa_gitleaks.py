"""O `gitleaks` baixado para dentro da instalacao: versao fixa, resumo conferido, nada no sistema.

O binario oficial da release, na versao que o harness declara, vai para `.claude/harness/bin/`
do repositorio, onde o portao o procura antes do caminho de busca. Nao usa gerenciador de
pacote, nao pede administrador e nao toca em nada fora da instalacao. O resumo de cada arquivo
da release esta escrito aqui, e nao e baixado junto: conferir contra uma lista vinda do mesmo
lugar so provaria que o download nao corrompeu, nao que o arquivo e o publicado. Resumo que nao
confere nao grava nada.

Do arquivo so sai o executavel, lido para a memoria e gravado com nome fixo: o caminho que o
arquivo declara para os membros nunca vira caminho no disco.
"""

from __future__ import annotations

import hashlib
import io
import platform
import tarfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import segredo

VERSAO = "8.30.1"
RELEASES = "https://github.com/gitleaks/gitleaks/releases/download"
# Os resumos SHA-256 publicados na release da versao acima.
RESUMOS = {
    "gitleaks_8.30.1_darwin_arm64.tar.gz": "b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5",
    "gitleaks_8.30.1_darwin_x64.tar.gz": "dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709",
    "gitleaks_8.30.1_linux_arm64.tar.gz": "e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080",
    "gitleaks_8.30.1_linux_x64.tar.gz": "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb",
    "gitleaks_8.30.1_windows_arm64.zip": "b95f5e4f5c425cedca7ee203d9afd29597e692c4924a12ed42f970537c72cc0f",
    "gitleaks_8.30.1_windows_x64.zip": "d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e",
}
# O arquivo da release tem poucos megabytes; o teto so impede que um servidor errado encha a
# memoria.
TETO_DO_DOWNLOAD = 64 * 1024 * 1024
_SISTEMAS = {"Windows": "windows", "Darwin": "darwin", "Linux": "linux"}
_ARQUITETURAS = {
    "amd64": "x64",
    "x86_64": "x64",
    "arm64": "arm64",
    "aarch64": "arm64",
}

Abre = Callable[..., BinaryIO]


@dataclass(frozen=True)
class Baixado:
    """O executavel gravado, ou por que nada foi gravado."""

    caminho: Path | None = None
    motivo: str = ""


def arquivo_da_plataforma(
    sistema: str | None = None, maquina: str | None = None
) -> str | None:
    """O nome do arquivo da release para esta maquina, se a release tem um."""
    nome_do_sistema = _SISTEMAS.get(sistema or platform.system())
    arquitetura = _ARQUITETURAS.get((maquina or platform.machine()).lower())
    if nome_do_sistema is None or arquitetura is None:
        return None
    extensao = "zip" if nome_do_sistema == "windows" else "tar.gz"
    nome = f"gitleaks_{VERSAO}_{nome_do_sistema}_{arquitetura}.{extensao}"
    return nome if nome in RESUMOS else None


def _executavel_do_arquivo(nome: str, dados: bytes) -> bytes | None:
    if nome.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(dados)) as arquivo:
            for membro in arquivo.infolist():
                if not membro.is_dir() and Path(membro.filename).name == "gitleaks.exe":
                    return arquivo.read(membro)
        return None
    with tarfile.open(fileobj=io.BytesIO(dados), mode="r:gz") as arquivo:
        for membro in arquivo.getmembers():
            if membro.isfile() and Path(membro.name).name == "gitleaks":
                lido = arquivo.extractfile(membro)
                return lido.read() if lido is not None else None
    return None


def baixa(
    raiz: Path,
    nome: str | None = None,
    base: str = RELEASES,
    abre: Abre = urllib.request.urlopen,
) -> Baixado:
    """Baixa, confere e grava o executavel em `<raiz>/.claude/harness/bin/`."""
    nome = nome or arquivo_da_plataforma()
    if nome is None or nome not in RESUMOS:
        return Baixado(
            motivo=f"a release {VERSAO} do gitleaks nao tem binario para esta maquina"
        )
    endereco = f"{base}/v{VERSAO}/{nome}"
    try:
        with abre(endereco, timeout=60) as resposta:
            dados = resposta.read(TETO_DO_DOWNLOAD + 1)
    except (urllib.error.URLError, OSError, ValueError) as erro:
        return Baixado(motivo=f"nao consegui baixar {endereco}: {erro}")
    if len(dados) > TETO_DO_DOWNLOAD:
        return Baixado(motivo=f"{endereco} passou de {TETO_DO_DOWNLOAD} bytes")
    if hashlib.sha256(dados).hexdigest() != RESUMOS[nome]:
        return Baixado(
            motivo=f"o resumo de {nome} nao confere com o publicado na release; nada foi gravado"
        )
    try:
        executavel = _executavel_do_arquivo(nome, dados)
    except (zipfile.BadZipFile, tarfile.TarError) as erro:
        return Baixado(motivo=f"{nome} nao abriu: {erro}")
    if executavel is None:
        return Baixado(motivo=f"{nome} nao traz o executavel do gitleaks")
    pasta = raiz / segredo.DA_INSTALACAO
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / ("gitleaks.exe" if nome.endswith(".zip") else "gitleaks")
    temporario = destino.with_name(destino.name + ".novo")
    temporario.write_bytes(executavel)
    temporario.chmod(0o755)
    temporario.replace(destino)
    return Baixado(caminho=destino)
