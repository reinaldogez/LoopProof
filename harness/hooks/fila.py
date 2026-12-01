"""Linha de comando da fila do Spec Kit e do estado do laco, para os ganchos e o laco em bash.

Uso:
    uv run --no-project --quiet fila.py --raiz <repo> [--manual F/T007 ...] [--teto 3]
        [--ignoravel <padrao> ...] <comando>

Comandos:
    caminho                    o tasks.md da feature apontada
    valida                     sai com 1, dizendo por que, se o tasks.md nao segue o template
    versao                     imprime o aviso de versao do Spec Kit, se houver
    campo <id> <campo>         Estado | Tentativas | Bloqueio | Fila | Titulo
    bloco <id>                 a tarefa no contexto da fase, com o escopo declarado
    grava <id> <campo>=<valor> atualiza o estado do laco da tarefa
    tentativa <id> <resumo>    conta uma tentativa; sai com 10 quando ela bloqueou a tarefa
    bloqueadas                 as tarefas bloqueadas, uma por linha
    seleciona                  executar <id> | concluida | parada, e as linhas que explicam
    fases-abertas              as fases em que o laco ainda tem o que executar, uma por linha,
                               na ordem do arquivo
    pendencias                 o que faria o implement parar para perguntar; sai com 1 se houver
    implement                  o comando que chama o implement na forma instalada
    commit-por-fora            os eventos do implement em que a extensao git do Spec Kit
                               commitaria; sai com 1 se houver
    abre <id> <carimbo>        grava a tarefa em andamento, registra a sessao que vai executa-la
                               e imprime o id dela e o caminho dos logs, sem extensao
    fecha <id> <sessao> <desfecho> [campo=valor ...]
                               completa o registro da sessao com o fim, o desfecho e os
                               campos dados, como commit= e trabalho_guardado=
    confere-marcas <id>        sai com 1, dizendo o que, se o tasks.md mudou fora da tarefa em
                               relacao ao HEAD; com 2 se nao ha HEAD com que comparar
    devolve <id>               a linha da tarefa volta para [ ] e ela fica em andamento
    branch <carimbo>           poe a arvore na branch da rodada, pelo modo do perfil, e a imprime;
                               sai com 1, dizendo por que, em branch protegida ou HEAD solto
    empurra                    com PERFIL_PUSH=fim-da-rodada, envia a branch atual ao remoto e
                               diz o que enviou; sai com 1 quando nao pode
    confere-mensagem           sai com 1, dizendo por que, quando o gancho commit-msg do
                               repositorio recusa a mensagem do perfil na primeira tarefa aberta
    confere-assinatura         sai com 1, dizendo por que, quando o commit vai sair assinado e a
                               assinatura nao funciona sem pedir senha
    fecha-sem-portao <id> [sessao]
                               com o portao desligado: commita a tarefa marcada com [X], com o
                               rodape "Portao: desligado", e imprime o commit; sem o [X], ou com
                               o commit recusado, conta tentativa e sai com 3, ou com 10 quando
                               ela bloqueou a tarefa
    fecha-pela-extensao <id> <base>
                               com o portao desligado e a extensao git commitando: um commit so
                               desde <base>, com o [X], fecha a tarefa; nenhum, ou sem o [X],
                               conta tentativa (3, ou 10 quando bloqueou); mais de um sai com 4
    retomavel                  a tarefa em andamento cuja ultima sessao parou no limite de uso: o
                               id, a sessao e o caminho dos logs, sem extensao; sai com 1 se nao ha
    vermelho-esperado <id> <saida-do-teste>
                               sai com 0 quando o vermelho e so dos testes novos da tarefa
    arvore-suja                o que a arvore tem fora do ignoravel, em `git status --porcelain`;
                               sai com 1 se houver
    commits-por-fora <base> <marcador-do-portao>
                               os commits desde <base> que nao sao o do portao; sai com 1 se houver
    guarda <ref> <mensagem> [base]
                               guarda o trabalho da arvore em <ref>, fora da branch, e volta a
                               arvore a <base>; imprime o commit guardado, ou nada

Saida de erro e de mensagem vai para o fluxo de erro; o fluxo padrao so leva o valor pedido,
para o bash capturar sem filtro.
"""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
import uuid
from pathlib import Path

import arvore
import estado as estado_do_laco
import mensagem
import perfil
import progresso
import ramo
from elegibilidade import Desfecho, seleciona
from extensao_git import CONFIGURACAO, eventos_que_commitam
from feature import (
    Feature,
    FeatureNaoApontada,
    ImplementAusente,
    aviso_de_versao,
    forma_do_implement,
    resolve,
)
from precondicoes import pendencias
from tarefas import Fila, ForaDoTemplate, desmarca, le_fila, mudancas_fora_da_tarefa
from vermelho import vermelho_esperado

SAIDA_ERRO = 1
SAIDA_SEM_BASE = 2
SAIDA_SEM_X = 3
SAIDA_MAIS_DE_UM_COMMIT = 4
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

    def fila_do_head(self) -> Fila | None:
        """A fila como esta no ultimo commit; `None` quando o tasks.md nao esta nele."""
        try:
            relativo = self.feature.tasks.resolve().relative_to(self.raiz.resolve())
        except ValueError:
            return None
        resultado = subprocess.run(
            ["git", "-C", str(self.raiz), "show", f"HEAD:{relativo.as_posix()}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if resultado.returncode != 0:
            return None
        return le_fila(resultado.stdout)


def _confere_marcas(contexto: Contexto, id_tarefa: str) -> int:
    antes = contexto.fila_do_head()
    if antes is None:
        print(
            f"o {contexto.feature.tasks.name} da feature nao esta no ultimo commit; "
            "nao ha com que comparar o que o turno mudou",
            file=sys.stderr,
        )
        return SAIDA_SEM_BASE
    achados = mudancas_fora_da_tarefa(antes, contexto.fila(), id_tarefa)
    for achado in achados:
        print(achado)
    return SAIDA_ERRO if achados else 0


def _abre(contexto: Contexto, id_tarefa: str, carimbo: str) -> list[str]:
    """Registra a sessao que o laco vai abrir e devolve o id dela e o caminho dos seus logs."""
    sessao = str(uuid.uuid4())
    base = estado_do_laco.base_do_log(contexto.feature.nome, id_tarefa, carimbo, sessao)
    contexto.estado.abre_sessao(
        id_tarefa,
        {
            "sessao": sessao,
            "inicio": estado_do_laco.agora(),
            "log_fluxo": f"{base.as_posix()}.jsonl",
            "log_ganchos": f"{base.as_posix()}.log",
        },
    )
    return [sessao, (contexto.raiz / base).as_posix()]


def _fecha_sem_portao(
    contexto: Contexto, ignoravel: list[str], id_tarefa: str, sessao: str = ""
) -> int:
    """Com o portao desligado, o laco fecha a tarefa sozinho: commit se a linha ganhou o `[X]`.

    Nada do que o portao confere roda aqui — build, teste, procedencia, segredo, revisao,
    conferencia da fila. O que sobra e o que o laco sempre fez: um commit por tarefa, com o
    titulo dela, e um rodape que diz a quem le o historico que ele nao passou pelo portao.
    Sessao que termina sem o `[X]` conta tentativa, como contaria uma reprovacao.
    """
    tarefa = contexto.fila().tarefa(id_tarefa)
    if tarefa is None:
        raise KeyError(f"a tarefa {id_tarefa} nao esta em {contexto.feature.tasks}")
    if not tarefa.marcada:
        return _tentativa_sem_portao(
            contexto,
            id_tarefa,
            "a sessao terminou sem o [X] da tarefa, com o portao desligado",
        )
    arvore.prepara(contexto.raiz, ignoravel)
    regras = _regras_de_commit()
    paragrafos = mensagem.paragrafos(
        tarefa, regras, contexto.feature.nome, sessao, sem_portao=True
    )
    commit = subprocess.run(
        [
            "git",
            "-C",
            str(contexto.raiz),
            *mensagem.argumentos_do_commit(regras, paragrafos),
        ],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if commit.returncode != 0:
        detalhe = commit.stderr.decode("utf-8", errors="replace").strip()
        print(f"o commit de {id_tarefa} foi recusado: {detalhe}", file=sys.stderr)
        _devolve(contexto, id_tarefa)
        primeira = detalhe.splitlines()[0] if detalhe else ""
        return _tentativa_sem_portao(
            contexto, id_tarefa, f"commit recusado: {primeira}"
        )
    contexto.estado.grava(id_tarefa, estado=estado_do_laco.CONCLUIDA)
    cabeca = subprocess.run(
        ["git", "-C", str(contexto.raiz), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        check=False,
    )
    print(cabeca.stdout.decode("utf-8", errors="replace").strip())
    return 0


def _perfil_instalado() -> perfil.Perfil:
    """O perfil instalado ao lado; o padrao quando nao ha perfil."""
    try:
        return perfil.exige(Path(__file__).resolve().parent)
    except (perfil.PerfilAusente, perfil.PerfilInvalido):
        return perfil.Perfil()


def _regras_de_commit() -> mensagem.Regras:
    return _perfil_instalado().commit


def _branch(contexto: Contexto, carimbo: str) -> int:
    instalado = _perfil_instalado()
    try:
        nome = ramo.prepara(
            contexto.raiz,
            instalado.branch,
            contexto.feature.nome,
            carimbo,
            instalado.branches_protegidas,
        )
    except ramo.RamoRecusado as recusa:
        print(recusa, file=sys.stderr)
        return SAIDA_ERRO
    print(nome)
    return 0


def _empurra(raiz: Path) -> int:
    instalado = _perfil_instalado()
    if instalado.push != "fim-da-rodada":
        return 0
    try:
        print(ramo.empurra(raiz, instalado.push_remoto, instalado.branches_protegidas))
    except ramo.RamoRecusado as recusa:
        print(recusa, file=sys.stderr)
        return SAIDA_ERRO
    return 0


def _fecha_pela_extensao(contexto: Contexto, id_tarefa: str, base: str) -> int:
    """Com o portao desligado e a extensao `git` do Spec Kit commitando, o laco so confere.

    Um commit so, com o `[X]` da tarefa, fecha a tarefa. Nenhum commit, ou um commit sem o
    `[X]`, e sessao que nao fechou a tarefa e conta tentativa. Mais de um nao e um commit por
    tarefa, e o laco o trata como commit por fora: sai com 4 para ele guardar e parar.
    """
    contados = subprocess.run(
        ["git", "-C", str(contexto.raiz), "rev-list", "--count", f"{base}..HEAD"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    novos = int(contados) if contados.isdigit() else 0
    if novos > 1:
        print(
            f"a extensao git fez {novos} commits na sessao de {id_tarefa}; "
            "o laco espera um so por tarefa",
            file=sys.stderr,
        )
        return SAIDA_MAIS_DE_UM_COMMIT
    tarefa = contexto.fila().tarefa(id_tarefa)
    if novos == 0 or tarefa is None or not tarefa.marcada:
        resumo = (
            "a extensao git nao commitou nada na sessao"
            if novos == 0
            else "o commit da extensao git nao traz o [X] da tarefa"
        )
        return _tentativa_sem_portao(contexto, id_tarefa, resumo)
    contexto.estado.grava(id_tarefa, estado=estado_do_laco.CONCLUIDA)
    cabeca = subprocess.run(
        ["git", "-C", str(contexto.raiz), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    print(cabeca.stdout.strip())
    return 0


def _retomavel(contexto: Contexto) -> int:
    parada = contexto.estado.parada_no_limite()
    if parada is None:
        print(
            "nenhuma tarefa em andamento parou no limite de uso nesta feature",
            file=sys.stderr,
        )
        return SAIDA_ERRO
    id_tarefa, sessao = parada
    fluxo = sessao.get("log_fluxo", "")
    print(id_tarefa)
    print(sessao.get("sessao", ""))
    print((contexto.raiz / fluxo.removesuffix(".jsonl")).as_posix() if fluxo else "")
    return 0


def _tentativa_sem_portao(contexto: Contexto, id_tarefa: str, resumo: str) -> int:
    bloqueou = contexto.estado.registra_tentativa(id_tarefa, resumo, contexto.teto)
    tentativas = contexto.estado.tentativas_de(id_tarefa)
    print(
        f"{id_tarefa}: {resumo} — tentativa {tentativas}/{contexto.teto}.",
        file=sys.stderr,
    )
    return SAIDA_BLOQUEOU if bloqueou else SAIDA_SEM_X


def _devolve(contexto: Contexto, id_tarefa: str) -> None:
    arquivo = contexto.feature.tasks
    with arquivo.open(encoding="utf-8", newline="") as entrada:
        texto = entrada.read()
    with arquivo.open("w", encoding="utf-8", newline="") as saida:
        saida.write(desmarca(texto, id_tarefa))
    contexto.estado.grava(id_tarefa, estado=estado_do_laco.EM_ANDAMENTO)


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

    if nome == "implement":
        print(forma_do_implement(raiz))
        return 0

    if nome == "arvore-suja":
        sujas = arvore.sujeira(raiz, argumentos.ignoravel)
        for linha in sujas:
            print(linha)
        return SAIDA_ERRO if sujas else 0

    if nome == "commits-por-fora" and len(resto) == 2:
        por_fora = arvore.commits_por_fora(raiz, resto[0], Path(resto[1]))
        for linha in por_fora:
            print(linha)
        return SAIDA_ERRO if por_fora else 0

    if nome == "guarda" and len(resto) in (2, 3):
        guardado = arvore.guarda(raiz, *resto)
        if guardado:
            print(guardado)
        return 0

    if nome == "commit-por-fora":
        eventos = eventos_que_commitam(raiz)
        for evento in eventos:
            print(f"{CONFIGURACAO.as_posix()}: auto_commit.{evento}")
        return SAIDA_ERRO if eventos else 0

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
    elif nome == "bloqueadas":
        abertas = {t.id for t in contexto.fila().abertas()}
        for id_tarefa in contexto.estado.com_estado(estado_do_laco.BLOQUEADA):
            if id_tarefa in abertas:
                print(id_tarefa)
    elif nome == "seleciona":
        print("\n".join(_seleciona(contexto)))
    elif nome == "fases-abertas":
        lido = progresso.calcula(
            contexto.fila(),
            contexto.manuais,
            contexto.estado.com_estado(estado_do_laco.BLOQUEADA),
        )
        for fase in lido.abertas_para_o_laco():
            print(fase.titulo or progresso.SEM_FASE)
    elif nome == "pendencias":
        achados = pendencias(contexto.feature)
        for achado in achados:
            print(achado)
        return SAIDA_ERRO if achados else 0
    elif nome == "abre" and len(resto) == 2:
        for linha in _abre(contexto, resto[0], resto[1]):
            print(linha)
    elif nome == "fecha" and len(resto) >= 3:
        campos = {"fim": estado_do_laco.agora(), "desfecho": resto[2]}
        campos.update(atribuicao.split("=", 1) for atribuicao in resto[3:])
        contexto.estado.fecha_sessao(resto[0], resto[1], **campos)
    elif nome == "confere-marcas" and len(resto) == 1:
        return _confere_marcas(contexto, resto[0])
    elif nome == "devolve" and len(resto) == 1:
        _devolve(contexto, resto[0])
    elif nome == "branch" and len(resto) == 1:
        return _branch(contexto, resto[0])
    elif nome == "empurra":
        return _empurra(raiz)
    elif nome == "confere-mensagem":
        abertas = contexto.fila().abertas()
        if not abertas:
            return 0
        motivo = mensagem.confere_com_o_gancho(
            _regras_de_commit(), raiz, abertas[0], contexto.feature.nome
        )
        if motivo:
            print(motivo, file=sys.stderr)
            return SAIDA_ERRO
    elif nome == "confere-assinatura":
        motivo = mensagem.confere_assinatura(_regras_de_commit(), raiz)
        if motivo:
            print(motivo, file=sys.stderr)
            return SAIDA_ERRO
    elif nome == "fecha-sem-portao" and len(resto) in (1, 2):
        return _fecha_sem_portao(contexto, argumentos.ignoravel, *resto)
    elif nome == "fecha-pela-extensao" and len(resto) == 2:
        return _fecha_pela_extensao(contexto, *resto)
    elif nome == "retomavel":
        return _retomavel(contexto)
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
    parser.add_argument("--ignoravel", action="append", default=[])
    parser.add_argument("comando", nargs=argparse.REMAINDER)
    argumentos = parser.parse_args(argv)
    if not argumentos.comando:
        print(__doc__, file=sys.stderr)
        return SAIDA_ERRO
    try:
        return _executa(argumentos)
    except subprocess.CalledProcessError as erro:
        detalhe = (erro.stderr or b"").decode("utf-8", errors="replace").strip()
        print(f"git {' '.join(erro.cmd[3:])} falhou: {detalhe}", file=sys.stderr)
        return SAIDA_ERRO
    except (FeatureNaoApontada, ForaDoTemplate, ImplementAusente, KeyError) as erro:
        mensagem = erro.args[0] if erro.args else str(erro)
        print(mensagem, file=sys.stderr)
        return SAIDA_ERRO


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
