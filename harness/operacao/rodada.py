"""O pedido de uma rodada do laco: qual feature, quantas iteracoes, e a linha que o executa."""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import casca
import limite
import progresso
from feature import VARIAVEL_FEATURE, FeatureNaoApontada, resolve
from tarefas import ForaDoTemplate

from operacao.instalacao import Instalacao

TETO_PADRAO = 8
ESPERA_MAXIMA_PADRAO = 6

# A maquina que suspende para o relogio do processo, e a espera acorda tarde ou nunca.
MAQUINA_LIGADA = (
    "A espera é do próprio laço: a máquina precisa ficar ligada e sem suspender até lá."
)

# As linhas do laco que mudam o que a tela diz da rodada. O instante vem como o laco o escreve,
# em hora local.
INSTANTE = r"(\d{2}:\d{2} de \d{2}/\d{2})"
AGUARDANDO_O_INICIO = re.compile(r"ralph: a rodada começa às " + INSTANTE)
INICIO_ATINGIDO = re.compile(r"ralph: horário de início atingido")
PAUSADO = re.compile(r"ralph: limite de uso \(([^)]*)\) — pausado até " + INSTANTE)
RETOMANDO = re.compile(r"ralph: retomando a sessão")
ALEM_DA_ESPERA = re.compile(r"ralph: limite de uso \(([^)]*)\) — reabre às " + INSTANTE)
# O commit de uma tarefa e o bloqueio de outra: as duas mudam o progresso da feature.
MUDOU_A_FILA = re.compile(r"^\s+✓ |^ralph: tarefa bloqueada")

# O que cada saida do `ralph.sh` quer dizer, para quem le a tela e nao o codigo do laco.
SIGNIFICADO_DA_SAIDA = {
    0: "chegou ao que foi pedido, a fila acabou ou o teto de iterações foi atingido",
    1: "a rodada parou — tarefa bloqueada, pré-condição ou erro; o motivo está acima",
    2: "ambiente: API ou infraestrutura fora; o trabalho pode estar íntegro na árvore",
}


def features(raiz: Path) -> list[str]:
    """As features do Spec Kit que tem fila, relativas a raiz, em ordem."""
    especificacoes = raiz / "specs"
    if not especificacoes.is_dir():
        return []
    return sorted(
        f"specs/{d.name}"
        for d in especificacoes.iterdir()
        if (d / "tasks.md").is_file()
    )


def feature_apontada(raiz: Path) -> str:
    """A feature que o laco usaria sem escolha, relativa a raiz; vazio quando nenhuma."""
    try:
        diretorio = resolve(raiz, {}).diretorio
    except FeatureNaoApontada:
        return ""
    try:
        return diretorio.resolve().relative_to(raiz.resolve()).as_posix()
    except ValueError:
        return diretorio.as_posix()


@dataclass(frozen=True)
class Resumo:
    """O progresso da feature para a tela: a linha sempre visivel e as fases recolhidas.

    `lido` falta quando a fila nao pode ser lida, e a linha diz por que.
    """

    linha: str
    fases: tuple[str, ...] = ()
    lido: progresso.Progresso | None = None


# Ate onde a rodada vai. O teto de iteracoes continua por baixo, como protecao.
ATE_TAREFAS = "tarefas"
ATE_FASES = "fases"
ATE_FEATURE = "feature"
RODAR_ATE = {
    ATE_FASES: "o fim de N fases",
    ATE_TAREFAS: "N tarefas",
    ATE_FEATURE: "a feature acabar",
}
# Uma reprovacao gasta uma sessao sem concluir tarefa: tres sessoes por tarefa e o mesmo
# folego do teto de reprovacoes padrao.
SESSOES_POR_TAREFA = 3


def descreve_ate(ate: str, quantas: int) -> str:
    """`o fim de 2 fases`, `1 tarefa`, `a feature acabar`."""
    if ate == ATE_FASES:
        return f"o fim de {quantas} {'fase' if quantas == 1 else 'fases'}"
    if ate == ATE_TAREFAS:
        return f"{quantas} {'tarefa' if quantas == 1 else 'tarefas'}"
    return RODAR_ATE[ATE_FEATURE]


def tarefas_no_alcance(lido: progresso.Progresso, ate: str, quantas: int) -> int:
    """Quantas tarefas o pedido alcanca, contando so as que o laco pode executar agora."""
    if ate == ATE_TAREFAS:
        return min(quantas, lido.executaveis)
    if ate == ATE_FASES:
        return sum(f.executaveis for f in lido.abertas_para_o_laco()[:quantas])
    return lido.executaveis


def teto_automatico(lido: progresso.Progresso | None, ate: str, quantas: int) -> int:
    """Tres sessoes por tarefa alcancada; sem fila legivel, o teto de sempre."""
    if lido is None:
        return TETO_PADRAO
    return max(1, SESSOES_POR_TAREFA * tarefas_no_alcance(lido, ate, quantas))


def explica_rodar_ate(teto: int) -> str:
    return (
        "O laço faz uma tarefa da fila da feature escolhida por vez, cada uma numa sessão do "
        "agente, e para quando chega ao que você escolheu: N tarefas commitadas, o fim de N "
        "fases ou a feature inteira. Uma fase termina para o laço quando não resta nela "
        "tarefa que ele possa fazer; manual e bloqueada ficam para uma pessoa.\n\n"
        f"Por baixo há um teto de {teto} sessões, três por tarefa pedida, porque uma "
        "reprovação gasta uma sessão sem concluir tarefa. O laço também para antes quando a "
        "fila trava esperando uma pessoa, quando duas tarefas bloqueiam seguidas, quando o "
        "limite de uso passaria da espera máxima, ou quando você aperta Parar. Rodar de novo "
        "continua de onde parou."
    )


def resumo(instalacao: Instalacao, feature: str) -> Resumo:
    if not feature:
        return Resumo("Nenhuma feature com tasks.md em specs/.")
    try:
        lido = progresso.da_feature(
            instalacao.repositorio,
            instalacao.repositorio / feature,
            instalacao.perfil().manual,
        )
    except ForaDoTemplate as erro:
        return Resumo(f"O tasks.md não segue o template do Spec Kit: {erro}")
    except OSError as erro:
        return Resumo(f"Não consegui ler o tasks.md: {erro}")
    return Resumo(lido.linha(), tuple(lido.linhas_das_fases()), lido)


def mudou_a_fila(linha: str) -> bool:
    return bool(MUDOU_A_FILA.search(linha))


VARIAVEL_SO_LACO = "PERFIL_SO_LACO"

# O que sobra sem o portao, dito ao lado da escolha: a autoverificacao do implement e instrucao
# ao modelo, nao comando executado.
SEM_O_PORTAO = (
    "Sem o portão, nada roda depois do agente: nem build, nem testes, nem estilo, nem revisão, "
    "nem varredura de segredo, nem a conferência do [X]. O que sobra é a autoverificação do "
    "implement do Spec Kit, que é instrução ao modelo e não comando executado: ninguém confere "
    "o código de saída, os comandos são os que o agente escolher, e teste afrouxado, segredo e "
    "comentário com procedência passam. O laço commita a tarefa que ganhar o [X], com o rodapé "
    '"Portao: desligado".'
)


# As permissoes do agente do laco sao escolha do time, e nao da tela: ela so diz o que vale.
PERMISSOES_EM_UMA_LINHA = "O agente do laço roda com bypassPermissions; as recusas são do harness e do repositório."
PERMISSOES = (
    "O agente do laço roda com bypassPermissions: durante a sessão ele pode rodar qualquer "
    "comando, acessar a rede, ler e escrever fora do projeto (como ~/.ssh e ~/.aws) e instalar "
    "pacote. O portão protege o histórico do repositório, não a máquina.\n\n"
    "O harness recusa sempre, em toda sessão que o laço abre: git commit (quem commita a tarefa "
    "é o portão) e editar a própria instalação — .claude/harness/, .claude/agents/, "
    ".claude/settings*.json e .git/. O laço confere a instalação antes e depois de cada sessão, "
    "e a sessão que a alterar para a rodada com o trabalho guardado.\n\n"
    "O resto é do time: as recusas (deny) do .claude/settings.json do repositório valem também "
    "para o laço, e uma regra ask vira recusa, porque não há ninguém para responder. O que "
    "protege a máquina de verdade é rodar o laço num container ou numa VM, sem credencial de "
    "nuvem nem chave SSH montada.\n\n"
    "Mudar o perfil, um revisor ou o contrato de propósito, entre rodadas, é livre. O revisor "
    "próprio do time é um agente com outro nome em .claude/agents/, apontado em "
    "PERFIL_REVISORES."
)


def grava_so_laco(instalacao: Instalacao, ligado: bool) -> None:
    """Liga ou desliga o portao pelo perfil.

    Desligar tira a escolha do bloco, devolvendo a decisao ao perfil declarado; so quando o
    proprio perfil declarado pede o modo sem portao a tela grava o desligamento explicito.
    """
    instalacao.grava({VARIAVEL_SO_LACO: "1" if ligado else None})
    if not ligado and instalacao.perfil().so_laco:
        instalacao.grava({VARIAVEL_SO_LACO: "0"})


VARIAVEL_TENTATIVAS = "PERFIL_TENTATIVAS_TETO"
TENTATIVAS_MAXIMO = 20
TENTATIVAS = (
    "Quantas vezes o portão pode reprovar a mesma tarefa antes de ela ficar bloqueada para "
    "uma pessoa olhar. Sem esse limite, uma tarefa que nunca passa ficaria em laço sendo "
    "reprovada e consumiria todo o limite de uso do plano."
)


def grava_tentativas(instalacao: Instalacao, teto: int) -> None:
    """Grava o teto de reprovacoes por tarefa, so quando ele difere do perfil declarado.

    Gravar o que o perfil ja dava fixaria no bloco um padrao que pode mudar. Nao ha teto
    infinito: sem ele, a tarefa que nunca passa consome o limite de uso inteiro.
    """
    if not 1 <= teto <= TENTATIVAS_MAXIMO:
        raise ValueError(
            f"reprovacoes por tarefa fora de 1..{TENTATIVAS_MAXIMO}: {teto}"
        )
    instalacao.grava({VARIAVEL_TENTATIVAS: None})
    if instalacao.perfil().tentativas_teto != teto:
        instalacao.grava({VARIAVEL_TENTATIVAS: str(teto)})


def significado(saida: int) -> str:
    return SIGNIFICADO_DA_SAIDA.get(saida, "saída inesperada do laço")


@dataclass(frozen=True)
class Pedido:
    """A rodada pedida. As regras de espera e de retomada sao do laco; a tela so as passa.

    `espera_maxima` em horas; zero desliga a retomada automatica pelo limite de uso. `ate` e
    `quantas` dizem onde a rodada para; `iteracoes` e o teto por baixo disso.
    """

    feature: str
    iteracoes: int = TETO_PADRAO
    iniciar_em: str = ""
    espera_maxima: int = ESPERA_MAXIMA_PADRAO
    retomar: bool = False
    ate: str = ATE_FEATURE
    quantas: int = 1

    def programa(self) -> str:
        return casca.interpretador()

    def opcoes(self) -> list[str]:
        opcoes = []
        if self.ate == ATE_TAREFAS:
            opcoes += ["--ate-tarefas", str(self.quantas)]
        elif self.ate == ATE_FASES:
            opcoes += ["--ate-fases", str(self.quantas)]
        if self.iniciar_em:
            opcoes += ["--iniciar-em", self.iniciar_em]
        if self.espera_maxima != ESPERA_MAXIMA_PADRAO:
            espera = f"{self.espera_maxima}h" if self.espera_maxima else "0"
            opcoes += ["--espera-maxima", espera]
        if self.retomar:
            opcoes.append("--retomar")
        return opcoes

    def argumentos(self, instalacao: Instalacao) -> list[str]:
        return [instalacao.laco.as_posix(), *self.opcoes(), str(self.iteracoes)]

    def inicio(self, agora: datetime) -> datetime | None:
        """Quando a rodada pedida comeca; `None` quando comeca ja."""
        if not self.iniciar_em:
            return None
        return limite.segundos_ate(self.iniciar_em, agora)[1]

    def ambiente(self) -> dict[str, str]:
        """A feature viaja pela variavel do Spec Kit: nada e escrito no repositorio."""
        return {VARIAVEL_FEATURE: self.feature} if self.feature else {}


@dataclass(frozen=True)
class Espera:
    """O laco esperando: o que ele espera e ate quando, para a tela contar o tempo."""

    motivo: str
    ate: datetime | None


def instante(texto: str, agora: datetime) -> datetime | None:
    """O instante `HH:MM de DD/MM` do laco, no ano em que ele cai a partir de agora."""
    try:
        # O ano entra na leitura: sem ele o 29 de fevereiro cai num ano que nao o tem.
        lido = datetime.strptime(f"{agora.year} {texto}", "%Y %H:%M de %d/%m")
    except ValueError:
        return None
    # Uma espera nunca fica para tras: dezembro esperando janeiro e o ano seguinte.
    if lido < agora - timedelta(days=1):
        lido = lido.replace(year=agora.year + 1)
    return lido


def espera_que_comeca(linha: str, agora: datetime) -> Espera | None:
    """A espera que a linha do laco anuncia, ou `None` quando ela nao anuncia nenhuma."""
    if casado := AGUARDANDO_O_INICIO.search(linha):
        return Espera("aguardando o horário de início", instante(casado[1], agora))
    if casado := PAUSADO.search(linha):
        return Espera(
            f"pausado pelo limite de uso ({casado[1]})", instante(casado[2], agora)
        )
    return None


def espera_acabou(linha: str) -> bool:
    return bool(INICIO_ATINGIDO.search(linha) or RETOMANDO.search(linha))


def contagem(espera: Espera, agora: datetime) -> str:
    """A frase da espera com o tempo que falta, em horas e minutos."""
    if espera.ate is None:
        return f"{espera.motivo.capitalize()}."
    restante = max(0, int((espera.ate - agora).total_seconds()))
    horas, resto = divmod(restante, 3600)
    minutos, segundos = divmod(resto, 60)
    falta = (
        f"{horas} h {minutos:02d} min" if horas else f"{minutos} min {segundos:02d} s"
    )
    return (
        f"{espera.motivo.capitalize()} até {espera.ate:%H:%M de %d/%m} — faltam {falta}. "
        f"{MAQUINA_LIGADA}"
    )


def reabertura_alem(linha: str) -> str:
    """A frase para quem le quando o laco encerrou por um limite alem da espera maxima."""
    casado = ALEM_DA_ESPERA.search(linha)
    if not casado:
        return ""
    return (
        f"O limite de uso ({casado[1]}) reabre às {casado[2]}, além da espera máxima. "
        'Depois disso, marque "Continuar a sessão parada no limite" e inicie de novo.'
    )


class Linhas:
    """As linhas completas da saida do laco, a partir de pedacos de texto."""

    def __init__(self) -> None:
        self._resto = ""

    def completas(self, texto: str) -> list[str]:
        *linhas, self._resto = (self._resto + texto).split("\n")
        return linhas


class Decodificador:
    """Texto da saida do laco a partir de pedacos de bytes que podem cortar um caractere."""

    def __init__(self) -> None:
        self._interno = codecs.getincrementaldecoder("utf-8")(errors="replace")

    def texto(self, pedaco: bytes) -> str:
        # O `\r` sai sozinho, e nao so o par `\r\n`: o par pode chegar partido entre dois
        # pedacos, e o laco nao usa retorno de carro para redesenhar linha.
        return self._interno.decode(pedaco).replace("\r", "")
