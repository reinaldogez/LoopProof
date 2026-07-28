#!/usr/bin/env bash
# Perfil do repositorio — fcg-notifications-fn.
#
# Instalado como `<repo>/.claude/perfil.sh`.
#
# shellcheck shell=bash

PERFIL_NOME="fcg-notifications-fn"

PERFIL_FILA=".specify/tasks-fcg-notifications-fn.md"
PERFIL_FATOS=".specify/repo-facts.md"
PERFIL_ALVO=""

# Portao de tres comandos, contando o teste que roda depois. Este repositorio nao usa
# formatador de terceiros no pre-commit.
PERFIL_PORTAO=(
  "dotnet build {alvo}"
  "dotnet format style {alvo} --verify-no-changes"
)

PERFIL_ENV=()

# Suite unica. Aqui o nome casaria com a convencao antiga de sufixo por projeto, mas a
# declaracao explicita vale igual: o que o gate roda deixa de depender de coincidencia de
# nomenclatura.
PERFIL_SUITES=(
  "tests/Fcg.Notifications.Fn.Tests/Fcg.Notifications.Fn.Tests.csproj"
)
PERFIL_SUITES_MODO="referencia"

PERFIL_NAO_VAZAMENTO=1
PERFIL_PRECEDENTES="precedentes.md"

PERFIL_TENTATIVAS_TETO=3
PERFIL_REENTRADA_TETO=6
