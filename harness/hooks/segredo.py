"""Varredura deterministica de segredo sobre o indice preparado, antes da revisao por modelo.

E separada da regra de nao-vazamento porque sao duas regras com dois interruptores: aquela
protege o entregavel de citar o proprio processo, e existe so onde o planejamento sai do
controle de versao; esta protege o repositorio de receber credencial, e vale em qualquer um.

E uma ferramenta externa, e nao mais uma expressao regular, porque o revisor de modelo tem um
ponto cego conhecido: a chave literal de alta entropia que nao casa padrao semantico nenhum.
Regex mais entropia acerta isso sem errar, e e barato. A leitura do modelo roda por cima e pega
o complementar — o segredo montado em pedacos.

O binario e dependencia de ambiente, nao artefato do harness. A ausencia e tratada aqui, em
tempo de execucao, e retem o turno: na auditoria sob demanda ha um humano na frente do
relatorio, e aqui quem segue e um laco que commita sozinho, sem ninguem para ler o aviso.
"""

from __future__ import annotations

import sys
from pathlib import Path

import casca

PENDENTE = ".gitleaks-pending"
# O binario que a janela baixou para dentro da instalacao, numa versao fixa e com o resumo
# conferido, vale antes do caminho de busca: e o que faz todo consumidor varrer com a mesma
# versao, e o que dispensa instalar qualquer coisa na maquina.
DA_INSTALACAO = Path(".claude") / "harness" / "bin"
NOMES = ("gitleaks.exe", "gitleaks")

INSTRUCAO = """\
  sem instalar . a janela do LoopProof baixa a versao conferida para .claude/harness/bin/
  macOS ........ brew install gitleaks
  Linux ........ veja o pacote da distribuicao, ou baixe o binario da pagina de releases
  Windows ...... winget install gitleaks   (ou scoop install gitleaks)
  qualquer um .. https://github.com/gitleaks/gitleaks/releases"""

_AUSENTE = f"""\
# Segredo no indice — verificacao nao executada

O portao exige gitleaks e o binario nao esta na instalacao nem no caminho de
busca, entao o indice
seguiu sem a varredura deterministica de segredo. O turno fica retido: num laco
que commita sozinho, seguir sem esta camada e commitar credencial sem ninguem
olhando.

Isto NAO se resolve editando codigo — e dependencia de ambiente, e a correcao e
instalar o binario na maquina:

{INSTRUCAO}

Se este repositorio realmente nao deve exigir a varredura, a decisao e humana e
se escreve no perfil, com a razao: PERFIL_GITLEAKS=0.
"""

_ACHOU = """\
# Segredo no indice — transitorio

gitleaks achou o que esta abaixo no que voce preparou para commit. O turno fica
retido ate o indice sair limpo.

Correcao: tire o valor do arquivo e ponha-o fora do controle de versao — variavel
de ambiente, cofre, arquivo ignorado. Nao basta trocar o valor por outro literal,
e nao vale mascarar o padrao para a ferramenta parar de acusar: o que se corrige e
o segredo estar no repositorio, nao o alarme.

Se o valor acusado for de teste e nao um segredo real, quem dispensa falso positivo
e o humano, no arquivo de configuracao da propria ferramenta — nunca o turno."""

_FALHOU = """\
# gitleaks falhou — verificacao nao concluida

A ferramenta saiu com status {status}, que nao e veredito sobre o indice: ela nao
chegou a decidir. O turno fica retido porque seguir seria seguir sem a camada."""


def _avisa(texto: str) -> None:
    print(texto, file=sys.stderr)


def binario(raiz: Path) -> str | None:
    """O `gitleaks` que o portao roda: o da instalacao, ou o do caminho de busca."""
    for nome in NOMES:
        candidato = raiz / DA_INSTALACAO / nome
        if candidato.is_file():
            return candidato.as_posix()
    return "gitleaks" if casca.existe("gitleaks") else None


def varre(raiz: Path, ganchos: Path, exigida: bool) -> bool:
    """`True` quando o indice esta limpo, ou quando o perfil dispensa a varredura.

    O marcador e sempre reescrito do zero: achado velho de uma tarefa ja saneada mandaria o
    proximo turno corrigir o que nao existe mais.
    """
    pendente = ganchos / PENDENTE
    pendente.unlink(missing_ok=True)
    if not exigida:
        return True

    executavel = binario(raiz)
    if executavel is None:
        pendente.write_text(_AUSENTE, encoding="utf-8", newline="\n")
        _avisa(
            "gitleaks: binario ausente no caminho de busca — turno retido (o portao exige)."
        )
        _avisa(INSTRUCAO)
        _avisa("gitleaks: veja .gitleaks-pending; nao e correcao de codigo.")
        return False

    # A varredura e do que esta preparado agora, e nao do historico: uma violacao antiga
    # reprovaria todo turno de toda tarefa, sem que o turno tenha como sanea-la. `-v` traz
    # arquivo, linha e regra, que e o endereco que o proximo turno precisa; `--redact` troca o
    # valor por REDACTED, porque o marcador e lido para dentro do contexto do agente.
    resultado = casca.roda('"$1" git --staged . -v --redact', executavel, cwd=raiz)

    # 0 e limpo e 1 e achado. Qualquer outro status e a ferramenta falhando, e trata-lo como
    # limpo seria o modo silencioso de perder a camada inteira.
    if resultado.ok:
        _avisa("gitleaks: indice limpo.")
        return True
    cabeca = (
        _ACHOU if resultado.codigo == 1 else _FALHOU.format(status=resultado.codigo)
    )
    pendente.write_text(
        f"{cabeca}\n\n```\n{resultado.saida}\n```\n", encoding="utf-8", newline="\n"
    )
    if resultado.codigo == 1:
        _avisa("gitleaks: segredo no indice preparado — turno retido.")
    else:
        _avisa(
            f"gitleaks: a ferramenta falhou (status {resultado.codigo}) — turno retido sem veredito."
        )
    _avisa(resultado.saida)
    _avisa("gitleaks: veja .gitleaks-pending para os achados.")
    return False
