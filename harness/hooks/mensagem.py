"""A mensagem do commit de uma tarefa, pelas regras que o perfil declara.

Quem commita e sempre o portao, ou o laco quando o portao esta desligado; as regras dizem so
como a mensagem sai. Elas importam alem de gosto: um time com gancho `commit-msg` que exige um
formato recusaria a mensagem fora dele, e a tarefa bloquearia em tres tentativas sem defeito
nenhum no codigo.

Tres formatos:
  * `titulo` — a descricao da tarefa, como o `tasks.md` a escreve (o padrao);
  * `conventional` — `tipo: descricao`, com o tipo tirado de uma tabela por fase ou secao;
  * `modelo` — um texto livre com os campos `{id}`, `{titulo}`, `{feature}`, `{historia}` e
    `{fase}`.

Os rodapes vao num paragrafo proprio, no formato de trailer do git, para quem le o historico
achar a tarefa e a sessao de cada commit.

Alem da mensagem, a forma do commit: quem o assina como autor — o `git config` de quem roda,
ou uma identidade propria do laco — e se ele sai assinado criptograficamente.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import casca
from tarefas import Tarefa

FORMATOS = ("titulo", "conventional", "modelo")
RODAPES = ("tarefa", "sessao")
ASSINATURAS = ("herda", "nunca", "exigir")
TETO_DA_PROVA_DE_ASSINATURA = 30
RODAPE_SEM_PORTAO = "Portao: desligado"
# A ordem conta: a primeira chave contida na secao ou na fase da tarefa da o tipo, e `*` vale
# para todas. Tarefa de teste vive na secao "Tests for User Story N"; preparacao, na fase
# "Setup".
TIPOS_PADRAO = ("Tests=test", "Setup=chore", "*=feat")


class _CamposConhecidos(dict[str, str]):
    """Campo que o modelo cita e que nao existe fica escrito como esta, e nao derruba o commit."""

    def __missing__(self, chave: str) -> str:
        return "{" + chave + "}"


@dataclass(frozen=True)
class Regras:
    formato: str = "titulo"
    modelo: str = "{titulo}"
    com_id: bool = False
    tipos: tuple[str, ...] = TIPOS_PADRAO
    rodapes: tuple[str, ...] = ()
    # Vazio herda o `git config` de quem roda o laco.
    autor_nome: str = ""
    autor_email: str = ""
    assinatura: str = "herda"


def argumentos_do_commit(regras: Regras, paragrafos: list[str]) -> list[str]:
    """O `git commit` inteiro, sem o `git`, com a identidade e a assinatura que o perfil pede.

    A identidade vale para autor e para quem commita: separar no historico o que o laco
    commitou e o motivo de declara-la. Assinatura `nunca` desliga a do `git config`, e
    `exigir` a pede mesmo sem ela estar ligada.
    """
    globais: list[str] = []
    if regras.autor_nome:
        globais += ["-c", f"user.name={regras.autor_nome}"]
        globais += ["-c", f"user.email={regras.autor_email}"]
    if regras.assinatura == "nunca":
        globais += ["-c", "commit.gpgsign=false"]
    locais = ["-S"] if regras.assinatura == "exigir" else []
    mensagem = [parte for paragrafo in paragrafos for parte in ("-m", paragrafo)]
    return [*globais, "commit", *locais, *mensagem]


def assina(regras: Regras, raiz: Path) -> bool:
    """O commit do laco vai sair assinado: pedido pelo perfil, ou herdado do `git config`."""
    if regras.assinatura != "herda":
        return regras.assinatura == "exigir"
    ligada = subprocess.run(
        ["git", "-C", str(raiz), "config", "--bool", "--get", "commit.gpgsign"],
        capture_output=True,
        text=True,
        check=False,
    )
    return ligada.stdout.strip() == "true"


def confere_assinatura(regras: Regras, raiz: Path) -> str | None:
    """Por que a assinatura nao funcionaria sem pergunta; `None` quando funciona ou nao ha.

    O portao commita de dentro de um gancho, sem terminal: uma assinatura que pede senha o
    deixaria parado ate o teto de tempo. A prova assina um objeto solto, que nao entra em
    branch nenhuma, com a entrada fechada e um teto proprio.
    """
    if not assina(regras, raiz):
        return None
    globais: list[str] = []
    if regras.autor_nome:
        globais += ["-c", f"user.name={regras.autor_nome}"]
        globais += ["-c", f"user.email={regras.autor_email}"]
    prova = ["git", "-C", str(raiz), *globais, "commit-tree", "-S", "HEAD^{tree}"]
    try:
        assinado = subprocess.run(
            [*prova, "-m", "prova de assinatura do laco"],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=TETO_DA_PROVA_DE_ASSINATURA,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "a assinatura do commit pediu interacao e nao respondeu a tempo"
    if assinado.returncode != 0:
        detalhe = assinado.stderr.strip().splitlines()
        return "a assinatura do commit falhou: " + (
            detalhe[0] if detalhe else "sem detalhe"
        )
    return None


def tipo(tarefa: Tarefa, tipos: tuple[str, ...]) -> str:
    """O tipo do Conventional Commits pela primeira regra que casa com a secao ou a fase."""
    onde = f"{tarefa.secao or ''} {tarefa.fase}".casefold()
    for regra in tipos:
        chave, igual, valor = regra.partition("=")
        if not igual:
            continue
        if chave == "*" or chave.casefold() in onde:
            return valor
    return "feat"


def titulo(tarefa: Tarefa, regras: Regras, feature: str) -> str:
    if regras.formato == "modelo":
        campos = _CamposConhecidos(
            id=tarefa.id,
            titulo=tarefa.descricao,
            feature=feature,
            historia=tarefa.historia or "",
            fase=tarefa.fase,
        )
        return regras.modelo.format_map(campos)
    corpo = f"{tarefa.id} {tarefa.descricao}" if regras.com_id else tarefa.descricao
    if regras.formato == "conventional":
        return f"{tipo(tarefa, regras.tipos)}: {corpo}"
    return corpo


def rodapes(tarefa: Tarefa, regras: Regras, sessao: str, sem_portao: bool) -> list[str]:
    linhas = []
    if "tarefa" in regras.rodapes:
        linhas.append(f"Tarefa: {tarefa.id}")
    if "sessao" in regras.rodapes and sessao:
        linhas.append(f"Sessao: {sessao}")
    if sem_portao:
        linhas.append(RODAPE_SEM_PORTAO)
    return linhas


def paragrafos(
    tarefa: Tarefa,
    regras: Regras,
    feature: str,
    sessao: str = "",
    sem_portao: bool = False,
) -> list[str]:
    """A mensagem em paragrafos, cada um para um `-m` do `git commit`."""
    finais = rodapes(tarefa, regras, sessao, sem_portao)
    cabeca = titulo(tarefa, regras, feature)
    return [cabeca, "\n".join(finais)] if finais else [cabeca]


SESSAO_DE_EXEMPLO = "00000000-0000-0000-0000-000000000000"
TETO_DO_GANCHO = 30


def gancho_de_mensagem(raiz: Path) -> Path | None:
    """O `commit-msg` que o repositorio roda, onde quer que os ganchos dele morem."""
    resolvido = subprocess.run(
        ["git", "-C", str(raiz), "rev-parse", "--git-path", "hooks/commit-msg"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if not resolvido:
        return None
    caminho = Path(casca.caminho_nativo(resolvido))
    caminho = caminho if caminho.is_absolute() else raiz / caminho
    return caminho if caminho.is_file() else None


def confere_com_o_gancho(
    regras: Regras, raiz: Path, tarefa: Tarefa, feature: str
) -> str | None:
    """Por que o `commit-msg` do time recusaria a mensagem do laco; `None` quando aceita.

    Os ganchos do time sao sempre respeitados — o portao nunca usa `--no-verify` —, e por
    isso a mensagem e conferida antes da rodada, numa tarefa de verdade da fila.
    """
    gancho = gancho_de_mensagem(raiz)
    if gancho is None:
        return None
    texto = "\n\n".join(paragrafos(tarefa, regras, feature, SESSAO_DE_EXEMPLO)) + "\n"
    with tempfile.TemporaryDirectory() as rascunho:
        arquivo = Path(rascunho) / "COMMIT_EDITMSG"
        arquivo.write_text(texto, encoding="utf-8", newline="\n")
        try:
            conferido = subprocess.run(
                [casca.interpretador(), gancho.as_posix(), arquivo.as_posix()],
                cwd=raiz,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=TETO_DO_GANCHO,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "o gancho commit-msg do repositorio nao respondeu a tempo"
    if conferido.returncode == 0:
        return None
    detalhe = (conferido.stderr or conferido.stdout).strip().splitlines()
    return (
        "o gancho commit-msg do repositorio recusa a mensagem no formato do perfil"
        + (f": {detalhe[0]}" if detalhe else "")
        + f" (mensagem: {texto.splitlines()[0]!r})"
    )


def de_valores(
    escalares: Mapping[str, str], listas: Mapping[str, tuple[str, ...]]
) -> Regras:
    """As regras lidas do perfil; formato ou rodape desconhecido e erro de quem declarou."""
    formato = escalares.get("PERFIL_COMMIT_FORMATO") or "titulo"
    if formato not in FORMATOS:
        raise ValueError(
            f"PERFIL_COMMIT_FORMATO={formato!r} nao e um formato: use {', '.join(FORMATOS)}"
        )
    pedidos = tuple(r for r in listas.get("PERFIL_COMMIT_RODAPES", ()) if r)
    estranhos = [r for r in pedidos if r not in RODAPES]
    if estranhos:
        raise ValueError(
            f"PERFIL_COMMIT_RODAPES tem {', '.join(estranhos)}: use {', '.join(RODAPES)}"
        )
    nome = escalares.get("PERFIL_COMMIT_AUTOR_NOME", "").strip()
    email = escalares.get("PERFIL_COMMIT_AUTOR_EMAIL", "").strip()
    if bool(nome) != bool(email):
        raise ValueError(
            "PERFIL_COMMIT_AUTOR_NOME e PERFIL_COMMIT_AUTOR_EMAIL vao juntos: "
            "declare os dois, ou nenhum para herdar o git config"
        )
    assinatura = escalares.get("PERFIL_COMMIT_ASSINATURA") or "herda"
    if assinatura not in ASSINATURAS:
        raise ValueError(
            f"PERFIL_COMMIT_ASSINATURA={assinatura!r}: use {', '.join(ASSINATURAS)}"
        )
    return Regras(
        formato=formato,
        modelo=escalares.get("PERFIL_COMMIT_MODELO") or "{titulo}",
        com_id=escalares.get("PERFIL_COMMIT_ID") == "1",
        tipos=tuple(t for t in listas.get("PERFIL_COMMIT_TIPOS", ()) if t)
        or TIPOS_PADRAO,
        rodapes=pedidos,
        autor_nome=nome,
        autor_email=email,
        assinatura=assinatura,
    )
