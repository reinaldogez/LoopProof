"""Segunda passada de revisao: os revisores do perfil sobre o indice preparado.

Uso:
    uv run --no-project --quiet revisao.py portao --raiz <repo> --ganchos <dir>
        [--revisor <nome> ...] [--precedentes <arquivo>]
    uv run --no-project --quiet revisao.py invoca --agente <nome> --diff <arquivo>
        --bloco <arquivo> [--precedentes <arquivo>] [--modo auto|manual] [--modelo <modelo>]
    uv run --no-project --quiet revisao.py conta <relatorio>

`portao` sai com 0 quando todos os revisores revisaram sem finding, com 1 quando ha finding,
escrito em `.review-pending` ao lado dos ganchos, com 3 quando algum revisor ficou sem
veredito e com 4 quando foi pelo limite de uso do plano; sem `--revisor` ele roda os do perfil
instalado, e sem `--precedentes` usa os do perfil. `invoca` imprime o relatorio de um revisor, e
sai com 3 quando ele esta indisponivel. `conta` imprime quantos findings o relatorio traz.

A passada roda os revisores um por vez, sobre o mesmo indice. O veredito e a disjuncao: finding
de qualquer um retem o turno. Nao ha peso nem severidade — quem emite decide que vale reter.

Revisor indisponivel por rede, limite de uso, teto de tempo, binario ausente ou nome sem
definicao instalada nao e o agente falhando, e tambem nao e revisao: o commit nao sai sem o
veredito de todos os revisores do perfil, porque o laco commita sozinho e um aviso que ninguem
le e o mesmo que nao revisar. O motivo e dito por revisor; o limite de uso traz a reabertura,
para o laco esperar por ela. A calibracao e a afericao chamam o revisor por `invoca`, que e o
mesmo caminho do portao: mesmo prompt, mesmo binario, mesmos sinalizadores, mesmo teto de tempo
e a mesma classificacao de indisponibilidade.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import casca
import limite as limite_de_uso
import perfil as perfil_do_repositorio
import turno
from feature import FeatureNaoApontada, resolve
from perfil import REVISORES_PADRAO
from tarefas import ForaDoTemplate, le_fila

PENDENTE = ".review-pending"
# O evento de limite de uso do revisor que nao pode rodar por ele, para o laco esperar a
# reabertura antes de pedir a revisao de novo.
LIMITE_DE_USO = ".limite-de-uso"
# Onde o agente acha um subagente pelo nome, e onde o instalador poe os revisores.
DEFINICOES = Path(".claude") / "agents"
TETO_DE_TEMPO = 300
SAIDA_DO_TETO = 124
SAIDA_INDISPONIVEL = 3
SAIDA_LIMITE = 4
TAMANHO_DO_MOTIVO = 160

# O revisor abre cada achado com um titulo "Finding N:"; o nivel do titulo nao e parte do
# contrato. Um relatorio que aninhou o achado num nivel abaixo seria lido como silencio, e
# silencio e o veredito certo na maior parte dos turnos: o achado passaria sem ninguem ver.
FINDING = re.compile(r"^#{1,6} Finding \d+:", re.MULTILINE)

_MODO_MANUAL = """\
Modo: manual. Emita o relatorio COM a linha de supressao depois de cada finding (o leitor
e um humano decidindo o que vira precedente do repositorio). Revise o diff abaixo contra o
bloco da tarefa. Reporte apenas findings com confianca >= 0.8. Se nao houver, diga isso em
uma linha.

=== BLOCO DA TAREFA ==="""

_MODO_AUTO = """\
Modo: auto. Emita o relatorio SEM a linha de supressao (o leitor e o proximo turno do
agente, nao um humano). Revise o diff preparado abaixo contra o bloco da tarefa.
Reporte apenas findings com confianca >= 0.8. Se nao houver, diga isso em uma linha."""

_SEM_PRECEDENTES = (
    "(nenhum arquivo de precedentes declarado no perfil deste repositório)"
)

# O teto de tempo existe porque o portao inteiro tem teto de execucao e a revisao e o unico
# passo sem limite proprio: uma revisao presa consumiria o teto e derrubaria o portao antes do
# commit, em vez de degradar. Com o `timeout` do sistema o teto mata o proprio revisor; o teto
# do Python e o fundo, para a maquina que nao o tem.
#
# `RALPH_IN_REVIEW` marca a reentrancia: a invocacao aninhada carrega o mesmo gancho de `Stop`
# e reentraria no portao ao terminar, gerando outra revisao sem fundo.
#
# O modelo, quando vem, vale sobre o `model:` do arquivo do agente: e assim que o perfil troca o
# modelo do revisor sem reinstalar nada.
#
# A saida e o fluxo de eventos, e nao o texto do relatorio: e nele que o fim se declara erro ou
# nao, e que o limite de uso diz quando reabre. O relatorio e o texto do evento de fim.
_INVOCACAO = """\
modelo=()
[ -n "$3" ] && modelo=(--model "$3")
fluxo=(--output-format stream-json --verbose)
if command -v timeout >/dev/null 2>&1; then
  RALPH_IN_REVIEW=1 exec timeout "$2" claude --print --agent "$1" "${fluxo[@]}" ${modelo[@]+"${modelo[@]}"}
fi
RALPH_IN_REVIEW=1 exec claude --print --agent "$1" "${fluxo[@]}" ${modelo[@]+"${modelo[@]}"}
"""


@dataclass(frozen=True)
class Resposta:
    """O relatorio de um revisor, ou por que ele nao veio."""

    relatorio: str | None = None
    motivo: str = ""
    limite: limite_de_uso.Limite | None = None


def _eventos(saida: str) -> list[dict[str, object]]:
    lidos = []
    for linha in saida.splitlines():
        try:
            evento = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if isinstance(evento, dict):
            lidos.append(evento)
    return lidos


def _detalhe_do_fim(fim: dict[str, object]) -> str:
    partes = [
        str(fim[campo])
        for campo in ("api_error_status", "error", "terminal_reason", "result")
        if fim.get(campo) not in (None, "")
    ]
    return " ".join(partes).replace("\n", " ")[:TAMANHO_DO_MOTIVO]


def le_resposta(saida: str, codigo: int, teto: int = TETO_DE_TEMPO) -> Resposta:
    """A resposta do revisor, lida do fluxo de eventos que ele emitiu.

    O relatorio e o texto do evento de fim de uma sessao que terminou sem se declarar erro. O
    limite de uso estourado vale antes de tudo, porque e o unico motivo com hora para acabar.
    """
    limite = limite_de_uso.ultimo(saida)
    if limite is not None and limite.estourado:
        return Resposta(motivo="limite de uso do plano", limite=limite)
    fim = next(
        (e for e in reversed(_eventos(saida)) if e.get("type") == "result"), None
    )
    if (
        codigo == 0
        and fim is not None
        and fim.get("is_error") is not True
        and isinstance(fim.get("result"), str)
    ):
        return Resposta(relatorio=str(fim["result"]))
    if codigo == SAIDA_DO_TETO:
        return Resposta(motivo=f"passou do teto de {teto} s")
    if fim is not None:
        return Resposta(motivo=f"a sessao terminou com erro: {_detalhe_do_fim(fim)}")
    return Resposta(motivo=f"o binario saiu com {codigo} sem relatorio")


def _sem_quebras_finais(texto: str) -> str:
    return texto.rstrip("\n")


def monta_prompt(modo: str, bloco: str, precedentes: str | None, diff: str) -> str:
    """O corpo do prompt: o modo de saida e os tres insumos.

    A definicao do agente carrega os proprios eixos e exclusoes; aqui so se entregam os dados.
    Os precedentes viajam no prompt, e nao na definicao do agente, porque sao do repositorio:
    o mesmo sinalizador de build que um projeto desliga de proposito, o vizinho liga de
    proposito.
    """
    cabeca = (
        _MODO_MANUAL if modo == "manual" else _MODO_AUTO + "\n\n=== BLOCO DA TAREFA ==="
    )
    texto_precedentes = (
        _sem_quebras_finais(precedentes) if precedentes else _SEM_PRECEDENTES
    )
    return (
        f"{cabeca}\n{_sem_quebras_finais(bloco)}"
        f"\n\n=== PRECEDENTES DO REPOSITÓRIO ===\n{texto_precedentes}"
        f"\n\n=== DIFF PREPARADO ===\n{_sem_quebras_finais(diff)}"
    )


def consulta(
    agente: str,
    prompt: str,
    cwd: Path | None = None,
    modelo: str = "",
    teto: int = TETO_DE_TEMPO,
) -> Resposta:
    """Roda um revisor e devolve a resposta dele, com o motivo quando nao ha relatorio."""
    if not casca.existe("claude"):
        return Resposta(motivo="o binario `claude` nao esta no caminho de busca")
    resultado = casca.roda(
        _INVOCACAO,
        agente,
        str(teto),
        modelo,
        cwd=cwd,
        entrada=prompt,
        junta_erro=False,
        descarta_erro=True,
        tempo=teto + 10,
    )
    return le_resposta(resultado.saida, resultado.codigo, teto)


def invoca(
    agente: str, prompt: str, cwd: Path | None = None, modelo: str = ""
) -> str | None:
    """O relatorio do revisor, ou `None` quando ele esta indisponivel."""
    return consulta(agente, prompt, cwd, modelo).relatorio


def sem_definicao(raiz: Path, revisores: Sequence[str]) -> list[str]:
    """Os revisores do perfil que nao tem definicao instalada no repositorio.

    Nome errado no perfil nao e indisponibilidade de rede: o agente nunca acharia o revisor, e
    a mensagem tem de dizer que e o nome.
    """
    return [
        nome for nome in revisores if not (raiz / DEFINICOES / f"{nome}.md").is_file()
    ]


def conta_findings(relatorio: str) -> int:
    return len(FINDING.findall(relatorio))


class Desfecho(Enum):
    SEGUE = "segue"
    FINDING = "finding"
    INDISPONIVEL = "indisponivel"
    LIMITE = "limite"


@dataclass
class Veredito:
    revisaram: list[str] = field(default_factory=list)
    indisponiveis: dict[str, str] = field(default_factory=dict)
    relatos: list[str] = field(default_factory=list)
    tem_finding: bool = False
    limite: limite_de_uso.Limite | None = None

    @property
    def desfecho(self) -> Desfecho:
        """Finding de quem revisou vale primeiro: o agente tem o que corrigir de qualquer jeito.

        Sem finding, qualquer revisor sem veredito segura o commit — cobertura parcial inclusive,
        porque commitar so com o revisor de tarefa deixaria a seguranca sem olhar.
        """
        if self.tem_finding:
            return Desfecho.FINDING
        if self.limite is not None:
            return Desfecho.LIMITE
        if self.indisponiveis:
            return Desfecho.INDISPONIVEL
        return Desfecho.SEGUE

    @property
    def retem(self) -> bool:
        return self.desfecho is Desfecho.FINDING


def revisa(
    revisores: Sequence[str],
    prompt: str,
    cwd: Path | None = None,
    modelos: Mapping[str, str] | None = None,
) -> Veredito:
    """Um revisor de cada vez, sobre o mesmo prompt.

    Cada relatorio entra sob um titulo que nomeia quem falou: dois relatorios empilhados sem
    dono viram um texto que o proximo turno nao sabe atribuir. O titulo e de nivel dois, e nao
    "Finding", para nunca ser lido como achado.
    """
    veredito = Veredito()
    for revisor in revisores:
        resposta = consulta(revisor, prompt, cwd, (modelos or {}).get(revisor, ""))
        if resposta.relatorio is None:
            veredito.indisponiveis[revisor] = resposta.motivo
            veredito.limite = limite_de_uso.o_que_trava(
                [veredito.limite, resposta.limite]
            )
            continue
        veredito.revisaram.append(revisor)
        if conta_findings(resposta.relatorio):
            veredito.tem_finding = True
        veredito.relatos.append(f"## Revisor: {revisor}\n\n{resposta.relatorio}\n\n")
    return veredito


def _pendencia(tarefa: str, relatos: Sequence[str]) -> str:
    return (
        "# Pendencias de revisao — transitorio\n"
        "\n"
        f"Findings da revisao da tarefa {tarefa or 'atual'} que reprovaram o ultimo turno.\n"
        "Corrija-os; a tarefa permanece em-andamento ate a revisao passar. Se algum for\n"
        "falso positivo, rode a revisao em modo manual sobre este commit para obter a\n"
        "linha de supressao e cole-a no arquivo de precedentes do repositorio.\n"
        "\n"
        f"{''.join(relatos)}\n"
    )


def _diz(texto: str) -> None:
    print(f"review: {texto}", file=sys.stderr)


def anuncia(veredito: Veredito) -> None:
    """A linha do veredito nomeia quem o produziu, e quem ficou sem produzir, e por que.

    Sem isso, um perfil que declara revisores a menos — ou que erra um nome — sai identico a
    uma revisao completa.
    """
    for revisor, motivo in veredito.indisponiveis.items():
        _diz(f"indisponivel para {revisor} — {motivo}.")
    quem = " ".join(veredito.revisaram)
    desfecho = veredito.desfecho
    if desfecho is Desfecho.FINDING:
        # Um revisor fora nao apaga o que o outro achou.
        _diz(f"finding(s) registrados em .review-pending por {quem} — turno retido.")
    elif desfecho is Desfecho.LIMITE and veredito.limite is not None:
        janela = f" ({veredito.limite.tipo})" if veredito.limite.tipo else ""
        _diz(
            f"sem veredito pelo limite de uso do plano{janela}, que reabre às "
            f"{limite_de_uso.legivel(veredito.limite.reabre)} — o commit espera a reabertura."
        )
    elif desfecho is Desfecho.INDISPONIVEL:
        faltaram = " ".join(veredito.indisponiveis)
        _diz(
            f"sem veredito de {faltaram} — o commit espera a revisao de todos os revisores "
            "do perfil."
        )
    else:
        _diz(f"sem findings >= 0.8 ({quem}).")


def grava_o_limite(arquivo: Path, limite: limite_de_uso.Limite) -> None:
    """O limite vai no formato do evento que o declarou, que o laco ja sabe ler."""
    info: dict[str, object] = {"status": limite.status, "rateLimitType": limite.tipo}
    if limite.reabre is not None:
        info["resetsAt"] = limite.reabre
    evento = {"type": "rate_limit_event", "rate_limit_info": info}
    arquivo.write_text(json.dumps(evento) + "\n", encoding="utf-8", newline="\n")


def bloco_do_turno(raiz: Path, ganchos: Path) -> tuple[str, str]:
    """A tarefa do turno e o bloco dela no contexto da fase; vazios quando nao ha.

    Sem fila o revisor ainda avalia os outros eixos, e declara a lacuna no de escopo.
    """
    registrado = turno.le(ganchos / turno.NOME)
    if registrado is None or not registrado.tarefa:
        return "", ""
    try:
        fila = le_fila(resolve(raiz).tasks.read_text(encoding="utf-8"))
        return registrado.tarefa, fila.bloco(registrado.tarefa)
    except (FeatureNaoApontada, ForaDoTemplate, KeyError, OSError):
        return registrado.tarefa, ""


def diff_preparado(raiz: Path) -> str:
    resultado = subprocess.run(
        ["git", "-C", str(raiz), "diff", "--cached"],
        capture_output=True,
        check=False,
    )
    return resultado.stdout.decode("utf-8", errors="replace")


def portao(
    raiz: Path,
    ganchos: Path,
    revisores: Sequence[str],
    precedentes: Path | None,
    tarefa: str,
    bloco: str,
    modelos: Mapping[str, str] | None = None,
) -> Desfecho:
    """Revisa o indice preparado e devolve o desfecho da passada.

    Os marcadores sao sempre reescritos do zero: eles refletem a ultima rodada, e finding velho
    de uma tarefa ja resolvida mandaria o proximo turno corrigir o que nao existe mais.
    """
    pendente = ganchos / PENDENTE
    pendente.unlink(missing_ok=True)
    (ganchos / LIMITE_DE_USO).unlink(missing_ok=True)
    escolhidos = list(revisores or REVISORES_PADRAO)
    faltam = sem_definicao(raiz, escolhidos)
    if faltam:
        # Nenhum revisor roda: o commit nao sairia mesmo, e revisar pela metade so gastaria.
        veredito = Veredito(
            indisponiveis={
                nome: f"nenhuma definicao instalada em {(DEFINICOES / nome).as_posix()}.md; "
                "confira o nome em PERFIL_REVISORES"
                for nome in faltam
            }
        )
        anuncia(veredito)
        return veredito.desfecho
    texto_precedentes = None
    if precedentes is not None and precedentes.is_file():
        texto_precedentes = precedentes.read_text(encoding="utf-8", errors="replace")
    prompt = monta_prompt("auto", bloco, texto_precedentes, diff_preparado(raiz))
    veredito = revisa(escolhidos, prompt, cwd=raiz, modelos=modelos)
    if veredito.desfecho is Desfecho.FINDING:
        pendente.write_text(
            _pendencia(tarefa, veredito.relatos), encoding="utf-8", newline="\n"
        )
    if veredito.desfecho is Desfecho.LIMITE and veredito.limite is not None:
        grava_o_limite(ganchos / LIMITE_DE_USO, veredito.limite)
    anuncia(veredito)
    return veredito.desfecho


def _le(caminho: str | None) -> str:
    if not caminho:
        return ""
    arquivo = Path(caminho)
    return (
        arquivo.read_text(encoding="utf-8", errors="replace")
        if arquivo.is_file()
        else ""
    )


def main(argv: list[str]) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(newline="\n", encoding="utf-8")
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("comando", choices=("portao", "invoca", "conta"))
    parser.add_argument("relatorio", nargs="?")
    parser.add_argument("--raiz")
    parser.add_argument("--ganchos")
    parser.add_argument("--revisor", action="append", default=[])
    parser.add_argument("--precedentes")
    parser.add_argument("--agente")
    parser.add_argument("--modelo", default="")
    parser.add_argument("--diff")
    parser.add_argument("--bloco")
    parser.add_argument("--modo", choices=("auto", "manual"), default="auto")
    argumentos = parser.parse_args(argv)

    if argumentos.comando == "conta":
        print(conta_findings(_le(argumentos.relatorio)))
        return 0
    if argumentos.comando == "invoca":
        prompt = monta_prompt(
            argumentos.modo,
            _le(argumentos.bloco),
            _le(argumentos.precedentes) or None,
            _le(argumentos.diff),
        )
        relatorio = invoca(argumentos.agente, prompt, modelo=argumentos.modelo)
        if relatorio is None:
            return SAIDA_INDISPONIVEL
        sys.stdout.write(relatorio)
        return 0
    raiz = Path(argumentos.raiz)
    ganchos = Path(argumentos.ganchos)
    tarefa, bloco = bloco_do_turno(raiz, ganchos)
    instalado = _do_perfil(ganchos)
    precedentes = instalado.arquivo_de_precedentes()
    if argumentos.precedentes:
        precedentes = Path(argumentos.precedentes)
    desfecho = portao(
        raiz,
        ganchos,
        argumentos.revisor or instalado.revisores_da_passada(),
        precedentes,
        tarefa,
        bloco,
        instalado.modelos_dos_revisores(),
    )
    return {
        Desfecho.SEGUE: 0,
        Desfecho.FINDING: 1,
        Desfecho.INDISPONIVEL: SAIDA_INDISPONIVEL,
        Desfecho.LIMITE: SAIDA_LIMITE,
    }[desfecho]


def _do_perfil(ganchos: Path) -> perfil_do_repositorio.Perfil:
    """O perfil instalado; sem perfil, o vazio, que roda os revisores padrao sem precedentes."""
    try:
        return perfil_do_repositorio.exige(ganchos)
    except (perfil_do_repositorio.PerfilAusente, perfil_do_repositorio.PerfilInvalido):
        return perfil_do_repositorio.Perfil()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
