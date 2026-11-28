"""Linha de comando da fila do Spec Kit e do estado do laco, para os ganchos e o laco em bash.

Uso:
    uv run --no-project --quiet fila.py --raiz <repo> [--manual F/T007 ...] [--teto 3] <comando>

Comandos:
    caminho                    o tasks.md da feature apontada
    valida                     sai com 1, dizendo por que, se o tasks.md nao segue o template
    versao                     imprime o aviso de versao do Spec Kit, se houver
    campo <id> <campo>         Estado | Tentativas | Bloqueio | Fila | Titulo
    bloco <id>                 a tarefa no contexto da fase, com o escopo declarado
    grava <id> <campo>=<valor> atualiza o estado do laco da tarefa
    tentativa <id> <resumo>    conta uma tentativa; sai com 10 quando ela bloqueou a tarefa
    em-andamento               a tarefa em andamento; sai com 2 se houver mais de uma
    bloqueadas                 as tarefas bloqueadas, uma por linha
    seleciona                  executar <id> | concluida | parada, e as linhas que explicam
    vermelho-esperado <id> <saida-do-teste>
                               sai com 0 quando o vermelho e so dos testes novos da tarefa

Saida de erro e de mensagem vai para o fluxo de erro; o fluxo padrao so leva o valor pedido,
para o bash capturar sem filtro.
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

import estado as estado_do_laco
from elegibilidade import Desfecho, seleciona
from feature import Feature, FeatureNaoApontada, aviso_de_versao, resolve
from tarefas import Fila, ForaDoTemplate, le_fila
from vermelho import vermelho_esperado

SAIDA_ERRO = 1
SAIDA_AMBIGUA = 2
SAIDA_BLOQUEOU = 10


class Contexto:
    """A feature apontada, a fila dela e o estado do laco, lidos so quando o comando pede."""

    def __init__(self, raiz: Path, manuais: list[str], teto: int) -> None:
        self.raiz = raiz
        self.teto = teto
        self.feature: Feature = resolve(raiz)
        self.manuais = frozenset(
            m.split("/", 1)[1] for m in manuais if m.startswith(f"{self.feature.nome}/")
        )
        self.estado = estado_do_laco.Estado.carrega(
            estado_do_laco.caminho(raiz, self.feature.nome)
        )

    def fila(self) -> Fila:
        return le_fila(self.feature.tasks.read_text(encoding="utf-8"))


def _campo(contexto: Contexto, id_tarefa: str, nome: str) -> str:
    fila = contexto.fila()
    tarefa = fila.tarefa(id_tarefa)
    if tarefa is None:
        raise KeyError(f"a tarefa {id_tarefa} nao esta em {contexto.feature.tasks}")
    estado = contexto.estado
    if nome == "Estado":
        if tarefa.marcada:
            return estado_do_laco.CONCLUIDA
        return estado.estado_de(id_tarefa) or "pendente"
    if nome == "Tentativas":
        return str(estado.tentativas_de(id_tarefa))
    if nome == "Bloqueio":
        return estado.bloqueio_de(id_tarefa)
    if nome == "Fila":
        return "manual" if id_tarefa in contexto.manuais else "loop"
    if nome == "Titulo":
        return tarefa.descricao
    raise KeyError(f"campo desconhecido: {nome}")


def _seleciona(contexto: Contexto) -> list[str]:
    selecao = seleciona(contexto.fila(), contexto.estado, contexto.manuais)
    if selecao.desfecho is Desfecho.EXECUTAR and selecao.tarefa is not None:
        linhas = [f"executar {selecao.tarefa.id}"]
        if selecao.impedidas:
            ids = ", ".join(t.id for t in selecao.impedidas)
            linhas.append(
                f"passando a frente de {ids}, que nao seguram {selecao.tarefa.id}"
            )
        return linhas
    linhas = [selecao.desfecho.value]
    for tarefa in selecao.impedidas:
        if tarefa.id in selecao.bloqueios:
            linhas.append(f"{tarefa.id} bloqueada: {selecao.bloqueios[tarefa.id]}")
        else:
            linhas.append(f"{tarefa.id} manual: {tarefa.descricao}")
    if selecao.motivo:
        linhas.append(selecao.motivo)
    return linhas


def _executa(argumentos: argparse.Namespace) -> int:
    raiz = Path(argumentos.raiz)
    comando: list[str] = argumentos.comando
    nome, resto = comando[0], comando[1:]

    if nome == "versao":
        aviso = aviso_de_versao(raiz)
        if aviso:
            print(aviso)
        return 0

    contexto = Contexto(raiz, argumentos.manual, argumentos.teto)
    if nome == "caminho":
        print(contexto.feature.tasks.as_posix())
    elif nome == "valida":
        contexto.fila()
    elif nome == "campo" and len(resto) == 2:
        print(_campo(contexto, resto[0], resto[1]))
    elif nome == "bloco" and len(resto) == 1:
        print(contexto.fila().bloco(resto[0]))
    elif nome == "grava" and len(resto) >= 2:
        campos = dict(atribuicao.split("=", 1) for atribuicao in resto[1:])
        contexto.estado.grava(resto[0], **campos)
    elif nome == "tentativa" and len(resto) == 2:
        if contexto.estado.registra_tentativa(resto[0], resto[1], contexto.teto):
            return SAIDA_BLOQUEOU
    elif nome == "em-andamento":
        abertas = {t.id for t in contexto.fila().abertas()}
        ids = [
            i
            for i in contexto.estado.com_estado(estado_do_laco.EM_ANDAMENTO)
            if i in abertas
        ]
        if len(ids) > 1:
            print(f"mais de uma tarefa em andamento: {', '.join(ids)}", file=sys.stderr)
            return SAIDA_AMBIGUA
        if ids:
            print(ids[0])
    elif nome == "bloqueadas":
        abertas = {t.id for t in contexto.fila().abertas()}
        for id_tarefa in contexto.estado.com_estado(estado_do_laco.BLOQUEADA):
            if id_tarefa in abertas:
                print(id_tarefa)
    elif nome == "seleciona":
        print("\n".join(_seleciona(contexto)))
    elif nome == "vermelho-esperado" and len(resto) == 2:
        tarefa = contexto.fila().tarefa(resto[0])
        if tarefa is None or not tarefa.de_teste:
            return SAIDA_ERRO
        saida = Path(resto[1]).read_text(encoding="utf-8", errors="replace")
        aceito, falhos = vermelho_esperado(saida, raiz)
        print(", ".join(sorted(falhos)))
        return 0 if aceito else SAIDA_ERRO
    else:
        print(__doc__, file=sys.stderr)
        return SAIDA_ERRO
    return 0


def main(argv: list[str]) -> int:
    # O bash do Windows compara byte a byte o que captura; fim de linha do Windows sujaria cada
    # valor com um `\r`.
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(newline="\n", encoding="utf-8")
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--raiz", required=True)
    parser.add_argument("--manual", action="append", default=[])
    parser.add_argument("--teto", type=int, default=3)
    parser.add_argument("comando", nargs=argparse.REMAINDER)
    argumentos = parser.parse_args(argv)
    if not argumentos.comando:
        print(__doc__, file=sys.stderr)
        return SAIDA_ERRO
    try:
        return _executa(argumentos)
    except (FeatureNaoApontada, ForaDoTemplate, KeyError) as erro:
        mensagem = erro.args[0] if erro.args else str(erro)
        print(mensagem, file=sys.stderr)
        return SAIDA_ERRO


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
