"""Limite de uso do plano, lido do fluxo de eventos, e as esperas do laco.

Uso:
    uv run --no-project --quiet limite.py decide <espera-maxima> <fluxo-ou-marcador> ...
    uv run --no-project --quiet limite.py ate <HH:MM>
    uv run --no-project --quiet limite.py duracao <6h|90m|45s|0>

`decide` le o ultimo `rate_limit_event` de cada arquivo e imprime quatro linhas: a decisao
(`livre`, `pausa`, `alem` ou `sem-reabertura`), quantos segundos esperar, quando o limite
reabre em hora local e o tipo da janela que estourou. `ate` imprime quantos segundos faltam
para a proxima ocorrencia do horario e esse instante em hora local. `duracao` converte a espera
maxima em segundos. Valor invalido sai com 1, dizendo por que.

Toda sessao do `claude` emite o evento, com `status: allowed` enquanto ha limite. A janela que
estourou vem com `status: rejected`, e cada janela traz o proprio `resetsAt` em `unifiedWindows`.
A decisao e estrutural: le o estado e o instante declarados pelo evento, nunca texto de
mensagem. Estado que nao seja de estouro, inclusive um que ainda nao exista, nao pausa nada, e
o laco segue a classificacao de fim de sempre.
"""

from __future__ import annotations

import io
import json
import re
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path

ESTOURADO = "rejected"
# Folga depois do instante declarado: retomar no segundo exato arrisca bater na janela antes
# de ela reabrir do lado do servidor.
MARGEM = 60
HORARIO = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
DURACAO = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$")


class Decisao(Enum):
    LIVRE = "livre"
    PAUSA = "pausa"
    ALEM = "alem"
    SEM_REABERTURA = "sem-reabertura"


@dataclass(frozen=True)
class Limite:
    status: str
    reabre: int | None = None
    tipo: str = ""

    @property
    def estourado(self) -> bool:
        return self.status == ESTOURADO


@dataclass(frozen=True)
class Espera:
    decisao: Decisao
    segundos: int = 0
    reabre: int | None = None
    tipo: str = ""


def _instante(valor: object) -> int | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    return int(valor)


def do_evento(evento: dict[str, object]) -> Limite | None:
    """O limite que um `rate_limit_event` declara; `None` para qualquer outro evento.

    Com mais de uma janela estourada, vale a que reabre por ultimo: antes dela nenhuma sessao
    passa.
    """
    if evento.get("type") != "rate_limit_event":
        return None
    info = evento.get("rate_limit_info")
    if not isinstance(info, dict):
        return None
    status = str(info.get("status", ""))
    reabre = _instante(info.get("resetsAt"))
    tipo = str(info.get("rateLimitType", ""))
    janelas = info.get("unifiedWindows")
    if isinstance(janelas, dict):
        estouradas = [
            (_instante(janela.get("resetsAt")), nome)
            for nome, janela in janelas.items()
            if isinstance(janela, dict) and janela.get("status") == ESTOURADO
        ]
        datadas = [(quando, nome) for quando, nome in estouradas if quando is not None]
        if datadas:
            reabre, tipo = max(datadas)
            status = ESTOURADO
    return Limite(status=status, reabre=reabre, tipo=tipo)


def ultimo(texto: str) -> Limite | None:
    """O ultimo limite declarado no fluxo; linha que nao e objeto JSON e descartada."""
    achado = None
    for linha in texto.splitlines():
        try:
            evento = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if isinstance(evento, dict):
            achado = do_evento(evento) or achado
    return achado


def o_que_trava(limites: Iterable[Limite | None]) -> Limite | None:
    """Dos limites lidos, o estourado que reabre por ultimo; sem reabertura vence, se houver."""
    estourados = [limite for limite in limites if limite and limite.estourado]
    if not estourados:
        return None
    sem_data = [limite for limite in estourados if limite.reabre is None]
    if sem_data:
        return sem_data[0]
    return max(estourados, key=lambda limite: limite.reabre or 0)


def decide(limite: Limite | None, agora: float, espera_maxima: int) -> Espera:
    if limite is None or not limite.estourado:
        return Espera(Decisao.LIVRE)
    if limite.reabre is None:
        return Espera(Decisao.SEM_REABERTURA, tipo=limite.tipo)
    segundos = max(0, limite.reabre - int(agora)) + MARGEM
    decisao = Decisao.PAUSA if segundos <= espera_maxima else Decisao.ALEM
    return Espera(decisao, segundos, limite.reabre, limite.tipo)


def segundos_ate(horario: str, agora: datetime) -> tuple[int, datetime]:
    """Quanto falta para a proxima vez que o relogio local marca `HH:MM`, e esse instante.

    O horario que ja passou hoje e o de amanha: quem pede 07:00 as 23:00 quer a manha seguinte.
    """
    casado = HORARIO.match(horario.strip())
    if not casado:
        raise ValueError(f"horario invalido: {horario!r} (use HH:MM, de 00:00 a 23:59)")
    alvo = agora.replace(
        hour=int(casado.group(1)), minute=int(casado.group(2)), second=0, microsecond=0
    )
    if alvo <= agora:
        alvo += timedelta(days=1)
    return int((alvo - agora).total_seconds()), alvo


def segundos_de(duracao: str) -> int:
    texto = duracao.strip()
    if texto == "0":
        return 0
    casado = DURACAO.match(texto)
    if not texto or not casado or not any(casado.groups()):
        raise ValueError(
            f"duracao invalida: {duracao!r} (use horas, minutos e segundos, como 6h, 90m ou 1h30m)"
        )
    horas, minutos, segundos = (int(parte or 0) for parte in casado.groups())
    return horas * 3600 + minutos * 60 + segundos


def legivel(instante: int | None) -> str:
    if instante is None:
        return "-"
    return datetime.fromtimestamp(instante).strftime("%H:%M de %d/%m")


def _le(arquivo: Path) -> str:
    if not arquivo.is_file():
        return ""
    return arquivo.read_text(encoding="utf-8", errors="replace")


def main(argv: list[str]) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(newline="\n", encoding="utf-8")
    try:
        if len(argv) >= 3 and argv[0] == "decide":
            limite = o_que_trava(ultimo(_le(Path(a))) for a in argv[2:])
            espera = decide(limite, time.time(), segundos_de(argv[1]))
            print(espera.decisao.value)
            print(espera.segundos)
            print(legivel(espera.reabre))
            print(espera.tipo or "-")
            return 0
        if len(argv) == 2 and argv[0] == "ate":
            segundos, alvo = segundos_ate(argv[1], datetime.now())
            print(segundos)
            print(alvo.strftime("%H:%M de %d/%m"))
            return 0
        if len(argv) == 2 and argv[0] == "duracao":
            print(segundos_de(argv[1]))
            return 0
    except ValueError as erro:
        print(erro, file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
