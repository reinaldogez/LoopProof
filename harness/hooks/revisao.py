"""Segunda passada de revisao: os revisores do perfil sobre o indice preparado.

Uso:
    uv run --no-project --quiet revisao.py portao --raiz <repo> --ganchos <dir>
        [--revisor <nome> ...] [--precedentes <arquivo>]
    uv run --no-project --quiet revisao.py invoca --agente <nome> --diff <arquivo>
        --bloco <arquivo> [--precedentes <arquivo>] [--modo auto|manual] [--modelo <modelo>]
    uv run --no-project --quiet revisao.py conta <relatorio>

`portao` sai com 0 quando o turno segue (revisao limpa, ou revisor indisponivel) e com 1
quando ha finding, escrito em `.review-pending` ao lado dos ganchos; sem `--revisor` ele roda os
do perfil instalado, e sem `--precedentes` usa os do perfil. `invoca` imprime o
relatorio de um revisor, e sai com 3 quando ele esta indisponivel. `conta` imprime quantos
findings o relatorio traz.

A passada roda os revisores um por vez, sobre o mesmo indice. O veredito e a disjuncao: finding
de qualquer um retem o turno. Nao ha peso nem severidade — quem emite decide que vale reter.

Revisor indisponivel por rede, limite de uso, teto de tempo ou binario ausente nao e o agente
falhando: nao e veredito, e o turno segue, com o motivo dito. A calibracao e a afericao chamam
o revisor por `invoca`, que e o mesmo caminho do portao: mesmo prompt, mesmo binario, mesmos
sinalizadores, mesmo teto de tempo e a mesma classificacao de indisponibilidade.
"""

from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import casca
import perfil as perfil_do_repositorio
import turno
from feature import FeatureNaoApontada, resolve
from perfil import REVISORES_PADRAO
from tarefas import ForaDoTemplate, le_fila

PENDENTE = ".review-pending"
TETO_DE_TEMPO = 300
SAIDA_INDISPONIVEL = 3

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
_INVOCACAO = """\
modelo=()
[ -n "$3" ] && modelo=(--model "$3")
if command -v timeout >/dev/null 2>&1; then
  RALPH_IN_REVIEW=1 exec timeout "$2" claude --print --agent "$1" ${modelo[@]+"${modelo[@]}"}
fi
RALPH_IN_REVIEW=1 exec claude --print --agent "$1" ${modelo[@]+"${modelo[@]}"}
"""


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


def invoca(
    agente: str, prompt: str, cwd: Path | None = None, modelo: str = ""
) -> str | None:
    """O relatorio do revisor, ou `None` quando ele esta indisponivel."""
    if not casca.existe("claude"):
        return None
    resultado = casca.roda(
        _INVOCACAO,
        agente,
        str(TETO_DE_TEMPO),
        modelo,
        cwd=cwd,
        entrada=prompt,
        junta_erro=False,
        descarta_erro=True,
        tempo=TETO_DE_TEMPO + 10,
    )
    return resultado.saida if resultado.ok else None


def conta_findings(relatorio: str) -> int:
    return len(FINDING.findall(relatorio))


@dataclass
class Veredito:
    revisaram: list[str] = field(default_factory=list)
    indisponiveis: list[str] = field(default_factory=list)
    relatos: list[str] = field(default_factory=list)
    tem_finding: bool = False

    @property
    def retem(self) -> bool:
        return bool(self.revisaram) and self.tem_finding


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
        relatorio = invoca(revisor, prompt, cwd, (modelos or {}).get(revisor, ""))
        if relatorio is None:
            veredito.indisponiveis.append(revisor)
            continue
        veredito.revisaram.append(revisor)
        if conta_findings(relatorio):
            veredito.tem_finding = True
        veredito.relatos.append(f"## Revisor: {revisor}\n\n{relatorio}\n\n")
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


def anuncia(veredito: Veredito) -> None:
    """A linha do veredito nomeia quem o produziu.

    Sem isso, um perfil que declara revisores a menos — ou que erra um nome, que cai em
    indisponibilidade — sai identico a uma revisao completa.
    """
    if not veredito.revisaram:
        print(
            "review: indisponivel (rede/rate-limit/binario) para "
            f"{' '.join(veredito.indisponiveis)} — liberando o turno sem veredito.",
            file=sys.stderr,
        )
        return
    # Um revisor fora nao apaga o que o outro achou, e tambem nao conta como eixo revisado.
    if veredito.indisponiveis:
        print(
            f"review: indisponivel para {' '.join(veredito.indisponiveis)} "
            "— cobertura parcial neste turno.",
            file=sys.stderr,
        )
    quem = " ".join(veredito.revisaram)
    if veredito.tem_finding:
        print(
            f"review: finding(s) registrados em .review-pending por {quem} — turno retido.",
            file=sys.stderr,
        )
    else:
        print(f"review: sem findings >= 0.8 ({quem}).", file=sys.stderr)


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
) -> bool:
    """Revisa o indice preparado; `True` quando o turno segue.

    O marcador e sempre reescrito do zero: ele reflete a ultima rodada, e finding velho de uma
    tarefa ja resolvida mandaria o proximo turno corrigir o que nao existe mais.
    """
    pendente = ganchos / PENDENTE
    pendente.unlink(missing_ok=True)
    texto_precedentes = None
    if precedentes is not None and precedentes.is_file():
        texto_precedentes = precedentes.read_text(encoding="utf-8", errors="replace")
    prompt = monta_prompt("auto", bloco, texto_precedentes, diff_preparado(raiz))
    veredito = revisa(revisores or REVISORES_PADRAO, prompt, cwd=raiz, modelos=modelos)
    if veredito.retem:
        pendente.write_text(
            _pendencia(tarefa, veredito.relatos), encoding="utf-8", newline="\n"
        )
    anuncia(veredito)
    return not veredito.retem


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
    segue = portao(
        raiz,
        ganchos,
        argumentos.revisor or instalado.revisores_da_passada(),
        precedentes,
        tarefa,
        bloco,
        instalado.modelos_dos_revisores(),
    )
    return 0 if segue else 1


def _do_perfil(ganchos: Path) -> perfil_do_repositorio.Perfil:
    """O perfil instalado; sem perfil, o vazio, que roda os revisores padrao sem precedentes."""
    try:
        return perfil_do_repositorio.exige(ganchos)
    except (perfil_do_repositorio.PerfilAusente, perfil_do_repositorio.PerfilInvalido):
        return perfil_do_repositorio.Perfil()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
