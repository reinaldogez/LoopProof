#!/usr/bin/env bash
# Perfil do fixture: consumidor Spec Kit cuja especificacao nao pede testes.
#
# Aviso NAO tratado como erro, portao de tres comandos contando o teste, suite unica que roda
# sempre, um revisor so e varredura de segredo desligada explicitamente.
#
# Diverge do perfil de referencia tambem no que o repositorio traz, e nao so no que o perfil
# declara: a implementacao do Spec Kit instalada como comando e nao como skill, uma segunda
# integracao de agente ao lado, um contrato do time versionado na raiz e uma fila que ja vem
# com tarefas concluidas.
#
# shellcheck shell=bash

PERFIL_NOME="prova-speckit-sem-testes"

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

PERFIL_NAO_VAZAMENTO=0
PERFIL_PRECEDENTES="precedentes.md"

# Uma tarefa de decisao do time, que nenhum agente fecha sozinho.
PERFIL_MANUAL=("001-operacoes/T006")

# Lista curta: um revisor so. Cada nome aqui e uma chamada de modelo por turno, e um
# repositorio pode nao pagar pelo segundo eixo.
PERFIL_REVISORES=("task-reviewer")

# Desligamento explicito da varredura de segredo, oposto a omissao do perfil vizinho. Aqui
# ele existe para provar que o interruptor responde; num repositorio real esta linha so se
# escreve com a razao junto, porque ela abre mao de uma camada que o portao nao repoe.
PERFIL_GITLEAKS=0

PERFIL_TENTATIVAS_TETO=3
PERFIL_REENTRADA_TETO=6
