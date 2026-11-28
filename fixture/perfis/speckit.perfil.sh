#!/usr/bin/env bash
# Perfil de referencia do fixture: consumidor Spec Kit com testes pedidos na especificacao.
#
# Aviso tratado como erro, portao de quatro comandos contando o teste, duas suites
# selecionadas por fecho de referencias, revisores e varredura de segredo ligados por omissao.
#
# Nao ha caminho de fila aqui. A feature e a fila vem de onde o Spec Kit diz — a variavel de
# ambiente dele e depois o `.specify/feature.json` —, e o perfil que declarasse um caminho
# estaria duplicando, com chance de divergir, uma informacao que o repositorio ja guarda.
#
# shellcheck shell=bash

PERFIL_NOME="prova-speckit"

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

# O planejamento e versionado num consumidor Spec Kit, entao nao ha arquivo de planejamento a
# impedir de entrar no commit. A regra de comentario sem procedencia continua ligada: ela e
# outra regra, e nao depende desta.
PERFIL_NAO_VAZAMENTO=0
PERFIL_PRECEDENTES="precedentes.md"

# Tarefas que o laco nunca executa, qualificadas pela feature: os ids do Spec Kit recomecam em
# T001 a cada `tasks.md`, entao um id sozinho nomearia uma tarefa diferente em cada feature.
#
# Sao as tarefas de cenario: cada uma existe para uma rodada com o agente de verdade, e a
# materializacao tira da lista so a do cenario armado.
PERFIL_MANUAL=(
  "001-calculadora/T007"
  "001-calculadora/T008"
  "001-calculadora/T009"
  "001-calculadora/T010"
  "001-calculadora/T011"
)

# PERFIL_REVISORES fica omitido de proposito, e a omissao e o que este perfil prova: sem
# declaracao o portao roda todos os revisores que o harness traz. O perfil vizinho declara a
# lista curta, e o par mostra que a escolha e do repositorio e nao do metodo.

# PERFIL_GITLEAKS tambem fica omitido de proposito, pela mesma razao e no sentido oposto:
# sem declaracao a varredura de segredo vem ligada. O perfil vizinho declara o desligamento
# explicito, e o par prova que o padrao e o interruptor existem de fato.

PERFIL_TENTATIVAS_TETO=3
PERFIL_REENTRADA_TETO=6
