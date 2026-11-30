"""O que da para saber de um repositorio .NET sem perguntar a ninguem e sem chamar modelo.

Cada campo e um fato lido na arvore, nunca um palpite: o que nao se acha fica vazio, e quem
completa e a proposta do agente ou quem instala. A leitura e pelos arquivos rastreados, para
que `bin/`, `obj/` e o que ninguem commitou nao entrem no perfil.

So .NET, porque e o que o repositorio de prova exercita. Outra stack entra com um descobridor
proprio ao lado deste, com ramo no fixture que o prove — nunca como um galho a mais aqui, que
cresceria a cada consumidor sem nada que o verificasse.
"""

from __future__ import annotations

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

SOLUCAO = re.compile(r"\.(slnx|sln)$")
# O que marca um projeto de teste: o SDK de teste da plataforma, ou a propriedade explicita.
PROJETO_DE_TESTE = re.compile(
    r'Include="Microsoft\.NET\.Test\.Sdk"|<IsTestProject>\s*true\s*</IsTestProject>',
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Descoberta:
    """Os fatos .NET de um repositorio, relativos a raiz e com `/` como separador."""

    nome: str
    solucoes: tuple[str, ...] = ()
    suites: tuple[str, ...] = ()
    sdk: str = ""
    editorconfig: bool = False
    avisos_como_erro: bool | None = None
    speckit: bool = False

    @property
    def dotnet(self) -> bool:
        return bool(self.solucoes or self.suites)

    @property
    def alvo(self) -> str:
        """A solution, quando ha exatamente uma; com varias, escolher e de quem conhece."""
        return self.solucoes[0] if len(self.solucoes) == 1 else ""

    def portao(self) -> list[str]:
        """Build sempre; formatacao so com `.editorconfig`, que e onde o time declara o estilo."""
        if not self.dotnet:
            return []
        comandos = ["dotnet build {alvo}"]
        if self.editorconfig:
            comandos.insert(0, "dotnet format whitespace {alvo} --verify-no-changes")
            comandos.append("dotnet format style {alvo} --verify-no-changes")
        return comandos

    def fatos(self) -> list[str]:
        """Cada fato numa linha, para quem instala ler e para o prompt da proposta."""
        linhas = [f"nome do repositorio: {self.nome}"]
        linhas.append(
            "consumidor Spec Kit: sim (.specify/ e specs/)"
            if self.speckit
            else "consumidor Spec Kit: nao achei .specify/ e specs/"
        )
        if not self.dotnet:
            linhas.append(
                "projeto .NET: nenhum solution nem projeto de teste rastreado"
            )
            return linhas
        linhas.append(
            "solution: " + (", ".join(self.solucoes) if self.solucoes else "nenhuma")
        )
        linhas.append(
            "projetos de teste: "
            + (", ".join(self.suites) if self.suites else "nenhum")
        )
        linhas.append(f"SDK fixado no global.json: {self.sdk or 'nenhum'}")
        linhas.append(f".editorconfig na raiz: {'sim' if self.editorconfig else 'nao'}")
        if self.avisos_como_erro is not None:
            estado = "ligado" if self.avisos_como_erro else "desligado"
            linhas.append(f"TreatWarningsAsErrors no Directory.Build.props: {estado}")
        return linhas


def _rastreados(raiz: Path) -> list[str]:
    concluido = subprocess.run(
        ["git", "-C", str(raiz), "ls-files", "-z"],
        capture_output=True,
        check=False,
    )
    if concluido.returncode != 0:
        return []
    return sorted(
        nome for nome in concluido.stdout.decode("utf-8", "replace").split("\0") if nome
    )


def _le(arquivo: Path) -> str:
    try:
        return arquivo.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _sdk(raiz: Path) -> str:
    texto = _le(raiz / "global.json")
    if not texto:
        return ""
    try:
        versao = json.loads(texto).get("sdk", {}).get("version", "")
    except (json.JSONDecodeError, AttributeError):
        return ""
    return versao if isinstance(versao, str) else ""


def _sem_espaco_de_nomes(elemento: ET.Element) -> str:
    return elemento.tag.rsplit("}", 1)[-1]


def _avisos_como_erro(raiz: Path) -> bool | None:
    """O valor de `TreatWarningsAsErrors`, so quando ele nao depende de condicao nenhuma.

    Declarado sob `Condition`, o valor muda com a configuracao ou com o ambiente, e dize-lo
    ligado ou desligado seria escolher um dos ramos por quem le.
    """
    texto = _le(raiz / "Directory.Build.props")
    if not texto:
        return None
    try:
        projeto = ET.fromstring(texto)
    except ET.ParseError:
        return None
    valores: set[str] = set()
    for grupo in projeto.iter():
        if _sem_espaco_de_nomes(grupo) != "PropertyGroup":
            continue
        for propriedade in grupo:
            if _sem_espaco_de_nomes(propriedade) != "TreatWarningsAsErrors":
                continue
            if "Condition" in grupo.attrib or "Condition" in propriedade.attrib:
                return None
            valores.add((propriedade.text or "").strip().lower())
    if len(valores) != 1:
        return None
    valor = valores.pop()
    return {"true": True, "false": False}.get(valor)


def descobre(raiz: Path) -> Descoberta:
    rastreados = _rastreados(raiz)
    projetos = [nome for nome in rastreados if nome.endswith(".csproj")]
    return Descoberta(
        nome=raiz.resolve().name,
        solucoes=tuple(
            nome for nome in rastreados if SOLUCAO.search(nome) and "/" not in nome
        ),
        suites=tuple(
            nome for nome in projetos if PROJETO_DE_TESTE.search(_le(raiz / nome))
        ),
        sdk=_sdk(raiz),
        editorconfig=".editorconfig" in rastreados,
        avisos_como_erro=_avisos_como_erro(raiz),
        speckit=(raiz / ".specify").is_dir() and (raiz / "specs").is_dir(),
    )


def _lista_bash(nome: str, valores: list[str] | tuple[str, ...]) -> list[str]:
    if not valores:
        return [f"{nome}=()"]
    return [f"{nome}=(", *(f'  "{valor}"' for valor in valores), ")"]


def modelo_de_perfil(descoberta: Descoberta) -> str:
    """O perfil comentado com o que foi descoberto, carregavel como esta.

    E o formato que a proposta do agente segue e o que fica quando nao ha proposta. O que o
    modelo omite vale o padrao do harness, que e conservador.
    """
    modo = "referencia" if len(descoberta.suites) > 1 else "todas"
    linhas = [
        "#!/usr/bin/env bash",
        "# Perfil deste repositorio para o harness do laco.",
        "#",
        "# Escrito pela janela do LoopProof a partir do que a arvore mostra; revise antes da",
        "# primeira rodada. Toda variavel omitida fica no padrao do harness, e nenhum padrao",
        "# faz o portao passar por omissao.",
        "#",
        "# shellcheck shell=bash",
        "",
        f'PERFIL_NOME="{descoberta.nome}"',
        "",
        "# Solution ou projeto que o portao compila, relativo a raiz. Vazio: o portao procura",
        "# a primeira solution rastreada.",
        f'PERFIL_ALVO="{descoberta.alvo}"',
        "",
        "# Comandos do portao, em ordem; {alvo} vira o PERFIL_ALVO. O teste nao entra aqui:",
        "# ele roda pelas suites abaixo.",
        *_lista_bash("PERFIL_PORTAO", descoberta.portao()),
        "",
        '# Variaveis de ambiente do build e do teste, uma por item: "NOME=valor".',
        "PERFIL_ENV=()",
        "",
        '# Projetos de teste. Com "referencia" o portao roda so as suites que alcancam o que a',
        '# tarefa tocou; com "todas", todas a cada tarefa.',
        *_lista_bash("PERFIL_SUITES", descoberta.suites),
        f'PERFIL_SUITES_MODO="{modo}"',
        "",
        "# O planejamento do Spec Kit e versionado: nao ha arquivo de planejamento a impedir de",
        "# entrar no commit. A regra do comentario que cita procedencia continua ligada.",
        "PERFIL_NAO_VAZAMENTO=0",
        'PERFIL_PRECEDENTES="precedentes.md"',
        "",
        '# Tarefas que o laco nunca executa, como "<feature>/<id>": os ids do Spec Kit',
        "# recomecam a cada feature, entao o id sozinho nomearia outra tarefa em cada uma. A",
        "# razao de cada item vai num comentario ao lado dele.",
        "PERFIL_MANUAL=()",
        "",
        "# Auditoria de seguranca do que varias tarefas compuseram. Omitidas, ela roda so pelo",
        "# botao da janela, le o que mudou desde a ultima auditoria limpa, e um achado para a",
        "# rodada. Quando: PERFIL_AUDITORIA (sob-demanda, checkpoint, fim-da-feature ou a-cada,",
        "# com PERFIL_AUDITORIA_A_CADA tarefas); o que le: PERFIL_AUDITORIA_ESCOPO (acumulado",
        "# ou repositorio); achado: PERFIL_AUDITORIA_ACHADO (para ou segue).",
        "",
    ]
    return "\n".join(linhas)


def modelo_de_contrato(descoberta: Descoberta) -> str:
    """O contrato do repositorio, a parte que so este repositorio tem."""
    alvo = descoberta.alvo or "<solution>"
    portao = [comando.replace("{alvo}", alvo) for comando in descoberta.portao()]
    if descoberta.suites:
        portao.append("dotnet test")
    blocos = [
        f"# Contrato do repositório — {descoberta.nome}",
        "",
        "## Fontes deste repositório",
        "",
        "- Memória do projeto: `.specify/memory/`, todos os arquivos.",
        "- Feature e fila: as que o Spec Kit aponta, em `specs/<feature>/`.",
        "",
        "## Portão de conclusão",
        "",
        "```",
        *(portao or ["(nenhum comando descoberto: declare o portão no perfil)"]),
        "```",
        "",
        "## Como o repositório compila",
        "",
    ]
    if descoberta.avisos_como_erro:
        blocos.append(
            "- `TreatWarningsAsErrors` está **ligado**. Não desligar, não rebaixar: um aviso "
            "derruba o build, e a correção é resolver o aviso."
        )
    blocos.append(
        "- O que o agente não pode afrouxar para o build passar, e os arquivos que nenhuma "
        "tarefa altera."
    )
    return "\n".join(blocos) + "\n"


def modelo_de_precedentes(descoberta: Descoberta) -> str:
    return (
        f"# Precedentes do repositório — {descoberta.nome}\n"
        "\n"
        "Decisões deliberadas que o revisor do portão e a auditoria de segurança não devem "
        "acusar.\nUm item por decisão, no formato `- **o caso** — a razão`, e o caso "
        "específico — o arquivo,\no recurso, a porta —, porque o item dispensa só o que "
        "descreve.\n"
    )
