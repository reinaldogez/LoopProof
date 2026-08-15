#!/usr/bin/env bash
# Perfil do fixture — postura equivalente a do repositorio de catalogo.
#
# Aviso tratado como erro, portao de quatro comandos contando o teste, suites declaradas com
# a convencao de tres suites por natureza de teste, e selecao por fecho de referencias.
#
# shellcheck shell=bash

PERFIL_NOME="prova-catalog"

PERFIL_FILA=".specify/tarefas.md"
PERFIL_FATOS=".specify/repo-facts.md"
PERFIL_ALVO="Prova.slnx"

PERFIL_PORTAO=(
  "dotnet format whitespace {alvo} --verify-no-changes"
  "dotnet build {alvo}"
  "dotnet format style {alvo} --verify-no-changes"
)

# A postura de rigor do build viaja aqui, e nao no arquivo de propriedades do repositorio:
# e ela que faz a mesma violacao de estilo aparecer como build vermelho neste perfil e como
# estilo vermelho no outro.
PERFIL_ENV=("PROVA_TWAE=true")

PERFIL_SUITES=(
  "tests/Prova.Tests.Unit/Prova.Tests.Unit.csproj"
  "tests/Prova.Tests.Api/Prova.Tests.Api.csproj"
)
PERFIL_SUITES_MODO="referencia"

PERFIL_NAO_VAZAMENTO=1
PERFIL_PRECEDENTES="precedentes.md"

# PERFIL_REVISORES fica omitido de proposito, e a omissao e o que este perfil prova: sem
# declaracao o portao roda todos os revisores que o harness traz. O perfil vizinho declara a
# lista curta, e o par mostra que a escolha e do repositorio e nao do metodo.

# PERFIL_GITLEAKS tambem fica omitido de proposito, pela mesma razao e no sentido oposto:
# sem declaracao a varredura de segredo vem ligada. O perfil vizinho declara o desligamento
# explicito, e o par prova que o padrao e o interruptor existem de fato — um perfil so nao
# distinguiria "ligado por omissao" de "ligado sem alternativa".

PERFIL_TENTATIVAS_TETO=3
PERFIL_REENTRADA_TETO=6
