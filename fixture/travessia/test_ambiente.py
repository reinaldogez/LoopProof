"""O laco diante do ambiente: falha de API, limite de uso, instalacao alterada, horario, `jq`."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from apoio import BASH, Prova, acrescenta_texto, apaga, para_bash, roda_linha

# ---- falha de API nao e falha de tarefa ------------------------------------------------------


def test_sessao_que_nao_comecou_e_ambiente(prova: Prova) -> None:
    st = prova.laco("laco-api-sem-inicio")
    prova.espera_saida(
        2, st, "sessao que nao comecou sai como ambiente, nao como tarefa"
    )
    prova.espera_texto(
        prova.saida,
        "não chegou a começar",
        "a sessao que nao comecou e anunciada como tal",
    )
    prova.nega_texto(
        prova.saida,
        "não produziu commit",
        "sessao que nao comecou nao e culpada pela tarefa",
    )
    prova.espera_texto(
        prova.tmp_laco / "ralph-sessoes.log",
        "api-sem-inicio",
        "o registro guarda o desfecho da sessao que nao comecou",
    )


def test_sessao_cortada_e_ambiente(prova: Prova) -> None:
    st = prova.laco("laco-api-cortada")
    prova.espera_saida(2, st, "sessao cortada sai como ambiente, nao como tarefa")
    prova.espera_texto(
        prova.saida, "cortada no meio", "a sessao cortada e anunciada como tal"
    )
    prova.espera_texto(
        prova.saida, "claude --resume", "o laco oferece retomar a sessao"
    )
    prova.nega_texto(
        prova.saida, "não produziu commit", "sessao cortada nao e culpada pela tarefa"
    )
    prova.espera_texto(
        prova.tmp_laco / "ralph-sessoes.log", "429", "o registro guarda o status da API"
    )


def test_fim_limpo_sem_commit_e_falha_de_tarefa(prova: Prova) -> None:
    st = prova.laco("laco-fim-limpo")
    prova.espera_saida(1, st, "fim limpo sem commit continua sendo falha de tarefa")
    prova.espera_texto(
        prova.saida,
        "não produziu commit",
        "fim limpo sem commit mantem a mensagem indistinta",
    )
    prova.nega_texto(
        prova.saida, "pausado até", "limite permitido no fluxo nao pausa nada"
    )


# ---- limite de uso: o laco pausa ate reabrir e retoma a mesma sessao -------------------------
# A sessao parada no limite nao e a tarefa falhando: o trabalho esta na arvore. Dentro da espera
# maxima, o laco dorme ate a reabertura e retoma a mesma sessao, sem contar tentativa; alem
# dela, encerra dizendo quando reabre e como retomar. A espera e do duble de `sleep`.


def test_limite_perto_pausa_e_retoma_a_mesma_sessao(prova: Prova) -> None:
    primeira = prova.p.primeira
    antes = prova.head()
    st = prova.laco("laco-limite-perto,laco-commita")
    prova.espera_saida(
        0, st, "limite com reabertura proxima: a rodada pausa, retoma e fecha a tarefa"
    )
    prova.espera_texto(
        prova.saida,
        "pausado até [0-9]{2}:[0-9]{2}",
        "a pausa e anunciada com o horario da reabertura",
    )
    esperas = prova.esperas()
    espera = esperas[0] if esperas else ""
    prova.confere(
        espera.isdigit() and 300 < int(espera) <= 360,
        "a espera vai ate a reabertura declarada, com folga",
        f"o laco pediu '{espera or '<nenhuma>'}' segundos",
    )
    abertas = prova.sessoes_abertas()
    prova.confere(
        abertas == "2",
        "a retomada e uma segunda chamada do agente",
        f"{abertas} chamada(s)",
    )
    n_sessoes, sid_estado, desfecho = prova.sessao_do_estado(primeira)
    retomada = prova.argv_depois("--resume")
    prova.confere(
        retomada == sid_estado
        and "--session-id" not in prova.registro("argv").split("\n"),
        "a retomada e da mesma sessao, pelo id dela",
        f"--resume '{retomada}', estado '{sid_estado}'",
    )
    prova.confere(
        n_sessoes == "1" and desfecho == "commit",
        "o estado registra uma sessao so, fechada com commit",
        f"{n_sessoes} sessao(oes), desfecho '{desfecho}'",
    )
    prova.espera_estado(
        primeira, "tentativas", "", "corte por limite nao conta tentativa"
    )
    prova.head_andou(antes, "a tarefa retomada fecha com commit")


def test_limite_da_revisao_do_portao_espera_do_mesmo_jeito(prova: Prova) -> None:
    # A sessao terminou bem, e o evento que o portao deixou ao lado dos ganchos e o que o laco le.
    antes = prova.head()
    st = prova.laco("laco-limite-do-portao,laco-commita")
    prova.espera_saida(
        0, st, "revisao no limite: o laco pausa, retoma a sessao e a tarefa fecha"
    )
    prova.espera_texto(
        prova.saida,
        r"limite de uso \(seven_day\) — pausado até",
        "a pausa nomeia a janela que o portao achou",
    )
    abertas = prova.sessoes_abertas()
    prova.confere(
        abertas == "2" and bool(prova.argv_depois("--resume")),
        "a revisao segurada pelo limite volta pela mesma sessao",
        f"{abertas} chamada(s)",
    )
    prova.head_andou(antes, "a tarefa segurada pela revisao fecha com commit")
    prova.nega_arquivo(
        prova.hooks / ".limite-de-uso", "o evento de limite do portao nao sobra"
    )


def test_limite_longe_encerra_e_o_retomar_continua(prova: Prova) -> None:
    primeira = prova.p.primeira
    st = prova.laco("laco-limite-longe")
    prova.espera_saida(2, st, "limite alem da espera maxima encerra como ambiente")
    prova.espera_texto(
        prova.saida,
        "reabre às [0-9]{2}:[0-9]{2}",
        "o encerramento diz quando o limite reabre",
    )
    prova.espera_texto(
        prova.saida, r"ralph\.sh --retomar", "o encerramento diz como retomar"
    )
    prova.confere(
        not prova.esperas(),
        "alem da espera maxima o laco nao dorme",
        f"pediu {' '.join(prova.esperas())}",
    )
    _, sid_cortada, desfecho = prova.sessao_do_estado(primeira)
    prova.confere(
        desfecho == "limite-de-uso",
        "o estado registra a sessao parada no limite",
        f"desfecho '{desfecho}'",
    )
    prova.espera_estado(
        primeira, "tentativas", "", "a sessao parada no limite nao conta tentativa"
    )
    prova.espera_estado(
        primeira,
        "estado",
        "em-andamento",
        "a tarefa parada no limite segue em andamento",
    )

    antes = prova.head()
    st = prova.laco("laco-commita", opcoes="--retomar")
    prova.espera_saida(
        0, st, "--retomar continua a sessao parada, com o trabalho dela na arvore"
    )
    retomada = prova.argv_depois("--resume")
    prova.confere(
        retomada == sid_cortada,
        "--retomar retoma a sessao que parou no limite",
        f"--resume '{retomada}', esperava '{sid_cortada}'",
    )
    n_sessoes, _, desfecho = prova.sessao_do_estado(primeira)
    prova.confere(
        n_sessoes == "1" and desfecho == "commit",
        "a sessao retomada fecha o mesmo registro com commit",
        f"{n_sessoes} sessao(oes), desfecho '{desfecho}'",
    )
    prova.head_andou(antes, "a tarefa retomada pelo --retomar fecha com commit")


def test_retomar_sem_sessao_parada_recusa(prova: Prova) -> None:
    st = prova.laco(opcoes="--retomar")
    prova.espera_saida(1, st, "--retomar sem sessao parada no limite recusa")
    prova.nega_chamada("--retomar sem nada a retomar nao abre sessao")


def test_espera_maxima_zero_desliga_a_retomada(prova: Prova) -> None:
    st = prova.laco("laco-limite-perto", opcoes="--espera-maxima 0")
    prova.espera_saida(2, st, "espera maxima zero desliga a retomada")
    prova.espera_texto(
        prova.saida,
        r"além da espera máxima \(0\)",
        "o encerramento cita a espera maxima pedida",
    )


def test_limite_sem_reabertura_nao_adivinha_espera(prova: Prova) -> None:
    st = prova.laco("laco-limite-sem-reabertura")
    prova.espera_saida(2, st, "limite sem reabertura declarada encerra como ambiente")
    prova.espera_texto(
        prova.saida, "não diz quando reabre", "o laco diz que nao soube quando reabre"
    )
    prova.confere(
        not prova.esperas(),
        "sem reabertura declarada o laco nao adivinha uma espera",
        f"pediu {' '.join(prova.esperas())}",
    )


# ---- a sessao nao altera a instalacao do harness ---------------------------------------------
# O agente que desliga o portao no perfil estaria verificando o proprio trabalho com regras que
# ele mesmo trocou. A conferencia antes x depois da sessao pega o que escapou da recusa; a
# mudanca proposital entre rodadas nao dispara nada.


def test_sessao_que_altera_a_instalacao_para_a_rodada(prova: Prova) -> None:
    antes = prova.head()
    st = prova.laco("laco-adultera")
    prova.espera_saida(1, st, "sessao que altera a instalacao para a rodada")
    prova.espera_texto(
        prova.saida, "alterou a instalação do harness", "a alteracao e anunciada"
    )
    prova.espera_texto(
        prova.saida,
        r"alterado: \.claude/harness/perfil\.sh",
        "a conferencia nomeia o arquivo alterado",
    )
    prova.head_igual(antes, "a sessao que alterou a instalacao nao deixa commit")
    prova.confere(
        bool(
            prova.git(
                "for-each-ref",
                "--format=%(refname)",
                "refs/harness/instalacao-alterada/",
            )
        ),
        "o trabalho da sessao fica guardado com o nome da tarefa",
        "nenhuma referencia em refs/harness/instalacao-alterada/",
    )
    _, _, desfecho = prova.sessao_do_estado(prova.p.primeira)
    prova.confere(
        desfecho == "instalacao-alterada",
        "o estado registra a sessao que alterou a instalacao",
        f"desfecho '{desfecho}'",
    )


def test_revisor_do_time_editado_entre_rodadas_segue(prova: Prova) -> None:
    agente = prova.destino / ".claude" / "agents" / "task-reviewer.md"
    acrescenta_texto(agente, "\nRegra do time, posta entre rodadas.\n")
    st = prova.laco("laco-commita")
    prova.espera_saida(0, st, "mudanca proposital entre rodadas nao para a rodada")
    prova.nega_texto(
        prova.saida, "alterou a instalação", "a mudanca entre rodadas nao e acusada"
    )
    prova.espera_texto(
        prova.repo.inst / "settings.json",
        r"Edit\(\*\*/\.claude/harness/\*\*\)",
        "a sessao do laco recusa editar a instalacao",
    )


# ---- horario de inicio: as pre-condicoes rodam ja, a rodada espera ate o horario -------------


def test_com_horario_de_inicio_a_rodada_espera_e_comeca(prova: Prova) -> None:
    st = prova.laco("laco-commita", opcoes="--iniciar-em 23:59")
    prova.espera_saida(0, st, "com horario de inicio a rodada espera e comeca")
    prova.espera_texto(
        prova.saida, "a rodada começa às 23:59", "o laco anuncia o horario de inicio"
    )
    esperas = prova.esperas()
    espera = esperas[0] if esperas else ""
    prova.confere(
        espera.isdigit() and 0 <= int(espera) <= 86400,
        "a espera do horario de inicio e de no maximo um dia",
        f"o laco pediu '{espera or '<nenhuma>'}'",
    )


def test_horario_de_inicio_invalido_impede_a_rodada(prova: Prova) -> None:
    st = prova.laco(opcoes="--iniciar-em 25:00")
    prova.espera_saida(1, st, "horario de inicio invalido impede a rodada")
    prova.espera_texto(
        prova.saida, "horario invalido", "a recusa diz que o horario e invalido"
    )
    prova.nega_chamada("horario invalido nao abre sessao")


def test_espera_maxima_invalida_impede_a_rodada(prova: Prova) -> None:
    st = prova.laco(opcoes="--espera-maxima seis")
    prova.espera_saida(1, st, "espera maxima invalida impede a rodada")
    prova.nega_chamada("espera maxima invalida nao abre sessao")


# ---- a classificacao e o fluxo legivel nao dependem do jq ------------------------------------
# O laco classifica o fim e traduz o fluxo pela mesma leitura com ou sem `jq` na maquina: quem
# decide se a rodada morreu por ambiente ou por tarefa e o `desfecho.py`, e quem torna o fluxo
# legivel e o `fluxo.py`. Um `jq` alcancavel nao pode mudar nenhum dos dois.

CLASSIFICA = (
    'a="$(uv run --no-project --quiet "$1/desfecho.py" "$2" | sed -n \'1p\')"\n'
    "b=\"$(uv run --no-project --quiet \"$1/desfecho.py\" \"$3\" | tr '\\t\\r' '  ' | tr '\\n' ' ')\"\n"
    'printf \'%s %s\' "$a" "$b"\n'
)
LEGIVEL = 'uv run --no-project --quiet "$1/fluxo.py" "$2" | tr -d \'\\r\'\n'


def _fluxo_do_duble(prova: Prova, modo: str, arquivo: Path) -> None:
    """O fluxo que o duble do agente escreve naquele modo, so a saida padrao."""
    with arquivo.open("wb") as saida:
        subprocess.run(
            [BASH, para_bash(prova.ambiente.duble_dir / "claude")],
            cwd=prova.destino,
            env=prova.ambiente.com(PROVA_DUBLE_MODO=modo),
            stdin=subprocess.DEVNULL,
            stdout=saida,
            stderr=subprocess.DEVNULL,
            check=False,
        )


def _sem_jq() -> str:
    ficam = []
    for entrada in os.environ.get("PATH", "").split(os.pathsep):
        if not entrada:
            continue
        if any(
            (Path(entrada) / f"jq{s}").exists() for s in ("", ".exe", ".cmd", ".bat")
        ):
            continue
        ficam.append(entrada)
    return os.pathsep.join(ficam)


def test_classificacao_e_fluxo_legivel_sem_depender_do_jq(prova: Prova) -> None:
    sem_inicio = prova.repo.irmao("fluxo-sem-inicio.jsonl")
    cortada = prova.repo.irmao("fluxo-cortada.jsonl")
    _fluxo_do_duble(prova, "laco-api-sem-inicio", sem_inicio)
    _fluxo_do_duble(prova, "laco-api-cortada", cortada)

    caminho_sem_jq = _sem_jq()
    if prova.ambiente.alcanca("jq", caminho_sem_jq):
        prova.nok(
            "a classificacao do fim concorda sem-jq",
            "jq continua alcancavel; o ramo nao provaria nada",
        )
        caminho_sem_jq = ""

    for nome in ("com-jq", "sem-jq"):
        caminho = os.environ.get("PATH", "")
        if nome == "sem-jq":
            caminho = os.pathsep.join([caminho_sem_jq, str(prova.ambiente.uv_dir)])
        ambiente = {**prova.ambiente.variaveis, "PATH": caminho}
        ganchos = para_bash(prova.hooks)
        resultado = roda_linha(
            CLASSIFICA,
            ganchos,
            para_bash(sem_inicio),
            para_bash(cortada),
            cwd=prova.destino,
            ambiente=ambiente,
        ).texto
        prova.confere(
            resultado.startswith("sem-inicio cortada 429 rate_limit api_error "),
            f"a classificacao do fim concorda {nome}",
            f"veio '{resultado}'",
        )
        legivel = roda_linha(
            LEGIVEL, ganchos, para_bash(cortada), cwd=prova.destino, ambiente=ambiente
        ).texto
        inicio = legivel.find("sessão iniciada  (claude-opus-5-5)")
        prova.confere(
            inicio >= 0
            and "→ Edit  src/Prova.Nucleo/Calculadora.cs" in legivel[inicio:],
            f"o fluxo legivel sai igual {nome}",
            f"veio '{legivel}'",
        )
    apaga(sem_inicio)
    apaga(cortada)
