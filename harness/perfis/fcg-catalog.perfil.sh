#!/usr/bin/env bash
# Perfil do repositorio — fcg-catalog.
#
# Instalado como `<repo>/.claude/perfil.sh`. Este arquivo, mais os dois contratos, e a
# unica coisa que muda de um repositorio para o outro: nenhum `.sh` do harness cita nome de
# repositorio, caminho de fila, convencao de suite ou comando de portao.
#
# shellcheck shell=bash

PERFIL_NOME="fcg-catalog"

# Fila ativa. A fila da fase anterior usa cabecalho de nivel tres e nao tem campos de
# estado: nao e legivel pelo parser, e por isso a fila nova nasce ao lado, nao como edicao
# daquela.
PERFIL_FILA=".specify/tasks-fcg-catalog-fase3.md"
PERFIL_FATOS=".specify/repo-facts.md"

# Alvo de build. Vazio deixa a descoberta agir: ela procura solution antes de projeto, que
# e o que se quer num repositorio de quatro projetos mais tres suites.
PERFIL_ALVO=""

# Portao de conclusao — quatro comandos, contando o teste que roda depois.
#
# O formatador de terceiros entra porque o repositorio cobra a forma dele, e o portao e a
# unica autoridade sobre a forma: nao ha mais gancho de pre-commit versionado cobrando o
# mesmo. Sem esta etapa aqui, uma violacao de formatacao atravessaria o turno inteiro sem
# ninguem reprovar.
PERFIL_PORTAO=(
  "dotnet csharpier check ."
  "dotnet build {alvo}"
  "dotnet format style {alvo} --verify-no-changes"
)

# Suites declaradas. A convencao de nome aqui nao segue o sufixo por projeto — sao tres
# suites por natureza de teste, nao uma por projeto de producao — entao a selecao e por
# referencia de projeto: roda a suite cujo fecho de referencias alcanca algum projeto
# afetado pelo turno.
PERFIL_SUITES=(
  "tests/Fcg.Catalog.Tests.Unit/Fcg.Catalog.Tests.Unit.csproj"
  "tests/Fcg.Catalog.Tests.Integration/Fcg.Catalog.Tests.Integration.csproj"
  "tests/Fcg.Catalog.Tests.Bdd/Fcg.Catalog.Tests.Bdd.csproj"
)
PERFIL_SUITES_MODO="referencia"

# Os artefatos de planejamento sao excluidos do controle de versao neste repositorio.
PERFIL_NAO_VAZAMENTO=1

# Precedentes do revisor, relativo ao diretorio do harness instalado.
PERFIL_PRECEDENTES="precedentes.md"

PERFIL_TENTATIVAS_TETO=3
PERFIL_REENTRADA_TETO=6
