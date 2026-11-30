"""A auditoria de seguranca vista por quem opera: as escolhas do perfil e o "Auditar agora".

A tela so grava o perfil, e editar o perfil da o mesmo resultado; quem decide quando auditar e
o laco, por `auditoria.py`. Os textos dos botoes de explicacao vivem aqui, ao lado das escolhas
que explicam, para que a explicacao mude junto com o que ela descreve.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from perfil import (
    ACHADO_DA_AUDITORIA,
    ESCOPOS_DA_AUDITORIA,
    QUANDO_AUDITAR,
    Escolha,
    Perfil,
)

from operacao.instalacao import Instalacao

REGISTRO = Path("auditoria") / "registro.json"

ROTULOS_DO_QUANDO = {
    "sob-demanda": "Sob demanda — só pelo botão",
    "checkpoint": "No checkpoint de cada fase (uma por user story)",
    "fim-da-feature": "No fim da feature",
    "a-cada": "A cada N tarefas",
}
ROTULOS_DO_ESCOPO = {
    "acumulado": "O que mudou desde a última auditoria limpa",
    "repositorio": "O repositório inteiro, a cada vez",
}
ROTULOS_DO_ACHADO = {
    "para": "A rodada para com o relatório",
    "segue": "O laço segue, e o relatório fica para o time",
}

POR_QUE = (
    "O revisor do portão lê o diff de uma tarefa por vez. Duas tarefas inocentes, cada uma "
    "aprovada sozinha, podem compor uma falha: uma abre a entrada, a outra chega ao ponto "
    "sensível. Só a leitura do conjunto vê isso.\n\n"
    "A auditoria é essa leitura: três agentes, um por eixo — quem pode o quê; o caminho da "
    "entrada de fora até o ponto sensível; segredos e infraestrutura —, e um quarto que junta "
    "os relatórios quando algum acha algo. Cada um, antes de acusar, escreve para si o ataque "
    "concreto e o melhor argumento de que é alarme falso, e só reporta com confiança de 0,8 "
    "ou mais."
)
QUANDO = (
    'Sob demanda (o padrão): só quando alguém aperta "Auditar agora". Não gasta nada '
    "enquanto o laço roda, mas depende de alguém lembrar.\n\n"
    "No checkpoint de cada fase: quando o laço termina uma fase que o Spec Kit fecha com a "
    'linha "Checkpoint" — em geral uma por user story, o ponto em que a história funciona '
    "sozinha. Tarefa manual da fase não segura a auditoria.\n\n"
    "No fim da feature: uma vez, quando a fila acaba. Gasta menos, mas o problema só aparece "
    "depois de todo o trabalho feito.\n\n"
    "A cada N tarefas: depois de cada N tarefas concluídas.\n\n"
    "Nos três modos automáticos, o fim da fila também audita o que sobrou desde a última "
    "auditoria.\n\n"
    "Quanto custa: cada auditoria abre três sessões do modelo escolhido na aba Modelos (Opus, "
    "se ninguém mudou), quatro quando acha algo. Medido num repositório pequeno, uma auditoria "
    "inteira gastou de US$ 0,15 a 0,42 do limite de uso; num repositório grande, gasta mais."
)
ESCOPO = (
    "O que mudou desde a última auditoria limpa (o padrão): as mudanças desde a última "
    "auditoria que não achou nada, e o código que elas alcançam — inclusive código antigo que "
    "uma mudança nova passou a usar. É o que pega duas tarefas que juntas abrem uma falha, e "
    "gasta bem menos que ler tudo.\n\n"
    "O repositório inteiro: lê tudo, toda vez. Gasta mais; serve para uma conferência geral de "
    "vez em quando, pelo botão.\n\n"
    "A primeira auditoria de um repositório sempre lê o repositório inteiro."
)
ACHADO = (
    "A rodada para com o relatório (o padrão): ninguém continua construindo em cima de uma "
    "falha.\n\n"
    "O laço segue: o relatório fica guardado em .claude/harness/auditoria/ e alguém do time "
    "decide o que fazer com ele — por exemplo, criar tarefas de correção com o /speckit.tasks. "
    "O harness nunca escreve tarefa na fila.\n\n"
    "Nos dois casos, o achado volta em toda auditoria até ser corrigido. Se for uma decisão "
    "consciente do time, e não um defeito, registre a exceção no precedentes.md (pela aba "
    "Instalação ou no próprio arquivo), uma linha por decisão: - **o caso** — a razão. Seja "
    "específico (o arquivo, o recurso, a porta): a linha só dispensa o que descreve.\n\n"
    "Se a auditoria não conseguir terminar (um agente caiu, faltou o gitleaks, acabou o limite "
    "de uso), ela não conta como feita: o laço para, e a próxima rodada começa por ela."
)
CONFIRMA = (
    "Vai abrir três sessões do modelo da auditoria, quatro se ela achar algo, para ler "
    "{escopo}. Gasta limite de uso do plano e pode levar alguns minutos. Auditar agora?"
)


@dataclass(frozen=True)
class Escolhas:
    quando: str = QUANDO_AUDITAR[0]
    a_cada: int = 0
    escopo: str = ESCOPOS_DA_AUDITORIA[0]
    achado: str = ACHADO_DA_AUDITORIA[0]

    @classmethod
    def do_perfil(cls, perfil: Perfil) -> Escolhas:
        return cls(
            perfil.auditoria,
            perfil.auditoria_a_cada,
            perfil.auditoria_escopo,
            perfil.auditoria_achado,
        )


def mudancas(atual: Escolhas, escolhida: Escolhas) -> dict[str, Escolha]:
    """So o que mudou, no formato do bloco de escolhas do perfil.

    O numero de tarefas so e gravado no modo que o usa: fora dele seria uma linha morta no
    perfil, que alguem leria como regra.
    """
    if escolhida.quando not in QUANDO_AUDITAR:
        raise ValueError(f"quando desconhecido: {escolhida.quando}")
    if escolhida.quando == "a-cada" and escolhida.a_cada < 1:
        raise ValueError("a cada quantas tarefas? escolha um número maior que zero")
    novas: dict[str, Escolha] = {}
    if escolhida.quando != atual.quando:
        novas["PERFIL_AUDITORIA"] = escolhida.quando
    if escolhida.quando == "a-cada" and escolhida.a_cada != atual.a_cada:
        novas["PERFIL_AUDITORIA_A_CADA"] = str(escolhida.a_cada)
    if escolhida.escopo != atual.escopo:
        novas["PERFIL_AUDITORIA_ESCOPO"] = escolhida.escopo
    if escolhida.achado != atual.achado:
        novas["PERFIL_AUDITORIA_ACHADO"] = escolhida.achado
    return novas


def comando(
    instalacao: Instalacao, repositorio_inteiro: bool = False
) -> tuple[str, list[str]]:
    """O programa e os argumentos do "Auditar agora": quem le o resultado e uma pessoa.

    Roda no Python da propria janela, como o instalador: pelo `uvx`, um `uv run` dentro do
    cache do `uv` seria recusado.
    """
    argumentos = [
        (instalacao.harness / "hooks" / "auditoria.py").as_posix(),
        "roda",
        "--raiz",
        instalacao.repositorio.as_posix(),
        "--quem",
        "pessoa",
    ]
    if repositorio_inteiro:
        argumentos += ["--escopo", "repositorio"]
    return sys.executable, argumentos


def significado(saida: int) -> str:
    return {
        0: "nada a sinalizar, ou nada mudou desde a última auditoria",
        1: "achado — o relatório está abaixo",
        2: "o perfil instalado é inválido",
        3: "sem veredito de algum eixo; a auditoria não conta como feita",
        4: "sem veredito pelo limite de uso do plano",
    }.get(saida, "saída inesperada")


def ultimo_relatorio(instalacao: Instalacao) -> Path | None:
    """O relatorio da ultima auditoria que deixou um, pelo registro."""
    try:
        dados = json.loads((instalacao.harness / REGISTRO).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    ultima = dados.get("ultima") if isinstance(dados, dict) else None
    relativo = ultima.get("relatorio") if isinstance(ultima, dict) else None
    if not relativo:
        return None
    arquivo = instalacao.repositorio / str(relativo)
    return arquivo if arquivo.is_file() else None
