"""A auditoria de seguranca no laco: quando roda, o que le e o que o laco faz com o desfecho.

Os agentes da auditoria sao o duble, que responde por PROVA_DUBLE_AUDITORIA; as sessoes do laco
concluem a tarefa como o portao a concluiria, com o `[X]` e o commit. Nos dois perfis o primeiro
checkpoint fecha na segunda tarefa da rodada.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from apoio import Prova, git, le_bruto

REGISTRO = Path(".claude") / "harness" / "auditoria" / "registro.json"
CONCLUI_DUAS = "laco-conclui,laco-conclui"
CONCLUI_TRES = "laco-conclui,laco-conclui,laco-conclui"


def _registro(prova: Prova) -> dict[str, object]:
    texto = le_bruto(prova.destino / REGISTRO)
    return json.loads(texto) if texto else {}


def _semeia_a_base(prova: Prova) -> None:
    """Uma auditoria limpa anterior sobre o commit inicial: a seguinte e acumulada desde ele."""
    arquivo = prova.destino / REGISTRO
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps({"base": prova.repo.base}) + "\n", encoding="utf-8")


def _prompt(prova: Prova, agente: str) -> str:
    return le_bruto(prova.registro_dir / f"{agente}.prompt").replace("\r", "")


def _cabeca(prova: Prova, revisao: str = "HEAD") -> str:
    return git(prova.destino, "rev-parse", revisao)


def test_sob_demanda_o_laco_nao_audita(prova: Prova) -> None:
    prova.rearma("nenhum")
    prova.laco(CONCLUI_DUAS, iteracoes=2, PROVA_DUBLE_AUDITORIA="limpo")
    prova.confere(
        not (prova.registro_dir / "audit-authz.prompt").exists(),
        "sob demanda, o laco nao chama a auditoria",
        "um eixo da auditoria foi chamado",
    )
    prova.nega_arquivo(prova.destino / REGISTRO, "sob demanda, nada e registrado")


def test_checkpoint_audita_o_acumulado_ao_fim_da_fase(prova: Prova) -> None:
    prova.rearma("nenhum", 'PERFIL_AUDITORIA="checkpoint"')
    _semeia_a_base(prova)
    st = prova.laco(CONCLUI_DUAS, iteracoes=2, PROVA_DUBLE_AUDITORIA="limpo")
    prova.espera_saida(0, st, "a rodada com a auditoria limpa segue ate o teto")
    prova.confere(
        prova.saida.count("chegou ao checkpoint") == 1,
        "a auditoria roda uma vez, quando a fase fecha",
        f"anuncios do checkpoint: {prova.saida.count('chegou ao checkpoint')}",
    )
    entrada = _prompt(prova, "audit-input-flow")
    # O `casa` da travessia e o `grep`: cada padrao casa uma linha.
    prova.espera_texto(entrada, r"^acumulado$", "o escopo e o acumulado")
    prova.espera_texto(
        entrada,
        rf"^Commit base \(ultima auditoria\): {prova.repo.base}$",
        "o acumulado parte da ultima auditoria limpa",
    )
    prova.espera_texto(
        entrada,
        rf"^Commit auditado: {_cabeca(prova)}$",
        "e chega ao commit que fechou a fase",
    )
    prova.espera_texto(
        entrada, r"- src/Prova\.Nucleo/Calculadora\.cs", "o que as tarefas mudaram"
    )
    registro = _registro(prova)
    prova.confere(
        registro.get("base") == _cabeca(prova),
        "auditoria limpa move a base para o commit auditado",
        f"base: {registro.get('base')}",
    )


def test_achado_no_checkpoint_para_a_rodada_com_o_relatorio(prova: Prova) -> None:
    prova.rearma("nenhum", 'PERFIL_AUDITORIA="checkpoint"')
    _semeia_a_base(prova)
    st = prova.laco(CONCLUI_TRES, iteracoes=3, PROVA_DUBLE_AUDITORIA="finding")
    prova.espera_saida(1, st, "achado com PERFIL_AUDITORIA_ACHADO=para para a rodada")
    prova.confere(
        prova.sessoes_abertas() == "2",
        "nenhuma tarefa depois do achado",
        f"sessoes abertas: {prova.sessoes_abertas()}",
    )
    prova.espera_texto(
        prova.saida,
        r"a rodada para \(PERFIL_AUDITORIA_ACHADO=para\)",
        "o motivo e dito",
    )
    registro = _registro(prova)
    ultima = registro.get("ultima") or {}
    assert isinstance(ultima, dict)
    relatorio = prova.destino / str(ultima.get("relatorio", "-"))
    prova.espera_arquivo(relatorio, "o relatorio fica em .claude/harness/auditoria/")
    prova.espera_texto(
        relatorio, "volta em toda auditoria", "o relatorio diz que o achado volta"
    )
    prova.confere(
        registro.get("base") == prova.repo.base,
        "achado nao move a base",
        f"base: {registro.get('base')}",
    )


def test_achado_que_segue_deixa_o_relatorio_e_o_laco_anda(prova: Prova) -> None:
    prova.rearma(
        "nenhum", 'PERFIL_AUDITORIA="checkpoint"', 'PERFIL_AUDITORIA_ACHADO="segue"'
    )
    st = prova.laco(CONCLUI_TRES, iteracoes=3, PROVA_DUBLE_AUDITORIA="finding")
    prova.espera_saida(
        0, st, "achado com PERFIL_AUDITORIA_ACHADO=segue nao para a rodada"
    )
    prova.confere(
        prova.sessoes_abertas() == "3",
        "a rodada anda depois do achado",
        f"sessoes abertas: {prova.sessoes_abertas()}",
    )
    prova.espera_texto(
        prova.saida,
        r"o laco segue \(PERFIL_AUDITORIA_ACHADO=segue\)",
        "o laco diz que segue",
    )
    ultima = _registro(prova).get("ultima") or {}
    assert isinstance(ultima, dict)
    prova.espera_arquivo(
        prova.destino / str(ultima.get("relatorio", "-")),
        "o relatorio fica para o time levar ao fluxo dele",
    )


def test_acumulado_entre_duas_auditorias(prova: Prova) -> None:
    prova.rearma("nenhum", 'PERFIL_AUDITORIA="a-cada"', "PERFIL_AUDITORIA_A_CADA=1")
    _semeia_a_base(prova)
    prova.laco(CONCLUI_DUAS, iteracoes=2, PROVA_DUBLE_AUDITORIA="limpo")
    entrada = _prompt(prova, "audit-authz")
    primeira = _cabeca(prova, "HEAD~1")
    prova.espera_texto(
        entrada,
        rf"^Commit base \(ultima auditoria\): {primeira}$",
        "a segunda auditoria parte do commit que a primeira leu",
    )
    prova.confere(
        len(re.findall(r"^- ", entrada.split("=== DIFF")[0], re.MULTILINE)) >= 1,
        "e le so o que mudou depois dele",
        "a lista de arquivos alterados veio vazia",
    )


def test_auditor_indisponivel_para_e_a_proxima_rodada_comeca_por_ela(
    prova: Prova,
) -> None:
    prova.rearma("nenhum", 'PERFIL_AUDITORIA="checkpoint"')
    st = prova.laco(CONCLUI_TRES, iteracoes=3, PROVA_DUBLE_AUDITORIA="infra")
    prova.espera_saida(2, st, "eixo sem veredito para a rodada como ambiente")
    prova.espera_texto(prova.saida, "ficou sem veredito", "o motivo e dito")
    prova.confere(
        _registro(prova).get("pendente") is True,
        "a auditoria fica devendo",
        f"registro: {_registro(prova)}",
    )

    st = prova.laco("laco-conclui", iteracoes=1, PROVA_DUBLE_AUDITORIA="limpo")
    auditando = prova.saida.find("ficou sem veredito — auditando")
    iteracao = prova.saida.find("═══ iteração 1")
    prova.confere(
        0 <= auditando < iteracao,
        "a rodada seguinte comeca pela auditoria devida",
        f"auditoria em {auditando}, iteracao em {iteracao}",
    )
    prova.confere(
        _registro(prova).get("pendente") is False,
        "com veredito, a auditoria deixa de ficar devendo",
        f"registro: {_registro(prova)}",
    )
