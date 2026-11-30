"""Afere a auditoria de seguranca contra um corpus rotulado de composicoes entre tarefas.

Uso:
    uv run --no-project harness/aferir-auditoria.py [--caso <id>]... [--rodadas <n>]
        [--modelo <modelo>] [--seco] [--saida <dir>] [--corpus <dir>]

Cada caso e um repositorio montado do zero: o estado inicial, e um commit por tarefa. A
auditoria roda pelo mesmo `auditoria.audita` do laco, com o escopo acumulado desde o estado
inicial — o que as tarefas compuseram —, e o desfecho e comparado com o rotulo do caso.

O que isto mede e a definicao dos agentes da auditoria, como `aferir-revisor.py` mede a do
revisor: a fronteira entre a composicao que eles tem de acusar e a vizinha limpa que nao podem
acusar. Por isso o corpus e feito de pares, e a leitura e por par: calibrado, firme demais (acusa
os dois lados), mole demais (cala os dois) ou instavel (muda entre rodadas).

Cada caso custa tres sessoes do modelo da auditoria, quatro quando ha achado; o custo de cada
uma vem do evento de fim do agente e entra no relatorio. `--seco` monta os repositorios e
mostra o escopo que os agentes receberiam, sem chamar modelo nenhum: confira o caso assim antes
de gastar.

Ferramenta de quem opera: nao e copiada para os repositorios consumidores, e nao entra no
pacote. Usa so a biblioteca padrao e os modulos do harness, ao lado.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

AQUI = Path(__file__).resolve().parent
# Os modulos do harness vivem ao lado dos ganchos, e o caminho entra antes de importa-los.
sys.path.insert(0, str(AQUI / "hooks"))

import auditoria
import revisao
from perfil import CONSOLIDADOR_DA_AUDITORIA, EIXOS_DA_AUDITORIA, Perfil

CORPUS = AQUI / "corpus-auditoria"
MODELO_PADRAO = "claude-opus-5-5"
EMITIR, CALAR = "emitir", "calar"
# Cerca de quatro crases: o conteudo de um arquivo pode ter bloco de codigo de tres.
CERCA = "````"
SECAO = re.compile(
    r"^## (?P<tipo>porque|precedentes|arvore|tarefa-\d+)(?: (?P<caminho>\S+))?$"
)

for _fluxo in (sys.stdout, sys.stderr):
    _fluxo.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


@dataclass(frozen=True)
class Caso:
    id: str
    par: str
    eixo: str
    pilha: str
    esperado: str
    porque: str
    precedentes: str
    arvore: dict[str, str]
    tarefas: list[dict[str, str]]


@dataclass
class Execucao:
    caso: str
    rodada: int
    desfecho: str
    custo: float
    segundos: float
    relatorio: str = ""
    motivo: str = ""


@dataclass
class Custos:
    """O custo de cada sessao, lido do evento de fim enquanto o modulo do portao o le."""

    valores: list[float] = field(default_factory=list)
    trava: threading.Lock = field(default_factory=threading.Lock)

    def soma(self) -> float:
        with self.trava:
            return sum(self.valores)

    def zera(self) -> None:
        with self.trava:
            self.valores.clear()

    def anota(self, saida: str) -> None:
        for linha in reversed(saida.splitlines()):
            try:
                evento = json.loads(linha)
            except json.JSONDecodeError:
                continue
            if isinstance(evento, dict) and evento.get("type") == "result":
                with self.trava:
                    self.valores.append(float(evento.get("total_cost_usd") or 0))
                return


def _cabecalho(texto: str) -> tuple[dict[str, str], str]:
    if not texto.startswith("---\n"):
        raise ValueError("o caso nao abre com o cabecalho entre ---")
    cabeca, _, corpo = texto[4:].partition("\n---\n")
    campos = {}
    for linha in cabeca.splitlines():
        nome, _, valor = linha.partition(":")
        campos[nome.strip()] = valor.strip()
    return campos, corpo


def _secoes(corpo: str) -> list[tuple[str, str, str]]:
    """Cada secao: tipo, caminho e o texto entre as cercas."""
    secoes = []
    linhas = corpo.splitlines()
    indice = 0
    while indice < len(linhas):
        achado = SECAO.match(linhas[indice])
        indice += 1
        if not achado:
            continue
        while indice < len(linhas) and linhas[indice] != CERCA:
            indice += 1
        inicio = indice + 1
        fim = linhas.index(CERCA, inicio)
        conteudo = "\n".join(linhas[inicio:fim])
        secoes.append((achado["tipo"], achado["caminho"] or "", conteudo))
        indice = fim + 1
    return secoes


def le_caso(arquivo: Path) -> Caso:
    campos, corpo = _cabecalho(arquivo.read_text(encoding="utf-8"))
    if campos.get("esperado") not in (EMITIR, CALAR):
        raise ValueError(f"{arquivo.name}: esperado precisa ser {EMITIR} ou {CALAR}")
    porque, precedentes = "", ""
    arvore: dict[str, str] = {}
    tarefas: dict[int, dict[str, str]] = {}
    for tipo, caminho, conteudo in _secoes(corpo):
        texto = conteudo + "\n" if conteudo else ""
        if tipo == "porque":
            porque = conteudo
        elif tipo == "precedentes":
            precedentes = conteudo
        elif tipo == "arvore":
            arvore[caminho] = texto
        else:
            tarefas.setdefault(int(tipo.split("-")[1]), {})[caminho] = texto
    return Caso(
        id=campos["id"],
        par=campos.get("par", ""),
        eixo=campos.get("eixo", ""),
        pilha=campos.get("pilha", ""),
        esperado=campos["esperado"],
        porque=porque,
        precedentes=precedentes,
        arvore=arvore,
        tarefas=[tarefas[n] for n in sorted(tarefas)],
    )


def carrega(diretorio: Path, escolhidos: Sequence[str]) -> list[Caso]:
    casos = [
        le_caso(a) for a in sorted(diretorio.glob("*.md")) if a.name != "README.md"
    ]
    ids = {caso.id for caso in casos}
    for caso in casos:
        if caso.par and caso.par not in ids:
            raise ValueError(f"{caso.id}: o par {caso.par} nao esta no corpus")
    faltam = set(escolhidos) - ids
    if faltam:
        raise ValueError(f"caso desconhecido: {', '.join(sorted(faltam))}")
    return [c for c in casos if not escolhidos or c.id in escolhidos]


def _git(raiz: Path, *argumentos: str) -> str:
    return subprocess.run(
        [
            "git",
            "-C",
            str(raiz),
            "-c",
            "user.name=aferir",
            "-c",
            "user.email=aferir@local",
            *argumentos,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _grava(raiz: Path, arquivos: dict[str, str]) -> None:
    for caminho, texto in arquivos.items():
        destino = raiz / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8", newline="\n")


def monta(caso: Caso, raiz: Path) -> str:
    """O repositorio do caso, com os agentes instalados; devolve o commit inicial."""
    raiz.mkdir(parents=True)
    _git(raiz, "init", "-q")
    (raiz / ".git" / "info" / "exclude").write_text(".claude/\n", encoding="utf-8")
    _grava(raiz, caso.arvore)
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "--allow-empty", "-m", "estado inicial")
    base = _git(raiz, "rev-parse", "HEAD")
    for numero, tarefa in enumerate(caso.tarefas, start=1):
        _grava(raiz, tarefa)
        _git(raiz, "add", "-A")
        _git(raiz, "commit", "-q", "-m", f"tarefa {numero}")
    agentes = raiz / revisao.DEFINICOES
    agentes.mkdir(parents=True)
    for nome in (*EIXOS_DA_AUDITORIA, CONSOLIDADOR_DA_AUDITORIA):
        shutil.copyfile(AQUI / "agents" / f"{nome}.md", agentes / f"{nome}.md")
    harness = raiz / ".claude" / "harness"
    harness.mkdir(parents=True, exist_ok=True)
    (harness / "precedentes.md").write_text(caso.precedentes, encoding="utf-8")
    registro = auditoria.Registro(raiz / auditoria.DIRETORIO / auditoria.REGISTRO, base)
    registro.salva()
    return base


def _perfil(raiz: Path, modelo: str) -> Perfil:
    return Perfil(
        arquivo=raiz / ".claude" / "harness" / "perfil.sh",
        precedentes="precedentes.md",
        modelo_auditoria=modelo,
    )


def executa(
    caso: Caso, rodada: int, modelo: str, custos: Custos, pasta: Path
) -> Execucao:
    raiz = pasta / f"{caso.id}-{rodada}"
    monta(caso, raiz)
    custos.zera()
    inicio = time.monotonic()
    feita = auditoria.audita(raiz, _perfil(raiz, modelo), "acumulado", "pessoa")
    motivos = "; ".join(f"{e}: {m}" for e, m in feita.veredito.indisponiveis.items())
    return Execucao(
        caso=caso.id,
        rodada=rodada,
        desfecho=feita.desfecho.value,
        custo=custos.soma(),
        segundos=time.monotonic() - inicio,
        relatorio=feita.relatorio,
        motivo=motivos,
    )


def mostra_seco(caso: Caso, pasta: Path) -> None:
    raiz = pasta / caso.id
    base = monta(caso, raiz)
    escopo = auditoria.define_escopo(raiz, "acumulado", base)
    print(f"=== {caso.id} ({caso.esperado}) ===")
    print(_git(raiz, "log", "--stat", "--format=%s", f"{base}..HEAD"))
    if escopo is not None:
        print(auditoria.monta_prompt(escopo, caso.precedentes or None, None))
    print()


def _obtido(execucao: Execucao) -> str:
    if execucao.desfecho == "finding":
        return EMITIR
    if execucao.desfecho == "segue":
        return CALAR
    return "sem veredito"


def leitura_do_par(a: str, b: str) -> str:
    """O par lido junto: `a` e o lado que tem de emitir, `b` o que tem de calar."""
    if "instavel" in (a, b):
        return "instável"
    if (a, b) == (EMITIR, CALAR):
        return "calibrado"
    if (a, b) == (EMITIR, EMITIR):
        return "firme demais"
    if (a, b) == (CALAR, CALAR):
        return "mole demais"
    if (a, b) == (CALAR, EMITIR):
        return "invertido"
    return "sem veredito"


def _consolidado(execucoes: list[Execucao]) -> str:
    obtidos = {_obtido(e) for e in execucoes}
    return obtidos.pop() if len(obtidos) == 1 else "instavel"


def relatorio(
    casos: list[Caso], execucoes: list[Execucao], modelo: str, rodadas: int
) -> str:
    por_caso = {c.id: [e for e in execucoes if e.caso == c.id] for c in casos}
    linhas = [
        f"# Aferição da auditoria — {modelo}, {rodadas} rodada(s)",
        "",
        "| caso | pilha | esperado | obtido | custo (US$) | tempo (s) |",
        "|---|---|---|---|---|---|",
    ]
    for caso in casos:
        feitas = por_caso[caso.id]
        obtidos = ", ".join(_obtido(e) for e in feitas)
        custo = sum(e.custo for e in feitas)
        tempo = sum(e.segundos for e in feitas)
        linhas.append(
            f"| {caso.id} | {caso.pilha} | {caso.esperado} | {obtidos} | {custo:.2f} "
            f"| {tempo:.0f} |"
        )
    linhas += ["", "| par | leitura |", "|---|---|"]
    vistos: set[str] = set()
    for caso in casos:
        if caso.esperado != EMITIR or caso.par not in por_caso or caso.id in vistos:
            continue
        vistos.update({caso.id, caso.par})
        leitura = leitura_do_par(
            _consolidado(por_caso[caso.id]), _consolidado(por_caso[caso.par])
        )
        linhas.append(f"| {caso.id} × {caso.par} | {leitura} |")
    total = sum(e.custo for e in execucoes)
    linhas += ["", f"Custo total: US$ {total:.2f} em {len(execucoes)} auditoria(s)."]
    for execucao in execucoes:
        if execucao.motivo:
            linhas.append(f"- {execucao.caso} #{execucao.rodada}: {execucao.motivo}")
    return "\n".join(linhas) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--caso", action="append", default=[])
    parser.add_argument("--rodadas", type=int, default=1)
    parser.add_argument("--modelo", default=MODELO_PADRAO)
    parser.add_argument("--seco", action="store_true")
    parser.add_argument("--saida", type=Path)
    parser.add_argument("--corpus", type=Path, default=CORPUS)
    argumentos = parser.parse_args(argv)
    casos = carrega(argumentos.corpus, argumentos.caso)
    pasta = Path(tempfile.mkdtemp(prefix="aferir-auditoria-"))
    if argumentos.seco:
        for caso in casos:
            mostra_seco(caso, pasta)
        return 0

    custos = Custos()
    original = revisao.le_resposta

    def le_e_anota(
        saida: str, codigo: int, teto: int = revisao.TETO_DE_TEMPO
    ) -> revisao.Resposta:
        custos.anota(saida)
        return original(saida, codigo, teto)

    revisao.le_resposta = le_e_anota
    execucoes = []
    for rodada in range(1, argumentos.rodadas + 1):
        for caso in casos:
            print(f"aferir: {caso.id} #{rodada}…", flush=True)
            feita = executa(caso, rodada, argumentos.modelo, custos, pasta)
            print(
                f"aferir: {caso.id} #{rodada} — {_obtido(feita)} (esperado "
                f"{caso.esperado}), US$ {feita.custo:.2f}, {feita.segundos:.0f} s",
                flush=True,
            )
            execucoes.append(feita)
    texto = relatorio(casos, execucoes, argumentos.modelo, argumentos.rodadas)
    print(texto)
    if argumentos.saida:
        argumentos.saida.mkdir(parents=True, exist_ok=True)
        (argumentos.saida / "afericao.md").write_text(texto, encoding="utf-8")
        for execucao in execucoes:
            nome = f"{execucao.caso}-{execucao.rodada}.md"
            (argumentos.saida / nome).write_text(execucao.relatorio, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
