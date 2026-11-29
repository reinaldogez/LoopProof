#!/usr/bin/env bash
# Dublê do `dotnet`, posto pela travessia na frente do caminho de busca dos ramos cujo assunto
# não é o resultado do build.
#
# Cada etapa do portão custa segundos de `dotnet` mesmo sem nada a compilar, e a maior parte
# dos turnos da travessia prova uma decisão que vem depois das etapas — o `[X]`, a mensagem do
# commit, o veredito do revisor, a varredura de segredo. Ali o build verde é premissa, não o
# que se mede: o dublê responde verde na hora, e o portão segue rodando as etapas do perfil, na
# ordem, como rodaria. Os ramos que medem o build, o estilo e o teste vermelhos, e um commit de
# ponta a ponta, continuam com o `dotnet` de verdade.
set -uo pipefail
printf 'duble do dotnet: %s\n' "$*"
exit 0
