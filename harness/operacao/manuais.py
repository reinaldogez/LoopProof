"""As tarefas que a proposta do `claude` sugere como manuais, ate quem opera responder.

No clique que deixa o loop pronto, ninguem le o perfil antes de ele valer. A lista de manuais e
a unica escolha da proposta que tira trabalho do laco por inferencia: o agente deduz, lendo o
repositorio, que nenhum agente fecha aquela tarefa sozinho. Um engano ali nao aparece em lugar
nenhum — a tarefa so deixa de rodar. Por isso, no clique, as manuais propostas saem do perfil e
ficam como sugestao ao lado dele, e a aba Rodar pergunta por cada uma.

O caminho detalhado nao passa por aqui: nele a pessoa le o perfil inteiro antes de instalar.
"""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass, replace
from pathlib import Path

import perfil as perfil_do_repositorio

from operacao import preparo, proposta
from operacao.instalacao import DIRETORIO

VARIAVEL = "PERFIL_MANUAL"
_ABRE = re.compile(rf"^{VARIAVEL}=\((.*)$")
# O id vai entre aspas duplas no perfil: nada que o `bash` expanda ou que feche as aspas.
_TAREFA = re.compile(r'^[^\s"$`\\]+$')


@dataclass(frozen=True)
class Sugestao:
    """Uma tarefa como `"<feature>/<id>"`, com a razao que a proposta deu."""

    tarefa: str
    razao: str = ""

    @property
    def feature(self) -> str:
        return self.tarefa.split("/", 1)[0]


# ---- o texto do perfil ----------------------------------------------------------------------


def _sem_comentario(linha: str) -> tuple[str, str]:
    """O codigo e o comentario de uma linha de `bash`, com o `#` fora de aspas."""
    aspas = ""
    for posicao, caractere in enumerate(linha):
        if aspas:
            if caractere == aspas:
                aspas = ""
        elif caractere in "\"'":
            aspas = caractere
        elif caractere == "#" and (posicao == 0 or linha[posicao - 1].isspace()):
            return linha[:posicao], linha[posicao + 1 :].strip()
    return linha, ""


def _lista(linhas: list[str]) -> tuple[int, int, list[str]] | None:
    """Onde a lista comeca e termina, e as linhas de dentro dela; `None` sem lista legivel."""
    for inicio, linha in enumerate(linhas):
        casou = _ABRE.match(linha)
        if not casou:
            continue
        codigo, comentario = _sem_comentario(casou.group(1))
        if codigo.rstrip().endswith(")"):
            dentro = codigo.rstrip()[:-1]
            return (
                inicio,
                inicio,
                [f"{dentro}  # {comentario}" if comentario else dentro],
            )
        dentro_da_lista = [casou.group(1)] if casou.group(1).strip() else []
        for fim in range(inicio + 1, len(linhas)):
            if _sem_comentario(linhas[fim])[0].strip() == ")":
                return inicio, fim, dentro_da_lista
            dentro_da_lista.append(linhas[fim])
        return None
    return None


def _itens(dentro: list[str]) -> list[Sugestao] | None:
    """Cada item com a razao do comentario ao lado dele, ou das linhas de comentario acima."""
    itens: list[Sugestao] = []
    acima: list[str] = []
    for linha in dentro:
        codigo, comentario = _sem_comentario(linha)
        try:
            valores = shlex.split(codigo)
        except ValueError:
            return None
        if not valores:
            if comentario:
                acima.append(comentario)
            continue
        razao = " ".join(parte for parte in (*acima, comentario) if parte)
        itens += [Sugestao(valor, razao) for valor in valores]
        acima = []
    return itens


def separa(perfil: str) -> tuple[str, tuple[Sugestao, ...]]:
    """O perfil com a lista de manuais vazia, e o que ela trazia.

    Lista que nao se le com seguranca fica como esta, sem sugestao: quem chama confere pelo
    `bash` o que o perfil declara depois.
    """
    linhas = perfil.splitlines()
    achada = _lista(linhas)
    if achada is None:
        return perfil, ()
    inicio, fim, dentro = achada
    itens = _itens(dentro)
    if not itens or not all(_TAREFA.match(item.tarefa) for item in itens):
        return perfil, ()
    novas = [*linhas[:inicio], f"{VARIAVEL}=()", *linhas[fim + 1 :]]
    return "\n".join(novas) + "\n", tuple(itens)


def acrescenta(perfil: str, sugestao: Sugestao) -> str:
    """O perfil com a tarefa no fim da lista de manuais, e a razao ao lado."""
    if not _TAREFA.match(sugestao.tarefa):
        raise ValueError(f"id de tarefa que nao cabe no perfil: {sugestao.tarefa!r}")
    razao = " ".join(sugestao.razao.split())
    item = f'  "{sugestao.tarefa}"' + (f"  # {razao}" if razao else "")
    linhas = perfil.splitlines()
    achada = _lista(linhas)
    if achada is None:
        return perfil.rstrip("\n") + f"\n{VARIAVEL}+=(\n{item}\n)\n"
    inicio, fim, dentro = achada
    corpo = [linha for linha in dentro if linha.strip()]
    novas = [*linhas[:inicio], f"{VARIAVEL}=(", *corpo, item, ")", *linhas[fim + 1 :]]
    return "\n".join(novas) + "\n"


# ---- as sugestoes guardadas -----------------------------------------------------------------


def _arquivo(raiz: Path) -> Path:
    return preparo.pasta_do_perfil(raiz, preparo.Lugar.LOCAL) / preparo.SUGESTOES


def le(raiz: Path) -> tuple[Sugestao, ...]:
    try:
        lidas = json.loads(_arquivo(raiz).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    if not isinstance(lidas, list):
        return ()
    return tuple(
        Sugestao(str(item["tarefa"]), str(item.get("razao", "")))
        for item in lidas
        if isinstance(item, dict) and "tarefa" in item
    )


def guarda(raiz: Path, sugestoes: tuple[Sugestao, ...]) -> None:
    arquivo = _arquivo(raiz)
    if not sugestoes:
        arquivo.unlink(missing_ok=True)
        return
    dados = [{"tarefa": s.tarefa, "razao": s.razao} for s in sugestoes]
    arquivo.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def pendentes(raiz: Path, declaradas: tuple[str, ...]) -> tuple[Sugestao, ...]:
    """As sugestoes sem resposta; a que o perfil ja declara, por qualquer caminho, nao conta."""
    return tuple(s for s in le(raiz) if s.tarefa not in declaradas)


def _tira(raiz: Path, sugestao: Sugestao) -> None:
    guarda(raiz, tuple(s for s in le(raiz) if s.tarefa != sugestao.tarefa))


def recusa(raiz: Path, sugestao: Sugestao) -> None:
    _tira(raiz, sugestao)


def _escreve(arquivo: Path, texto: str) -> None:
    """De uma vez: o laco pode ler o perfil a qualquer momento."""
    temporario = arquivo.with_name(arquivo.name + ".novo")
    temporario.write_text(texto, encoding="utf-8", newline="\n")
    temporario.replace(arquivo)


def aceita(raiz: Path, sugestao: Sugestao) -> None:
    """Acrescenta a tarefa ao perfil desta maquina e ao instalado, e tira a sugestao.

    O instalado e o perfil local mais o bloco de escolhas da tela, como o instalador o monta;
    refaze-lo assim poupa reinstalar por uma linha. O texto novo so vale depois de o `bash` o
    carregar e devolver a tarefa entre as manuais.
    """
    local = (
        preparo.pasta_do_perfil(raiz, preparo.Lugar.LOCAL) / perfil_do_repositorio.NOME
    )
    if not local.is_file():
        raise ValueError(
            "o perfil deste repositório não está só nesta máquina; acrescente a tarefa ao "
            f"{VARIAVEL} do perfil do time"
        )
    novo = acrescenta(local.read_text(encoding="utf-8"), sugestao)
    conferido = local.with_name(local.name + ".conferir")
    conferido.write_text(novo, encoding="utf-8", newline="\n")
    try:
        declaradas = perfil_do_repositorio.carrega(conferido).manual
    except perfil_do_repositorio.PerfilInvalido as erro:
        raise ValueError(str(erro)) from erro
    finally:
        conferido.unlink(missing_ok=True)
    if sugestao.tarefa not in declaradas:
        raise ValueError(
            f"o perfil não passou a declarar {sugestao.tarefa} como manual"
        )
    _escreve(local, novo)
    instalado = raiz / DIRETORIO / perfil_do_repositorio.NOME
    if instalado.is_file():
        escolhas = perfil_do_repositorio.escolhas(instalado.read_text(encoding="utf-8"))
        _escreve(
            instalado,
            perfil_do_repositorio.com_escolhas(novo, escolhas) if escolhas else novo,
        )
    _tira(raiz, sugestao)


# ---- no clique ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Gravado:
    """O que o clique gravou: o motivo de nao gravar, as sugestoes e o que ficou declarado."""

    motivo: str = ""
    sugeridas: tuple[Sugestao, ...] = ()
    declaradas: tuple[str, ...] = ()


def grava_sem_as_manuais(raiz: Path, arquivos: proposta.Arquivos) -> Gravado:
    """Grava a proposta so nesta maquina, com as manuais dela guardadas como sugestao.

    Se, depois de separar, o `bash` ainda ler alguma manual no perfil — uma lista escrita de
    um jeito que a separacao nao alcanca —, fica a proposta inteira, e o que ela declara volta
    para ser dito na tela, em vez de valer calado.
    """
    texto, sugeridas = separa(arquivos.perfil)
    motivo = preparo.grava(raiz, replace(arquivos, perfil=texto), preparo.Lugar.LOCAL)
    if motivo:
        return Gravado(motivo)
    local = (
        preparo.pasta_do_perfil(raiz, preparo.Lugar.LOCAL) / perfil_do_repositorio.NOME
    )
    try:
        restantes = perfil_do_repositorio.carrega(local).manual
    except perfil_do_repositorio.PerfilInvalido as erro:
        return Gravado(str(erro))
    if restantes:
        motivo = preparo.grava(raiz, arquivos, preparo.Lugar.LOCAL)
        if motivo:
            return Gravado(motivo)
        try:
            return Gravado(declaradas=perfil_do_repositorio.carrega(local).manual)
        except perfil_do_repositorio.PerfilInvalido as erro:
            return Gravado(str(erro))
    guarda(raiz, sugeridas)
    return Gravado(sugeridas=sugeridas)


def nota(gravado: Gravado) -> str:
    """O que a conclusao do clique diz das manuais."""
    if gravado.sugeridas:
        quantas = len(gravado.sugeridas)
        return (
            f"O claude sugeriu {quantas} "
            f"{'tarefa' if quantas == 1 else 'tarefas'} como manual; aceite ou recuse na aba "
            "Rodar. Até lá, o laço as executa."
        )
    if gravado.declaradas:
        return (
            "O perfil proposto declara como manual, sem passar por você: "
            f"{', '.join(gravado.declaradas)}. Confira o {VARIAVEL} em "
            ".claude/harness/perfil-local/perfil.sh."
        )
    return ""
