"""Configuracao comum dos testes do harness.

Os modulos testados vivem em `harness/hooks/`, ao lado dos ganchos que os chamam, e nao num
pacote instalado: o instalador copia o diretorio inteiro para o repositorio consumidor.

Os `tasks.md` publicos e o template do Spec Kit sao de terceiros e nao entram no repositorio.
Eles ficam num cache local, fora do git, e sao baixados na primeira vez pelo `gh`. Sem cache e
sem `gh`, os testes que dependem deles sao pulados, e o motivo diz como obter os arquivos.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "harness" / "hooks"))
# A tela de operacao e um pacote ao lado dos ganchos, importado pela raiz do harness.
sys.path.insert(0, str(RAIZ / "harness"))

CACHE = Path(
    os.environ.get(
        "LOOPPROOF_TASKS_PUBLICOS",
        Path.home() / ".cache" / "loopproof" / "tasks-publicos",
    )
)


@dataclass(frozen=True)
class ArquivoPublico:
    nome: str
    repositorio: str
    caminho: str
    commit: str


ARQUIVOS_PUBLICOS = {
    "debug-mcp-0.9.5": ArquivoPublico(
        "debug-mcp-0.9.5.md",
        "jkolo/debug-mcp",
        "specs/069-mcp-surface-modernization/tasks.md",
        "87f47fb70dc14822301d2aeebf7803ed34332b9c",
    ),
    "kalamdb-1.0.4": ArquivoPublico(
        "kalamdb-1.0.4.md",
        "kalamdb/KalamDB",
        "specs/039-unified-table-transactions/tasks.md",
        "2b166d64351d62d54c247f46b178edb0656b0d69",
    ),
    "mostro-cli-1.2.0": ArquivoPublico(
        "mostro-cli-1.2.0.md",
        "MostroP2P/mostro-cli",
        "specs/022-order-book-limit/tasks.md",
        "99ea2b12f8736157b6cb12324fecf5914fd039c9",
    ),
    "template-1.4.6": ArquivoPublico(
        "tasks-template-1.4.6.md",
        "github/spec-kit",
        "templates/tasks-template.md",
        "main",
    ),
}


def _baixa(arquivo: ArquivoPublico, destino: Path) -> bool:
    if shutil.which("gh") is None:
        return False
    resultado = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{arquivo.repositorio}/contents/{arquivo.caminho}?ref={arquivo.commit}",
            "-H",
            "Accept: application/vnd.github.raw",
        ],
        capture_output=True,
        check=False,
    )
    if resultado.returncode != 0 or not resultado.stdout:
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(resultado.stdout)
    return True


@pytest.fixture
def tasks_publico() -> Callable[[str], str]:
    """Devolve o texto de um `tasks.md` publico pelo nome, baixando-o se faltar no cache."""

    def obtem(nome: str) -> str:
        arquivo = ARQUIVOS_PUBLICOS[nome]
        destino = CACHE / arquivo.nome
        if not destino.is_file() and not _baixa(arquivo, destino):
            pytest.skip(
                f"{arquivo.nome} nao esta em {CACHE} e o gh nao conseguiu baixa-lo de "
                f"{arquivo.repositorio}@{arquivo.commit}"
            )
        return destino.read_text(encoding="utf-8")

    return obtem


@pytest.fixture
def fila_do_fixture() -> Callable[[str, str], str]:
    """O texto do `tasks.md` de um perfil do repositorio de prova."""

    def obtem(perfil: str, feature: str) -> str:
        caminho = (
            RAIZ / "fixture" / "consumidor" / perfil / "specs" / feature / "tasks.md"
        )
        return caminho.read_text(encoding="utf-8")

    return obtem


@pytest.fixture
def assinatura_ssh(tmp_path: Path) -> Callable[[Path], None]:
    """Liga num repositorio a assinatura por SSH com uma chave sem senha, criada para o teste.

    A chave e a configuracao ficam no repositorio do teste: nada toca o `git config` de quem
    roda. Sem `ssh-keygen` no caminho de busca o teste e pulado, porque e ele que o `git`
    chama para assinar e para conferir.
    """
    gerador = shutil.which("ssh-keygen")
    if gerador is None:
        pytest.skip("sem ssh-keygen no caminho de busca")
    chave = tmp_path / "chave-do-teste"
    subprocess.run(
        [
            gerador,
            "-q",
            "-t",
            "ed25519",
            "-N",
            "",
            "-C",
            "laco@local",
            "-f",
            str(chave),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    publica = chave.with_name(chave.name + ".pub").read_text(encoding="utf-8").strip()
    assinantes = tmp_path / "assinantes-permitidos"
    assinantes.write_text(f"laco@local {publica}\n", encoding="utf-8")

    def liga(raiz: Path) -> None:
        for nome, valor in (
            ("gpg.format", "ssh"),
            ("user.signingkey", chave.as_posix()),
            ("gpg.ssh.allowedSignersFile", assinantes.as_posix()),
            ("commit.gpgsign", "true"),
        ):
            subprocess.run(["git", "-C", str(raiz), "config", nome, valor], check=True)

    return liga
