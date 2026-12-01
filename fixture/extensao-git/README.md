# A extensão `git` do Spec Kit, como ela chega ao repositório

Os dois arquivos aqui são cópias sem edição do que `specify extension add git` grava em
`.specify/extensions/git/` (Spec Kit 1.4.6, extensão `git` 1.0.9, licença MIT, de
[github/spec-kit](https://github.com/github/spec-kit)):

- `git-config.yml` — a configuração como ela vem, com o auto-commit desligado em todo evento;
- `scripts/bash/auto-commit.sh` — o script que o comando `speckit.git.commit` manda o agente
  rodar antes e depois do implement.

A travessia os põe no repositório de prova para que o laço leia o arquivo que um time teria, e
não uma imitação dele, e para que um cenário rode o script de verdade dentro da sessão. A
extensão também traz o mesmo script em PowerShell e em Python; o comportamento dos três diante
da configuração é o mesmo, e só o de bash roda nas três plataformas da travessia.

Ao atualizar o Spec Kit, copie de novo os dois arquivos de uma instalação nova e rode os
cenários com `-k extensao`.
