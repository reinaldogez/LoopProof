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

PERFIL_TENTATIVAS_TETO=3
PERFIL_REENTRADA_TETO=6
