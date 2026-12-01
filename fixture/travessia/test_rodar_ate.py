"""Rodar ate: o laco para no numero de tarefas ou no fim das fases pedidas, antes do teto.

As sessoes concluem a tarefa como o portao a concluiria, com o `[X]` e o commit. Os dois perfis
divergem em quantas tarefas a primeira fase aberta tem, e por isso o cenario de fases le da
propria saida do laco qual fase ele fixou e confere essa fase na fila.
"""

from __future__ import annotations

from apoio import Prova, le_bruto

CONCLUI_TRES = "laco-conclui,laco-conclui,laco-conclui"


def _fases_anunciadas(saida: str) -> list[str]:
    linhas = saida.replace("\r", "").split("\n")
    try:
        inicio = linhas.index("ralph: a rodada vai até o fim de:") + 1
    except ValueError:
        return []
    fases = []
    for linha in linhas[inicio:]:
        if not linha.startswith("  "):
            break
        fases.append(linha.strip())
    return fases


def _abertas_na_fase(fila: str, titulo: str) -> list[str]:
    abertas: list[str] = []
    dentro = False
    for linha in fila.replace("\r", "").split("\n"):
        if linha.startswith("## "):
            dentro = linha == f"## {titulo}"
            continue
        if (
            dentro
            and linha.startswith("- [ ] T")
            and not linha.startswith("- [ ] TXXX")
        ):
            abertas.append(linha)
    return abertas


def test_ate_tarefas_para_depois_das_pedidas(prova: Prova) -> None:
    prova.rearma("nenhum")
    st = prova.laco(CONCLUI_TRES, iteracoes=3, opcoes="--ate-tarefas 2")
    prova.espera_saida(0, st, "parar no pedido e fim normal da rodada")
    prova.confere(
        prova.sessoes_abertas() == "2",
        "duas tarefas pedidas, duas sessoes, com o teto em tres",
        f"sessoes abertas: {prova.sessoes_abertas()}",
    )
    prova.espera_texto(
        prova.saida, r"2 tarefa\(s\) commitada\(s\), como pedido", "o motivo e dito"
    )
    prova.nega_texto(prova.saida, r"teto de .* atingido", "o teto nao foi o que parou")


def test_ate_fases_para_quando_a_fase_pedida_fica_sem_tarefa_do_laco(
    prova: Prova,
) -> None:
    prova.rearma("nenhum")
    st = prova.laco(CONCLUI_TRES, iteracoes=3, opcoes="--ate-fases 1")
    prova.espera_saida(0, st, "parar no pedido e fim normal da rodada")
    fases = _fases_anunciadas(prova.saida)
    prova.confere(
        len(fases) == 1 and fases[0].startswith("Phase "),
        "o laco anuncia a fase que fixou",
        f"fases anunciadas: {fases}",
    )
    prova.espera_texto(
        prova.saida,
        r"as fases pedidas não têm mais tarefa do laço",
        "o motivo e dito",
    )
    prova.nega_texto(prova.saida, r"teto de .* atingido", "o teto nao foi o que parou")
    if fases:
        abertas = _abertas_na_fase(le_bruto(prova.fila), fases[0])
        prova.confere(
            not abertas,
            "a fase pedida ficou sem tarefa aberta",
            f"ainda abertas: {abertas}",
        )
    prova.confere(
        prova.sessoes_abertas() in ("1", "2"),
        "so as sessoes da fase pedida, abaixo do teto",
        f"sessoes abertas: {prova.sessoes_abertas()}",
    )


def test_tarefas_e_fases_juntas_sao_recusadas_antes_de_abrir_sessao(
    prova: Prova,
) -> None:
    prova.rearma("nenhum")
    st = prova.laco(CONCLUI_TRES, opcoes="--ate-tarefas 1 --ate-fases 1")
    prova.espera_saida(1, st, "pedido ambiguo para a rodada")
    prova.espera_texto(prova.saida, r"não andam juntas", "o motivo e dito")
    prova.nega_chamada("nenhuma sessao aberta")


def test_ate_zero_tarefas_e_recusado(prova: Prova) -> None:
    prova.rearma("nenhum")
    st = prova.laco(CONCLUI_TRES, opcoes="--ate-tarefas 0")
    prova.espera_saida(1, st, "zero tarefas nao e um pedido")
    prova.espera_texto(prova.saida, r"número de 1 a 999", "o motivo e dito")
    prova.nega_chamada("nenhuma sessao aberta")
