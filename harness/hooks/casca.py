"""Execucao de comando externo pelo `bash`, como os ganchos em bash executavam.

O portao roda comando declarado no perfil, a suite de teste, a varredura de segredo e o
revisor. Tudo isso passa pelo `bash`, e nao direto pelo sistema, por tres razoes que valem em
toda plataforma: o comando do perfil e linha de shell, com aspas e redirecionamento; a busca do
binario tem de ser a do caminho de busca do `bash`, que e a que o perfil e a pessoa conhecem; e
no Windows o binario pode ser um script sem extensao, que so o `bash` sabe executar.

O `bash` e o primeiro do caminho de busca. No Windows o sistema procuraria antes no diretorio
do sistema, onde pode haver outro `bash` que nao e o da maquina de quem roda o laco. Quem roda
fora de um gancho, com um caminho de busca que nao comeca pelo `bash` do Git, escolhe o dele
em `BASH`.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Resultado:
    codigo: int
    saida: str

    @property
    def ok(self) -> bool:
        return self.codigo == 0


UNIDADE_DO_GIT_BASH = re.compile(r"^/([A-Za-z])(/.*)?$")

BASH: str | None = None

# No Windows a busca de executavel olha a pasta atual antes do caminho de busca. Aberta de
# dentro de um repositorio, a janela rodaria o `bash.exe`, o `git.exe` ou o `gitleaks.exe` que
# estivesse na raiz dele no lugar do da maquina; aberta de `system32`, acharia o lancador do WSL
# como `.\bash.EXE`. A variavel desliga essa busca para este processo e os filhos, como o
# Claude Code ja faz nas sessoes dele.
if os.name == "nt":
    os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")


def _lancador_do_wsl(caminho: str) -> bool:
    """O `bash.exe` do sistema e o da loja nao sao um bash: abrem o WSL, que pode nem existir."""
    partes = {parte.lower() for parte in Path(caminho).resolve().parts}
    return "system32" in partes or "windowsapps" in partes


def _bash_do_git() -> str | None:
    """O `bash` que o Git for Windows instala, achado a partir do `git` do caminho de busca.

    O `git` fica em `<Git>/cmd/` ou em `<Git>/mingw64/bin/`; o `bash` em `<Git>/bin/`, que e o
    embrulho que o atalho do Git Bash usa, e em `<Git>/usr/bin/`, que e o binario. O embrulho
    vem antes: so chega aqui quem esta fora do Git Bash, e o binario sozinho nao tem no caminho
    de busca nem o `dirname` que os scripts do harness usam; o embrulho o monta como o Git Bash.
    """
    git = shutil.which("git")
    if git is None:
        return None
    pasta = Path(git).resolve().parent
    for raiz in (pasta.parent, pasta.parent.parent):
        for candidato in (raiz / "bin" / "bash.exe", raiz / "usr" / "bin" / "bash.exe"):
            if candidato.is_file():
                return str(candidato)
    return None


def interpretador() -> str:
    """O `bash` que roda os comandos: o declarado, senao o primeiro do caminho de busca.

    No Windows, aberto fora do Git Bash — pelo PowerShell, por um atalho —, o primeiro do
    caminho de busca costuma ser o lancador do WSL; ai vale o do Git for Windows.
    """
    if BASH:
        return BASH
    achado = shutil.which("bash")
    if os.name == "nt" and (achado is None or _lancador_do_wsl(achado)):
        return _bash_do_git() or achado or "bash"
    return achado or "bash"


def roda(
    script: str,
    *argumentos: str,
    cwd: Path | None = None,
    entrada: str | None = None,
    ambiente: Mapping[str, str] | None = None,
    junta_erro: bool = True,
    descarta_erro: bool = False,
    tempo: float | None = None,
) -> Resultado:
    """Roda `script` com os argumentos em `$1`, `$2`...; a saida volta sem as quebras finais.

    Tirar as quebras finais e o que a substituicao de comando do `bash` faz, e as mensagens e os
    relatorios foram escritos contando com isso. Estourar o tempo devolve codigo 124, o mesmo
    do `timeout` do coreutils.
    """
    env = dict(os.environ)
    if ambiente:
        env.update(ambiente)
    erro: int | None = subprocess.STDOUT if junta_erro else None
    if descarta_erro:
        erro = subprocess.DEVNULL
    try:
        concluido = subprocess.run(
            [interpretador(), "-c", script, "bash", *argumentos],
            cwd=cwd,
            input=(entrada or "").encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=erro,
            env=env,
            timeout=tempo,
            check=False,
        )
    except subprocess.TimeoutExpired as estouro:
        bruto = estouro.stdout or b""
        return Resultado(124, bruto.decode("utf-8", errors="replace").rstrip("\n"))
    texto = concluido.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return Resultado(concluido.returncode, texto.rstrip("\n"))


def existe(binario: str) -> bool:
    """O binario esta no caminho de busca do `bash`."""
    return roda('command -v "$1" >/dev/null 2>&1', binario).ok


def caminho_nativo(texto: str) -> str:
    """O caminho como o sistema o entende, com barra normal.

    Um caminho que veio do `bash` sem passar por argumento de linha de comando — gravado num
    arquivo, lido de uma variavel — chega como o `bash` o escreve, e no Windows esse e `/c/...`,
    que so o `bash` entende.
    """
    texto = texto.replace("\\", "/")
    if os.name == "nt" and (unidade := UNIDADE_DO_GIT_BASH.match(texto)):
        return f"{unidade.group(1).upper()}:{unidade.group(2) or '/'}"
    return texto
