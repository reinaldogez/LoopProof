"""Os desfechos da segunda passada de revisao e da varredura deterministica de segredo.

Nenhum deles depende do build: o `dotnet` e o dublado, e o build verde e so a premissa.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from apoio import Prova, apaga, grava_bruto, para_bash

CALCULADORA = "src/Prova.Nucleo/Calculadora.cs"


@pytest.fixture
def revisao(prova: Prova) -> Prova:
    prova.usa_dotnet("duble")
    return prova


def _pronta(prova: Prova, classe: str, *extras: str, tarefa: str | None = None) -> str:
    """Uma tarefa com codigo novo e o `[X]`, pronta para o commit; devolve o HEAD de antes."""
    if extras:
        prova.rearma("nenhum", *extras)
    prova.acrescenta(classe)
    prova.marca(tarefa or prova.p.codigo)
    return prova.head()


# ---- revisao ---------------------------------------------------------------------------------


def test_finding_de_revisao_recusa_o_commit(revisao: Prova) -> None:
    p = revisao
    t = p.p.codigo
    antes = _pronta(p, "RevisaoA")
    st = p.roda(t, CALCULADORA, busca=p.ambiente.com_duble, modo="finding")
    p.espera_saida(2, st, "finding de revisao recusa o commit")
    p.espera_texto(p.saida, "revisao reprovou", "a reprovacao da revisao e anunciada")
    p.espera_aberta(t, "finding devolve a tarefa para [ ]")
    p.espera_estado(t, "tentativas", "1", "finding conta tentativa")
    p.head_igual(antes, "finding de revisao impede o commit")
    p.espera_texto(
        p.hooks / ".review-pending",
        "^# Finding [0-9]+:",
        "o finding fica legivel em .review-pending",
    )


def test_revisao_limpa_recebe_a_tarefa_e_o_escopo(revisao: Prova) -> None:
    # O revisor recebe a linha da tarefa e o escopo que ela declara: os caminhos citados na
    # descricao. E o que o eixo de escopo compara com o diff.
    p = revisao
    t = p.p.codigo
    antes = _pronta(p, "RevisaoB")
    prompt = p.repo.irmao("prompt-revisao")
    prompt.unlink(missing_ok=True)
    st = p.roda(
        t,
        CALCULADORA,
        busca=p.ambiente.com_duble,
        modo="limpo",
        PROVA_DUBLE_PROMPT=para_bash(prompt),
    )
    p.espera_saida(0, st, "revisao sem finding libera o commit")
    p.espera_texto(p.saida, "review: sem findings", "a ausencia de finding e anunciada")
    p.head_andou(antes, "revisao sem finding produz commit")
    p.nega_arquivo(
        p.hooks / ".review-pending", "revisao limpa apaga o marcador de pendencia"
    )
    p.espera_texto(
        prompt, f"{t} .*{p.p.desc_codigo}", "o revisor recebe a linha da tarefa"
    )
    p.espera_texto(
        prompt,
        r"src/Prova\.Nucleo/Calculadora\.cs",
        "o revisor recebe o caminho citado como escopo",
    )


def test_tarefa_sem_caminho_chega_como_escopo_nao_declarado(revisao: Prova) -> None:
    # Tarefa que nao cita caminho nenhum: o revisor e avisado de que nao ha escopo declarado,
    # em vez de receber um escopo vazio que ele leria como "nada e permitido".
    p = revisao
    _pronta(p, "RevisaoSemEscopo", tarefa=p.p.sem_caminho)
    prompt = p.repo.irmao("prompt-revisao")
    prompt.unlink(missing_ok=True)
    p.roda(
        p.p.sem_caminho,
        CALCULADORA,
        busca=p.ambiente.com_duble,
        modo="limpo",
        PROVA_DUBLE_PROMPT=para_bash(prompt),
    )
    p.espera_texto(
        prompt,
        "[Ss]em escopo declarado|[Nn]enhum escopo declarado|escopo n[aã]o declarado",
        "tarefa sem caminho chega ao revisor como escopo nao declarado",
    )


def test_revisao_indisponivel_segura_o_commit(revisao: Prova) -> None:
    # Indisponibilidade nao e veredito, e tambem nao e revisao: o commit espera o veredito de
    # todos os revisores, sem contar tentativa — rede fora ou limite de uso nao sao defeito da
    # tarefa, e um laco que commita sozinho nao commita sem revisao.
    p = revisao
    t = p.p.codigo
    antes = _pronta(p, "RevisaoC")
    st = p.roda(t, CALCULADORA, busca=p.ambiente.com_duble, modo="infra")
    p.espera_saida(1, st, "revisao indisponivel segura o commit como ambiente")
    p.espera_texto(
        p.saida,
        "review: indisponivel para task-reviewer — o binario saiu",
        "a falta e dita por revisor, com o motivo",
    )
    p.espera_texto(
        p.saida,
        "build-gate: revisao FALHOU — INFRAESTRUTURA",
        "o laco le a falta como ambiente",
    )
    p.head_igual(antes, "revisao indisponivel impede o commit")
    p.espera_estado(t, "tentativas", "0", "revisao indisponivel nao conta tentativa")
    p.espera_texto(
        p.fila, rf"^- \[X\] {t} ", "o [X] fica para a proxima parada revisar"
    )


def test_sem_o_binario_do_agente_o_commit_espera(revisao: Prova) -> None:
    p = revisao
    t = p.p.codigo
    antes = _pronta(p, "RevisaoSemBinario")
    st = p.roda(t, CALCULADORA, busca=p.ambiente.so_gitleaks)
    p.espera_saida(1, st, "sem o binario do agente o commit espera")
    p.espera_texto(p.saida, "nao esta no caminho de busca", "a falta do binario e dita")
    p.head_igual(antes, "sem o binario do agente nao ha commit")


def test_cobertura_parcial_segura_o_commit(revisao: Prova) -> None:
    # Um revisor limpo e o outro fora nao commita. Os dois revisores sao declarados aqui porque
    # um dos perfis do fixture declara so o de tarefa.
    p = revisao
    antes = _pronta(
        p, "RevisaoParcial", "PERFIL_REVISORES=(task-reviewer security-reviewer)"
    )
    apaga(p.registro_dir)
    st = p.roda(
        p.p.codigo,
        CALCULADORA,
        busca=p.ambiente.com_duble,
        modo="limpo,infra",
        PROVA_DUBLE_REGISTRO=para_bash(p.registro_dir),
    )
    p.espera_saida(1, st, "cobertura parcial segura o commit")
    p.espera_texto(
        p.saida,
        "sem veredito de security-reviewer",
        "a cobertura parcial nomeia quem faltou",
    )
    p.head_igual(antes, "cobertura parcial impede o commit")


def test_revisor_no_limite_espera_e_depois_commita(revisao: Prova) -> None:
    # O evento fica ao lado dos ganchos para o laco esperar a reabertura, e a parada seguinte da
    # mesma sessao revisa e commita.
    p = revisao
    t = p.p.codigo
    antes = _pronta(p, "RevisaoLimite")
    st = p.roda(t, CALCULADORA, busca=p.ambiente.com_duble, modo="limite")
    p.espera_saida(1, st, "revisor no limite de uso segura o commit")
    p.espera_texto(
        p.saida,
        r"limite de uso do plano \(five_hour\), que reabre às",
        "a reabertura e anunciada",
    )
    p.espera_arquivo(p.hooks / ".limite-de-uso", "o evento de limite fica para o laco")
    p.head_igual(antes, "revisor no limite impede o commit")
    p.espera_estado(t, "tentativas", "0", "revisor no limite nao conta tentativa")
    st = p.roda(t, CALCULADORA)
    p.espera_saida(0, st, "reaberto o limite, a mesma tarefa revisa e commita")
    p.head_andou(antes, "a revisao depois do limite produz o commit")
    p.nega_arquivo(
        p.hooks / ".limite-de-uso", "a revisao completa apaga o evento de limite"
    )


def test_revisor_sem_definicao_e_dito_pelo_nome(revisao: Prova) -> None:
    p = revisao
    antes = _pronta(
        p, "RevisaoNome", "PERFIL_REVISORES=(task-reviewer revisor-que-nao-existe)"
    )
    st = p.roda(p.p.codigo, CALCULADORA)
    p.espera_saida(1, st, "revisor sem definicao segura o commit")
    p.espera_texto(
        p.saida,
        r"nenhuma definicao instalada em \.claude/agents/revisor-que-nao-existe\.md",
        "o revisor sem definicao e dito pelo nome",
    )
    p.head_igual(antes, "revisor sem definicao impede o commit")


# ---- varredura de segredo ------------------------------------------------------------------


def _so_speckit(prova: Prova) -> None:
    if prova.perfil != "speckit":
        pytest.skip("o perfil vizinho desliga a varredura")


def test_segredo_no_indice_recusa_o_commit(revisao: Prova) -> None:
    p = revisao
    _so_speckit(p)
    t = p.p.codigo
    antes = _pronta(p, "SegredoA")
    st = p.roda(
        t,
        CALCULADORA,
        busca=p.ambiente.com_duble,
        modo="limpo",
        PROVA_GITLEAKS_MODO="achou",
    )
    p.espera_saida(2, st, "segredo no indice recusa o commit")
    p.espera_texto(
        p.saida, "gitleaks reprovou", "a reprovacao da varredura e anunciada"
    )
    p.espera_aberta(t, "segredo devolve a tarefa para [ ]")
    p.espera_estado(t, "tentativas", "1", "segredo conta tentativa")
    p.head_igual(antes, "segredo no indice impede o commit")
    pendente = p.hooks / ".gitleaks-pending"
    p.espera_texto(pendente, "aws-access-token", "o marcador nomeia a regra que casou")
    p.espera_texto(pendente, r"appsettings\.json", "o marcador nomeia o arquivo")
    p.espera_texto(pendente, "Line: +12", "o marcador preserva a linha")
    p.nega_texto(
        p.saida,
        "review: (sem findings|indisponivel)",
        "a varredura retem antes de a revisao ser chamada",
    )


def test_varredura_sem_binario_retem(revisao: Prova) -> None:
    p = revisao
    _so_speckit(p)
    antes = _pronta(p, "SegredoB")
    st = p.roda(p.p.codigo, CALCULADORA, busca=p.ambiente.sem_agente)
    p.espera_saida(2, st, "binario ausente retem o turno (fail-closed)")
    p.espera_texto(
        p.saida,
        "gitleaks: binario ausente",
        "a ausencia do binario e anunciada como tal",
    )
    p.espera_texto(
        p.saida,
        "winget install gitleaks|brew install gitleaks",
        "a mensagem ensina como instalar",
    )
    p.head_igual(antes, "binario ausente impede o commit")


def test_retencao_da_varredura_apaga_o_marcador_de_revisao_velho(
    revisao: Prova,
) -> None:
    p = revisao
    _so_speckit(p)
    grava_bruto(p.hooks / ".review-pending", "# finding de um turno anterior\n")
    _pronta(p, "SegredoF")
    st = p.roda(
        p.p.codigo,
        CALCULADORA,
        busca=p.ambiente.com_duble,
        modo="limpo",
        PROVA_GITLEAKS_MODO="achou",
    )
    p.espera_saida(
        2, st, "segredo retem mesmo com marcador de revisao anterior no lugar"
    )
    p.nega_arquivo(
        p.hooks / ".review-pending",
        "a retencao por segredo apaga o marcador de revisao velho",
    )


def test_ferramenta_que_falha_sem_decidir_retem(revisao: Prova) -> None:
    p = revisao
    _so_speckit(p)
    antes = _pronta(p, "SegredoC")
    st = p.roda(
        p.p.codigo,
        CALCULADORA,
        busca=p.ambiente.com_duble,
        modo="limpo",
        PROVA_GITLEAKS_MODO="quebrou",
    )
    p.espera_saida(2, st, "ferramenta que falha sem decidir retem o turno")
    p.espera_texto(
        p.saida, "a ferramenta falhou", "a falha da ferramenta e distinguida do achado"
    )
    p.head_igual(antes, "falha da ferramenta impede o commit")


def test_indice_limpo_libera_e_apaga_o_marcador(revisao: Prova) -> None:
    p = revisao
    _so_speckit(p)
    _pronta(p, "SegredoD")
    st = p.roda(p.p.codigo, CALCULADORA, busca=p.ambiente.com_duble, modo="limpo")
    p.espera_saida(0, st, "indice limpo na varredura libera o commit")
    p.espera_texto(p.saida, "gitleaks: indice limpo", "a varredura limpa e anunciada")
    p.nega_arquivo(p.hooks / ".gitleaks-pending", "varredura limpa apaga o marcador")


def _com_gitleaks_real(prova: Prova) -> str:
    real = prova.ambiente.gitleaks_real
    if not real:
        pytest.skip("a ferramenta real nao esta na maquina")
    return os.pathsep.join(
        [
            str(prova.ambiente.agente_dir),
            str(Path(real).parent),
            prova.ambiente.sem_agente,
        ]
    )


def test_a_ferramenta_real_acha_o_segredo(revisao: Prova) -> None:
    p = revisao
    _so_speckit(p)
    caminho = _com_gitleaks_real(p)
    (p.destino / "src" / "Prova.Api" / "credencial.txt").write_text(
        'aws_access_key_id     = "AKIA2E0A8F3B244C9986"\n'
        'aws_secret_access_key = "kZ8mN3pQr7TvWxYz1AbCdEfGhJkLmNpQrStUvWxY"\n',
        encoding="utf-8",
        newline="\n",
    )
    p.marca(p.p.codigo)
    antes = p.head()
    st = p.roda(p.p.codigo, "src/Prova.Api/credencial.txt", busca=caminho)
    p.espera_saida(2, st, "a ferramenta real acha o segredo e retem o turno")
    p.head_igual(antes, "a ferramenta real impede o commit")
    pendente = p.hooks / ".gitleaks-pending"
    p.espera_texto(
        pendente, r"credencial\.txt", "o marcador da ferramenta real nomeia o arquivo"
    )
    p.nega_texto(
        pendente,
        "kZ8mN3pQr7TvWxYz1AbCdEfGhJkLmNpQrStUvWxY",
        "o marcador nao carrega o valor do segredo em claro",
    )


def test_a_ferramenta_real_libera_o_indice_limpo(revisao: Prova) -> None:
    p = revisao
    _so_speckit(p)
    caminho = _com_gitleaks_real(p)
    antes = _pronta(p, "SegredoReal")
    st = p.roda(p.p.codigo, CALCULADORA, busca=caminho)
    p.espera_saida(0, st, "a ferramenta real libera o indice limpo")
    p.head_andou(antes, "indice limpo pela ferramenta real produz commit")


def test_perfil_que_desliga_a_varredura_commita_sem_ela(revisao: Prova) -> None:
    # O commit verde sem o binario na maquina e a prova de que o interruptor responde.
    p = revisao
    if p.perfil == "speckit":
        pytest.skip("so o perfil que desliga a varredura")
    antes = _pronta(p, "SegredoE")
    st = p.roda(p.p.codigo, CALCULADORA, busca=p.ambiente.com_duble, modo="limpo")
    p.espera_saida(0, st, "perfil que desliga a varredura fecha o turno sem ela")
    p.nega_texto(
        p.saida, "gitleaks:", "o portao nao anuncia varredura que o perfil desligou"
    )
    p.head_andou(
        antes, "perfil que desliga a varredura produz commit sem o binario na maquina"
    )
