"""So o laco, assinatura, branch e push, e o gancho commit-msg do time."""

from __future__ import annotations

import os
from pathlib import Path

from apoio import Prova, apaga, git, grava_bruto


def _settings_da_sessao(prova: Prova) -> str:
    return prova.argv_depois("--settings")


# ---- so o laco: sem portao, o commit e do laco e diz que nao passou pelo portao -------------
# O time pode abrir mao do portao por escolha explicita no perfil. A sessao perde os ganchos e
# continua sem poder commitar; o laco commita a tarefa que ganhou o `[X]`, com um rodape, e
# sessao sem o `[X]` conta tentativa. Nada disso pode ser silencioso.


def test_so_o_laco_commita_a_tarefa_marcada(prova: Prova) -> None:
    prova.rearma("nenhum", "PERFIL_SO_LACO=1")
    antes = prova.head()
    st = prova.laco("laco-marca")
    prova.espera_saida(0, st, "so o laco: a tarefa marcada fecha a iteracao")
    prova.espera_texto(
        prova.saida, "portão DESLIGADO", "o laco anuncia que o portao esta desligado"
    )
    configuracao = _settings_da_sessao(prova)
    prova.confere(
        configuracao.endswith("settings-so-laco.json"),
        "a sessao abre sem os ganchos do portao",
        f"--settings veio '{configuracao or '<ausente>'}'",
    )
    prova.confere(
        prova.git("rev-list", "--count", f"{antes}..HEAD") == "1",
        "o laco faz um commit so",
        prova.git("log", "--oneline", f"{antes}..HEAD").replace("\n", " "),
    )
    corpo = prova.git("log", "-1", "--format=%B")
    prova.confere(
        "Portao: desligado" in corpo.split("\n"),
        "o commit diz que nao passou pelo portao",
        corpo.replace("\n", " "),
    )
    prova.espera_texto(
        prova.repo.estado_arq,
        '"portao": "desligado"',
        "a sessao fica registrada como sem portao",
    )
    prova.confere(
        not (prova.hooks / ".turn-task").exists(),
        "sem portao nao sobra marcador de turno",
        "o marcador ficou",
    )


def test_so_o_laco_sem_o_x_conta_tentativa(prova: Prova) -> None:
    prova.rearma("nenhum", "PERFIL_SO_LACO=1")
    antes = prova.head()
    prova.laco("laco-fim-limpo")
    prova.espera_texto(
        prova.saida, r"sem o \[X\]", "so o laco: a sessao sem o [X] e dita"
    )
    prova.espera_estado(
        prova.p.primeira,
        "tentativas",
        "1",
        "sem portao, sessao sem o [X] conta tentativa",
    )
    prova.confere(prova.head() == antes, "sem o [X] nada e commitado", "o HEAD andou")


def test_so_o_laco_com_a_extensao_git_commitando(prova: Prova) -> None:
    prova.rearma("nenhum", "PERFIL_SO_LACO=1", "PERFIL_SO_LACO_COMMIT=extensao-git")
    antes = prova.head()
    st = prova.laco("laco-extensao")
    prova.espera_saida(0, st, "com a extensao commitando, um commit so fecha a tarefa")
    prova.espera_texto(
        prova.saida,
        "commit da extensão git, sem portão",
        "o laco diz que o commit e da extensao",
    )
    prova.confere(
        prova.git("rev-list", "--count", f"{antes}..HEAD") == "1",
        "o commit da extensao fica, sem ser guardado como por fora",
        prova.git("log", "--oneline", f"{antes}..HEAD").replace("\n", " "),
    )
    configuracao = _settings_da_sessao(prova)
    prova.confere(
        not configuracao.endswith("settings-so-laco.json"),
        "a sessao pode rodar o script da extensao",
        f"veio {configuracao}",
    )


# ---- assinatura que nao funciona sem pergunta impede a rodada --------------------------------
# O portao commita de dentro de um gancho, sem terminal; uma assinatura que pede senha o
# deixaria parado ate o teto. O programa de assinatura que falha simula a chave ausente sem
# depender das chaves desta maquina.


def test_assinatura_que_nao_funciona_impede_a_rodada(prova: Prova) -> None:
    prova.rearma("nenhum", "PERFIL_COMMIT_ASSINATURA=exigir")
    prova.git("config", "gpg.program", "false")
    st = prova.laco()
    prova.git("config", "--unset", "gpg.program")
    prova.espera_saida(1, st, "assinatura exigida que nao funciona impede a rodada")
    prova.nega_chamada("sem assinatura funcionando a rodada nao abre sessao")
    prova.espera_texto(
        prova.saida,
        "assinatura do commit falhou",
        "o laco diz que o motivo e a assinatura",
    )


# ---- branch do laco, branch protegida e push ao fim da rodada --------------------------------
# O remoto e um repositorio nu ao lado da copia: o push e provado sem sair da maquina. Com
# LOOPPROOF_REMOTO_DE_PROVA apontando um repositorio de teste de verdade, o push vai para ele,
# com a credencial de quem roda e sem terminal, como o laco o faria, e o cenario apaga no fim a
# branch que enviou. O repositorio precisa ja ter a propria branch padrao, porque o GitHub nao
# apaga a padrao; rode um perfil so, porque os dois enviariam a mesma branch.

REMOTO_DE_VERDADE = os.environ.get("LOOPPROOF_REMOTO_DE_PROVA", "")


def test_branch_do_laco_protegida_e_push(prova: Prova) -> None:
    inicial = prova.repo.ramo_inicial
    do_laco = f"laco/{Path(prova.feature).name}"
    if REMOTO_DE_VERDADE:
        remoto = REMOTO_DE_VERDADE
    else:
        nu = prova.repo.irmao("remoto.git")
        apaga(nu)
        git(prova.destino.parent, "init", "-q", "--bare", str(nu))
        remoto = str(nu)
    prova.git("remote", "add", "origin", remoto)
    prova.rearma(
        "nenhum",
        "PERFIL_COMMIT_BRANCH=feature",
        f"PERFIL_BRANCHES_PROTEGIDAS=({inicial})",
        "PERFIL_PUSH=fim-da-rodada",
    )
    st = prova.laco("laco-commita")
    prova.espera_saida(0, st, "com branch do laco, a rodada commita")
    atual = prova.git("symbolic-ref", "--short", "HEAD")
    prova.confere(
        atual == do_laco,
        "a rodada commita na branch do laco, e nao na protegida",
        f"HEAD em {atual}",
    )
    ref = f"refs/heads/{do_laco}"
    listado = prova.git("ls-remote", "origin", ref).split()
    no_remoto = listado[0] if listado else ""
    prova.confere(
        no_remoto == prova.head(),
        "ao fim da rodada a branch do laco vai para o remoto",
        "o remoto nao tem o commit",
    )
    prova.espera_texto(
        prova.saida, f"push — {do_laco} enviada para origin", "o laco diz o que enviou"
    )
    if REMOTO_DE_VERDADE:
        prova.git("push", "-q", "origin", "--delete", do_laco)
    prova.git("switch", "-q", inicial)
    prova.git("branch", "-q", "-D", do_laco)

    prova.rearma("nenhum", f"PERFIL_BRANCHES_PROTEGIDAS=({inicial})")
    st = prova.laco()
    prova.espera_saida(1, st, "branch protegida impede a rodada")
    prova.nega_chamada("em branch protegida a rodada nao abre sessao")
    prova.espera_texto(
        prova.saida, "protegida no perfil", "o laco diz que a branch e protegida"
    )


# ---- o gancho commit-msg do time confere a mensagem antes da rodada --------------------------
# O portao nunca pula os ganchos do time. Mensagem fora do formato que o gancho exige faria
# todo commit de tarefa ser recusado; o laco confere antes de abrir sessao.

GANCHO_COMMIT_MSG = """#!/bin/sh
case "$(head -n1 "$1")" in
  feat:*|fix:*|chore:*|test:*) exit 0 ;;
esac
echo "mensagem fora do Conventional Commits" >&2
exit 1
"""


def test_o_commit_msg_do_time_confere_a_mensagem(prova: Prova) -> None:
    gancho = prova.repo.ganchos_do_git / "commit-msg"
    grava_bruto(gancho, GANCHO_COMMIT_MSG)
    gancho.chmod(0o755)
    st = prova.laco()
    prova.espera_saida(
        1, st, "mensagem que o commit-msg do time recusa impede a rodada"
    )
    prova.nega_chamada("com a mensagem recusada a rodada nao abre sessao")
    prova.espera_texto(
        prova.saida,
        "fora do Conventional Commits",
        "o laco traz o motivo do gancho do time",
    )
    prova.rearma("nenhum", "PERFIL_COMMIT_FORMATO=conventional")
    prova.laco()
    prova.espera_chamada("no formato que o gancho aceita, a rodada abre sessao")
