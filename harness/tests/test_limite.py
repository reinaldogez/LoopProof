"""O limite de uso lido do fluxo, a decisao de pausar e as esperas do laco."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from limite import (
    MARGEM,
    Decisao,
    Limite,
    decide,
    do_evento,
    main,
    o_que_trava,
    segundos_ate,
    segundos_de,
    ultimo,
)

AGORA = 1_800_000_000


def _evento(status: str, reabre: int | None = None, **extra: object) -> str:
    info: dict[str, object] = {"status": status, "rateLimitType": "five_hour", **extra}
    if reabre is not None:
        info["resetsAt"] = reabre
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": info})


def test_o_evento_permitido_como_o_claude_emite_nao_estourou() -> None:
    linha = (
        '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed",'
        '"resetsAt":1795974600,"rateLimitType":"five_hour","overageStatus":"rejected",'
        '"unifiedWindows":{"five_hour":{"utilization":0.1,"resetsAt":1795974600,'
        '"status":"allowed"},"seven_day":{"utilization":0.6,"resetsAt":1796086800,'
        '"status":"allowed"}}}}'
    )
    limite = ultimo(linha)
    assert limite == Limite("allowed", 1795974600, "five_hour")
    assert not limite.estourado


def test_a_janela_estourada_vale_sobre_o_campo_de_cima() -> None:
    evento = json.loads(
        _evento(
            "allowed",
            AGORA + 100,
            unifiedWindows={
                "five_hour": {"status": "allowed", "resetsAt": AGORA + 100},
                "seven_day": {"status": "rejected", "resetsAt": AGORA + 9000},
            },
        )
    )
    assert do_evento(evento) == Limite("rejected", AGORA + 9000, "seven_day")


def test_vale_o_ultimo_evento_do_fluxo() -> None:
    texto = "\n".join(
        [_evento("allowed", AGORA), "nao e json", _evento("rejected", AGORA + 300)]
    )
    assert ultimo(texto) == Limite("rejected", AGORA + 300, "five_hour")


def test_fluxo_sem_evento_de_limite_nao_tem_limite() -> None:
    assert ultimo('{"type":"result","is_error":true}') is None


def test_livre_quando_nao_estourou_ou_nao_ha_evento() -> None:
    assert decide(None, AGORA, 3600).decisao is Decisao.LIVRE
    assert decide(Limite("allowed", AGORA), AGORA, 3600).decisao is Decisao.LIVRE
    # Estado que ainda nao existe nao pausa: o laco segue a classificacao de sempre.
    assert decide(Limite("outro", AGORA), AGORA, 3600).decisao is Decisao.LIVRE


def test_pausa_ate_a_reabertura_com_folga() -> None:
    espera = decide(Limite("rejected", AGORA + 300, "five_hour"), AGORA, 3600)
    assert espera.decisao is Decisao.PAUSA
    assert espera.segundos == 300 + MARGEM


def test_alem_da_espera_maxima_encerra() -> None:
    espera = decide(Limite("rejected", AGORA + 7 * 3600), AGORA, 6 * 3600)
    assert espera.decisao is Decisao.ALEM
    assert espera.reabre == AGORA + 7 * 3600


def test_espera_maxima_zero_desliga_a_retomada() -> None:
    assert decide(Limite("rejected", AGORA), AGORA, 0).decisao is Decisao.ALEM


def test_estourado_sem_reabertura_nao_adivinha() -> None:
    espera = decide(Limite("rejected", None), AGORA, 6 * 3600)
    assert espera.decisao is Decisao.SEM_REABERTURA


def test_reabertura_no_passado_espera_so_a_folga() -> None:
    assert decide(Limite("rejected", AGORA - 50), AGORA, 3600).segundos == MARGEM


def test_entre_varios_vale_o_que_reabre_por_ultimo() -> None:
    cedo = Limite("rejected", AGORA + 10)
    tarde = Limite("rejected", AGORA + 900)
    assert o_que_trava([cedo, None, Limite("allowed", AGORA), tarde]) == tarde
    assert o_que_trava([cedo, Limite("rejected", None)]) == Limite("rejected", None)
    assert o_que_trava([None, Limite("allowed")]) is None


def test_horario_de_hoje_e_de_amanha() -> None:
    agora = datetime(2026, 11, 29, 22, 30, 15)
    segundos, alvo = segundos_ate("23:00", agora)
    assert (segundos, alvo) == (29 * 60 + 45, datetime(2026, 11, 29, 23, 0))
    segundos, alvo = segundos_ate("7:05", agora)
    assert alvo == datetime(2026, 11, 30, 7, 5)
    assert segundos == int((alvo - agora).total_seconds())


@pytest.mark.parametrize("horario", ["24:00", "7h", "", "12:60", "ontem"])
def test_horario_invalido_e_recusado(horario: str) -> None:
    with pytest.raises(ValueError, match="horario invalido"):
        segundos_ate(horario, datetime(2026, 11, 29, 12, 0))


@pytest.mark.parametrize(
    ("texto", "segundos"),
    [("6h", 21600), ("90m", 5400), ("1h30m", 5400), ("45s", 45), ("0", 0)],
)
def test_duracao(texto: str, segundos: int) -> None:
    assert segundos_de(texto) == segundos


@pytest.mark.parametrize("texto", ["", "6", "seis", "1d", "h"])
def test_duracao_invalida_e_recusada(texto: str) -> None:
    with pytest.raises(ValueError, match="duracao invalida"):
        segundos_de(texto)


def test_linha_de_comando_decide_sobre_varios_arquivos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fluxo = tmp_path / "parte.jsonl"
    fluxo.write_text(_evento("allowed", 1) + "\n", encoding="utf-8")
    marcador = tmp_path / ".limite-de-uso"
    marcador.write_text(_evento("rejected", 4_000_000_000) + "\n", encoding="utf-8")
    assert main(["decide", "6h", str(fluxo), str(marcador), str(tmp_path / "x")]) == 0
    decisao, segundos, _quando, tipo = capsys.readouterr().out.splitlines()
    assert (decisao, tipo) == ("alem", "five_hour")
    assert int(segundos) > 6 * 3600


def test_linha_de_comando_recusa_valor_invalido(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["ate", "25:00"]) == 1
    assert "horario invalido" in capsys.readouterr().err
