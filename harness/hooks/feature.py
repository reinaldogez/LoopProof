"""Qual feature do Spec Kit o laco executa, e com que versao do Spec Kit ela foi gerada.

A feature vem de onde o proprio Spec Kit a resolve, na mesma ordem: a variavel
`SPECIFY_FEATURE_DIRECTORY`, depois o `feature_directory` do `.specify/feature.json`. Nada de
convencao de branch, que no Spec Kit e extensao opcional, nem de busca por glob, que escolheria
uma feature que ninguem apontou.

A versao que vale e a copiada para o repositorio, em `.specify/init-options.json`, e nao a do
`specify` instalado em cada maquina.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

VARIAVEL_FEATURE = "SPECIFY_FEATURE_DIRECTORY"
PONTEIRO_FEATURE = Path(".specify") / "feature.json"
OPCOES_INIT = Path(".specify") / "init-options.json"

# Versoes cujo `tasks.md` tem caso de teste no leitor. Uma versao nova entra aqui junto com o
# caso de teste dela, nunca antes.
VERSOES_TESTADAS = ("0.9.5", "1.0.4", "1.4.6")
NUCLEO_DE_VERSAO = re.compile(r"^\d+\.\d+\.\d+")


# As duas formas em que o `specify init --integration claude` instala o implement, com o
# comando que chama cada uma. A skill e a forma atual; o comando e o das versoes anteriores e
# o de quem desliga as skills na inicializacao.
FORMAS_DO_IMPLEMENT = (
    (
        Path(".claude") / "skills" / "speckit-implement" / "SKILL.md",
        "/speckit-implement",
    ),
    (Path(".claude") / "commands" / "speckit.implement.md", "/speckit.implement"),
)


class FeatureNaoApontada(LookupError):
    """Nem a variavel nem o ponteiro do Spec Kit dizem qual feature executar."""


class ImplementAusente(LookupError):
    """O repositorio nao tem o implement do Spec Kit instalado para o Claude Code."""


@dataclass(frozen=True)
class Feature:
    raiz: Path
    diretorio: Path

    @property
    def nome(self) -> str:
        return self.diretorio.name

    @property
    def tasks(self) -> Path:
        return self.diretorio / "tasks.md"


def resolve(raiz: Path, ambiente: dict[str, str] | None = None) -> Feature:
    ambiente = dict(os.environ) if ambiente is None else ambiente
    apontado = ambiente.get(VARIAVEL_FEATURE, "").strip()
    origem = VARIAVEL_FEATURE
    if not apontado:
        apontado = _le_ponteiro(raiz)
        origem = str(PONTEIRO_FEATURE)
    if not apontado:
        raise FeatureNaoApontada(
            f"nenhuma feature apontada: defina {VARIAVEL_FEATURE} ou rode um comando do Spec Kit "
            f"que grave o {PONTEIRO_FEATURE}"
        )
    diretorio = Path(apontado)
    if not diretorio.is_absolute():
        diretorio = raiz / diretorio
    if not (diretorio / "tasks.md").is_file():
        raise FeatureNaoApontada(
            f"a feature apontada por {origem} nao tem tasks.md: {diretorio} "
            f"(confira {VARIAVEL_FEATURE} e o {PONTEIRO_FEATURE})"
        )
    return Feature(raiz=raiz, diretorio=diretorio)


def _le_ponteiro(raiz: Path) -> str:
    ponteiro = raiz / PONTEIRO_FEATURE
    if not ponteiro.is_file():
        return ""
    try:
        dados = json.loads(ponteiro.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return ""
    valor = dados.get("feature_directory", "") if isinstance(dados, dict) else ""
    return valor.strip() if isinstance(valor, str) else ""


def forma_do_implement(raiz: Path) -> str:
    """O comando que chama o implement na forma que o repositorio instalou.

    Descoberto, e nao suposto: a forma depende da versao do Spec Kit e das opcoes da
    inicializacao. Com as duas presentes vale a skill, que e a que o Spec Kit atual escreve.
    """
    for arquivo, comando in FORMAS_DO_IMPLEMENT:
        if (raiz / arquivo).is_file():
            return comando
    procurados = " nem ".join(arquivo.as_posix() for arquivo, _ in FORMAS_DO_IMPLEMENT)
    raise ImplementAusente(
        f"o implement do Spec Kit nao esta instalado para o Claude Code: nao achei {procurados}"
        " (rode `specify init --here --integration claude`)"
    )


def versao_do_repositorio(raiz: Path) -> str | None:
    opcoes = raiz / OPCOES_INIT
    if not opcoes.is_file():
        return None
    try:
        dados = json.loads(opcoes.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    valor = dados.get("speckit_version") if isinstance(dados, dict) else None
    return valor if isinstance(valor, str) else None


def aviso_de_versao(raiz: Path) -> str | None:
    """Texto do aviso quando a versao nao e uma das testadas; `None` quando e.

    Aviso, e nao recusa: uma versao nova costuma escrever o mesmo formato. O que recusa e o
    leitor, quando o `tasks.md` de fato nao segue o template.
    """
    testadas = ", ".join(VERSOES_TESTADAS)
    versao = versao_do_repositorio(raiz)
    if versao is None:
        return (
            f"nao achei a versao do Spec Kit em {OPCOES_INIT}; o leitor da fila foi testado "
            f"com {testadas}"
        )
    nucleo = NUCLEO_DE_VERSAO.match(versao)
    if nucleo and nucleo.group(0) in VERSOES_TESTADAS:
        return None
    return (
        f"o Spec Kit deste repositorio e {versao}, fora das versoes testadas ({testadas}); "
        "o laco segue, e para se o tasks.md nao seguir o template"
    )
