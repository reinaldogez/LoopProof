#!/usr/bin/env bash
# Perfil do fixture — postura equivalente a do repositorio de notificacoes.
#
# Aviso NAO tratado como erro, portao de tres comandos contando o teste, suite unica com a
# convencao de sufixo por projeto, e selecao que roda todas as declaradas.
#
# shellcheck shell=bash

PERFIL_NOME="prova-fn"

PERFIL_FILA=".specify/tarefas.md"
PERFIL_FATOS=".specify/repo-facts.md"
PERFIL_ALVO="Prova.slnx"

PERFIL_PORTAO=(
  "dotnet build {alvo}"
  "dotnet format style {alvo} --verify-no-changes"
)

PERFIL_ENV=("PROVA_TWAE=false")

PERFIL_SUITES=(
  "tests/Prova.Nucleo.Tests/Prova.Nucleo.Tests.csproj"
)
PERFIL_SUITES_MODO="todas"

PERFIL_NAO_VAZAMENTO=1
PERFIL_PRECEDENTES="precedentes.md"

# Lista curta: um revisor so. Cada nome aqui e uma chamada de modelo por turno, e um
# repositorio pode nao pagar pelo segundo eixo. O perfil vizinho omite a declaracao e roda
# todos — e o par de posturas divergentes que prova que a escolha esta declarada, e nao
# embutida no metodo.
PERFIL_REVISORES=("task-reviewer")

# Desligamento explicito da varredura de segredo, oposto a omissao do perfil vizinho. Aqui
# ele existe para provar que o interruptor responde; num repositorio real esta linha so se
# escreve com a razao junto, porque ela abre mao de uma camada que o portao nao repoe.
#
# Efeito colateral util: a travessia deste perfil nao depende de o binario estar na maquina,
# entao os ramos de commit continuam deterministicos onde gitleaks nao existe. Quem prova o
# caminho ligado e o perfil vizinho, com o binario dublado.
PERFIL_GITLEAKS=0

PERFIL_TENTATIVAS_TETO=3
PERFIL_REENTRADA_TETO=6
