"""Auditoria de seguranca: os tres eixos sobre o que varias tarefas compuseram.

Uso:
    uv run --no-project --quiet auditoria.py roda --raiz <repo>
        [--escopo acumulado|repositorio] [--quem laco|pessoa]
    uv run --no-project --quiet auditoria.py laco --raiz <repo>
        --momento inicio|commit|fim-da-fila [--tarefa <id>]

Sem `--escopo`, vale o `PERFIL_AUDITORIA_ESCOPO` do perfil instalado. `laco` decide pelo perfil
se e hora de auditar — `PERFIL_AUDITORIA` — e sai com 0 quando o laco segue, inclusive com
achado e `PERFIL_AUDITORIA_ACHADO=segue`.

Sai com 0 quando os tres eixos auditaram sem finding, ou quando nada mudou desde a ultima
auditoria; com 1 quando ha finding, com o relatorio em `.claude/harness/auditoria/`; com 3
quando algum eixo ficou sem veredito; com 4 quando foi pelo limite de uso do plano, com o evento
em `.claude/harness/auditoria/.limite-de-uso` para quem quiser esperar a reabertura.

O revisor do portao le o diff de uma tarefa. Duas tarefas inocentes isoladas podem compor uma
falha — uma abre a entrada, a outra chega ao ponto sensivel — que so a leitura do conjunto ve.
Os tres eixos sao agentes chamados pelo mesmo caminho do portao (`revisao.consulta`), um por
lente, ao mesmo tempo; o consolidador junta os relatorios, e so e chamado quando ha o que
juntar. A orquestracao e codigo, e nao uma sessao que despacha subagentes, para que um eixo que
nao respondeu fique visivel como tal, e nunca vire "nada a sinalizar".

O escopo acumulado parte do commit da ultima auditoria completa e limpa. A base so avanca
quando os tres eixos auditaram sem finding: achado que ninguem resolveu volta no relatorio
seguinte, em vez de sumir porque a base passou por cima dele. Sem base, ou com uma base que nao
e ancestral do commit atual, o escopo e o repositorio inteiro, e o relatorio diz por que.

Sem `gitleaks`, quem le decide a postura: para o laco, que segue sozinho, a auditoria fica sem
veredito; para uma pessoa diante do resultado, o eixo de segredos roda so com o julgamento do
modelo, e o relatorio diz isso no topo.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import casca
import limite as limite_de_uso
import perfil as perfil_do_repositorio
import revisao
import segredo
from feature import FeatureNaoApontada, resolve
from perfil import (
    CONSOLIDADOR_DA_AUDITORIA,
    EIXOS_DA_AUDITORIA,
    ESCOPOS_DA_AUDITORIA,
)
from revisao import Desfecho, Veredito
from tarefas import ForaDoTemplate, le_fila

DIRETORIO = Path(".claude") / "harness" / "auditoria"
REGISTRO = "registro.json"
LIMITE_DE_USO = ".limite-de-uso"
RESULTADO_DO_GITLEAKS = "gitleaks.json"
QUEM_LE = ("laco", "pessoa")
EIXO_DE_SEGREDOS = "audit-secrets-iac"
# Um eixo segue o dado por varios modulos; o teto do revisor, feito para o diff de uma tarefa,
# cortaria a auditoria no meio.
TETO_DO_EIXO = 1800
TETO_DO_CONSOLIDADOR = 600
# Acima disto o texto vai cortado, com o comando que traz o resto: os agentes tem `git diff`.
TETO_DO_TEXTO = 200_000
SEM_GITLEAKS = "__AUSENTE__"
COM_VEREDITO = (Desfecho.SEGUE, Desfecho.FINDING)
MOMENTOS_DO_LACO = ("inicio", "commit", "fim-da-fila")
SAIDA_INDISPONIVEL = revisao.SAIDA_INDISPONIVEL
SAIDA_LIMITE = revisao.SAIDA_LIMITE

_PEDIDO = """\
Audite pelo seu eixo, no escopo abaixo. Reporte apenas findings com confianca >= 0.8. Se nao
houver, diga isso em uma linha."""

_PEDIDO_DE_CONSOLIDACAO = """\
Consolide num relatorio unico os relatorios dos eixos abaixo."""

_SEM_PRECEDENTES = (
    "(nenhum arquivo de precedentes declarado no perfil deste repositório)"
)


@dataclass(frozen=True)
class Escopo:
    """O que os eixos leem: o repositorio inteiro, ou o que mudou desde a base."""

    modo: str
    cabeca: str
    base: str = ""
    arquivos: tuple[str, ...] = ()
    diff: str = ""
    aviso: str = ""

    @property
    def vazio(self) -> bool:
        return self.modo == "acumulado" and not self.arquivos

    def descricao(self) -> str:
        if self.modo == "repositorio":
            return "repositorio inteiro"
        return f"acumulado desde {self.base[:12]}"


@dataclass(frozen=True)
class Segredos:
    """O que o `gitleaks` achou, ou o marcador de que ele nao rodou, e por que."""

    resultado: str
    aviso: str = ""
    falhou: bool = False


@dataclass
class Registro:
    """A base do proximo escopo acumulado, o que aconteceu na ultima auditoria, e o que o laco
    deve a ela: uma auditoria devida que ficou sem veredito, e as tarefas desde a ultima."""

    arquivo: Path
    base: str = ""
    ultima: dict[str, str] = field(default_factory=dict)
    pendente: bool = False
    tarefas: int = 0

    @classmethod
    def le(cls, arquivo: Path) -> Registro:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls(arquivo)
        if not isinstance(dados, dict):
            return cls(arquivo)
        ultima = dados.get("ultima")
        tarefas = dados.get("tarefas", 0)
        return cls(
            arquivo,
            str(dados.get("base", "")),
            dict(ultima) if isinstance(ultima, dict) else {},
            dados.get("pendente") is True,
            tarefas if isinstance(tarefas, int) else 0,
        )

    def salva(self) -> None:
        """Por arquivo temporario e troca: processo morto no meio nao deixa JSON pela metade."""
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        conteudo = {
            "base": self.base,
            "ultima": self.ultima,
            "pendente": self.pendente,
            "tarefas": self.tarefas,
        }
        texto = json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n"
        descritor, temporario = tempfile.mkstemp(dir=self.arquivo.parent, suffix=".tmp")
        with os.fdopen(descritor, "w", encoding="utf-8", newline="\n") as saida:
            saida.write(texto)
        Path(temporario).replace(self.arquivo)


@dataclass
class Auditoria:
    escopo: Escopo | None
    veredito: Veredito = field(default_factory=Veredito)
    avisos: list[str] = field(default_factory=list)
    relatorio: str = ""
    arquivo: Path | None = None

    @property
    def nada_a_auditar(self) -> bool:
        return self.escopo is None or self.escopo.vazio

    @property
    def desfecho(self) -> Desfecho:
        return self.veredito.desfecho


def _git(raiz: Path, *argumentos: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _cortado(texto: str, resto: str) -> str:
    if len(texto) <= TETO_DO_TEXTO:
        return texto
    return f"{texto[:TETO_DO_TEXTO]}\n[... cortado em {TETO_DO_TEXTO} caracteres; o resto: {resto}]\n"


def define_escopo(raiz: Path, pedido: str, base: str) -> Escopo | None:
    """O escopo da auditoria; `None` quando o repositorio ainda nao tem commit."""
    resultado = _git(raiz, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if resultado.returncode != 0:
        return None
    cabeca = resultado.stdout.strip()
    if pedido == "repositorio":
        return Escopo("repositorio", cabeca)
    if not base:
        return Escopo(
            "repositorio",
            cabeca,
            aviso="primeira auditoria deste repositorio: sem base registrada, o escopo e o "
            "repositorio inteiro.",
        )
    if _git(raiz, "merge-base", "--is-ancestor", base, cabeca).returncode != 0:
        return Escopo(
            "repositorio",
            cabeca,
            aviso=f"a base registrada {base[:12]} nao e ancestral do commit atual (historico "
            "reescrito ou outra branch): o escopo e o repositorio inteiro.",
        )
    intervalo = f"{base}..{cabeca}"
    arquivos = tuple(_git(raiz, "diff", "--name-only", intervalo).stdout.splitlines())
    diff = _cortado(
        _git(raiz, "diff", intervalo).stdout, f"git diff {intervalo} -- <arquivo>"
    )
    return Escopo("acumulado", cabeca, base, arquivos, diff)


def varre_segredos(raiz: Path, escopo: Escopo, ligado: bool, destino: Path) -> Segredos:
    """O `gitleaks` sobre o historico do escopo, com o valor do segredo trocado por REDACTED.

    O historico, e nao a arvore: segredo que um commit acrescentou e outro apagou continua
    exposto em quem clonou. `--redact` porque o resultado entra no contexto do agente e no
    relatorio, que o time le e passa adiante.
    """
    if not ligado:
        return Segredos(
            SEM_GITLEAKS,
            aviso="gitleaks desligado no perfil (PERFIL_GITLEAKS=0): o eixo de segredos rodou "
            "so com o julgamento do modelo.",
        )
    executavel = segredo.binario(raiz)
    if executavel is None:
        return Segredos(
            SEM_GITLEAKS,
            aviso="gitleaks nao encontrado na instalacao nem no caminho de busca: o eixo de "
            "segredos rodou so com o julgamento do modelo, e a chave longa de alta entropia "
            "pode ter escapado.",
            falhou=True,
        )
    destino.unlink(missing_ok=True)
    intervalo = f"{escopo.base}..{escopo.cabeca}" if escopo.modo == "acumulado" else ""
    resultado = casca.roda(
        '"$1" git . --redact --report-format json --report-path "$2" '
        '${3:+"--log-opts=$3"}',
        executavel,
        destino.as_posix(),
        intervalo,
        cwd=raiz,
    )
    # 0 e limpo e 1 e achado. Qualquer outro status e a ferramenta falhando.
    if resultado.codigo not in (0, 1):
        return Segredos(
            SEM_GITLEAKS,
            aviso=f"gitleaks falhou (status {resultado.codigo}): o eixo de segredos rodou so "
            "com o julgamento do modelo.",
            falhou=True,
        )
    achados = destino.read_text(encoding="utf-8") if destino.is_file() else "[]"
    return Segredos(_cortado(achados, destino.as_posix()).strip() or "[]")


def _texto_do_escopo(escopo: Escopo) -> str:
    if escopo.modo == "repositorio":
        return f"repositorio\nCommit auditado: {escopo.cabeca}"
    arquivos = "\n".join(f"- {arquivo}" for arquivo in escopo.arquivos)
    return (
        f"acumulado\nCommit base (ultima auditoria): {escopo.base}\n"
        f"Commit auditado: {escopo.cabeca}\n"
        f"Arquivos alterados desde a base:\n{arquivos}"
        f"\n\n=== DIFF DESDE A BASE ===\n{escopo.diff.rstrip()}"
    )


def monta_prompt(escopo: Escopo, precedentes: str | None, gitleaks: str | None) -> str:
    """O prompt de um eixo: o pedido e os insumos; o metodo esta na definicao do agente."""
    partes = [
        _PEDIDO,
        f"=== ESCOPO DA AUDITORIA ===\n{_texto_do_escopo(escopo)}",
        "=== PRECEDENTES DO REPOSITÓRIO ===\n"
        + ((precedentes or "").rstrip() or _SEM_PRECEDENTES),
    ]
    if gitleaks is not None:
        partes.append(f"=== RESULTADO GITLEAKS ===\n{gitleaks}")
    return "\n\n".join(partes)


def _cabecalho(escopo: Escopo, avisos: list[str]) -> str:
    linhas = [f"# Auditoria de segurança — escopo {escopo.descricao()}", ""]
    linhas += [f"⚠ {aviso}" for aviso in avisos]
    return "\n".join(linhas).rstrip() + "\n\n"


def consolida(
    raiz: Path, escopo: Escopo, avisos: list[str], veredito: Veredito, modelo: str
) -> str:
    """O relatorio unico; sem consolidador, os relatorios dos eixos como vieram.

    Nenhum finding de eixo pode sumir aqui: consolidacao que volta sem finding nenhum, ou que
    nao volta, da lugar aos relatorios crus, com o motivo.
    """
    prompt = (
        f"{_PEDIDO_DE_CONSOLIDACAO}\n\n=== ESCOPO DA AUDITORIA ===\n{escopo.descricao()}"
        f"\n\n=== AVISOS DO ORQUESTRADOR ===\n{chr(10).join(avisos) or '(nenhum)'}"
        f"\n\n=== RELATÓRIO DE CADA EIXO ===\n{''.join(veredito.relatos)}"
    )
    _diz("ha achado: o consolidador junta os relatorios num so.")
    resposta = revisao.consulta(
        CONSOLIDADOR_DA_AUDITORIA, prompt, raiz, modelo, TETO_DO_CONSOLIDADOR
    )
    if resposta.relatorio and revisao.conta_findings(resposta.relatorio):
        return resposta.relatorio.rstrip() + "\n"
    motivo = resposta.motivo or "o relatorio consolidado veio sem finding"
    return (
        _cabecalho(escopo, avisos)
        + f"Consolidacao indisponivel ({motivo}); seguem os relatorios dos eixos como vieram."
        + f"\n\n{''.join(veredito.relatos)}"
    )


def _audita_os_eixos(
    raiz: Path, prompts: Mapping[str, str], modelos: Mapping[str, str]
) -> Veredito:
    """Os tres eixos ao mesmo tempo: cada um e uma sessao propria, e nenhum depende do outro.

    Cada eixo diz quando termina: uma auditoria leva minutos, e quem espera na janela precisa
    ver que ela anda.
    """

    def consulta(eixo: str) -> revisao.Resposta:
        return revisao.consulta(
            eixo, prompts[eixo], raiz, modelos.get(eixo, ""), TETO_DO_EIXO
        )

    _diz("os tres eixos comecaram a ler, cada um numa sessao propria.")
    inicio = time.monotonic()
    respostas: dict[str, revisao.Resposta] = {}
    with ThreadPoolExecutor(max_workers=len(EIXOS_DA_AUDITORIA)) as grupo:
        futuros = {grupo.submit(consulta, eixo): eixo for eixo in EIXOS_DA_AUDITORIA}
        for futuro in as_completed(futuros):
            eixo = futuros[futuro]
            resposta = respostas[eixo] = futuro.result()
            segundos = int(time.monotonic() - inicio)
            if resposta.relatorio is None:
                _diz(
                    f"{eixo} terminou em {segundos} s — sem veredito: {resposta.motivo}."
                )
            else:
                achados = revisao.conta_findings(resposta.relatorio)
                resumo = f"{achados} finding(s)" if achados else "nada a sinalizar"
                _diz(f"{eixo} terminou em {segundos} s — {resumo}.")
    veredito = Veredito()
    for eixo in EIXOS_DA_AUDITORIA:
        resposta = respostas[eixo]
        if resposta.relatorio is None:
            veredito.indisponiveis[eixo] = resposta.motivo
            veredito.limite = limite_de_uso.o_que_trava(
                [veredito.limite, resposta.limite]
            )
            continue
        veredito.revisaram.append(eixo)
        if revisao.conta_findings(resposta.relatorio):
            veredito.tem_finding = True
        veredito.relatos.append(f"## Eixo: {eixo}\n\n{resposta.relatorio}\n\n")
    return veredito


def _sem_definicao(raiz: Path) -> Veredito | None:
    faltam = revisao.sem_definicao(
        raiz, (*EIXOS_DA_AUDITORIA, CONSOLIDADOR_DA_AUDITORIA)
    )
    if not faltam:
        return None
    return Veredito(
        indisponiveis={
            nome: f"nenhuma definicao instalada em {(revisao.DEFINICOES / nome).as_posix()}.md"
            "; reinstale o harness"
            for nome in faltam
        }
    )


def _precedentes(perfil: perfil_do_repositorio.Perfil) -> str | None:
    arquivo = perfil.arquivo_de_precedentes()
    if arquivo is None:
        return None
    return arquivo.read_text(encoding="utf-8", errors="replace")


def audita(
    raiz: Path,
    perfil: perfil_do_repositorio.Perfil,
    pedido: str = "acumulado",
    quem: str = "laco",
    agora: datetime | None = None,
) -> Auditoria:
    """Roda a auditoria, grava o relatorio e o registro, e devolve o que aconteceu."""
    diretorio = raiz / DIRETORIO
    diretorio.mkdir(parents=True, exist_ok=True)
    (diretorio / LIMITE_DE_USO).unlink(missing_ok=True)
    registro = Registro.le(diretorio / REGISTRO)
    escopo = define_escopo(raiz, pedido, registro.base)
    if escopo is None or escopo.vazio:
        return Auditoria(escopo)
    auditoria = Auditoria(escopo, avisos=[escopo.aviso] if escopo.aviso else [])
    sem_definicao = _sem_definicao(raiz)
    if sem_definicao is not None:
        auditoria.veredito = sem_definicao
        return _registra(raiz, auditoria, registro, agora)

    segredos = varre_segredos(
        raiz, escopo, perfil.gitleaks, diretorio / RESULTADO_DO_GITLEAKS
    )
    if segredos.falhou and quem == "laco":
        auditoria.veredito = Veredito(indisponiveis={"gitleaks": segredos.aviso})
        return _registra(raiz, auditoria, registro, agora)
    if segredos.aviso:
        auditoria.avisos.append(segredos.aviso)

    precedentes = _precedentes(perfil)
    prompts = {
        eixo: monta_prompt(
            escopo,
            precedentes,
            segredos.resultado if eixo == EIXO_DE_SEGREDOS else None,
        )
        for eixo in EIXOS_DA_AUDITORIA
    }
    modelos = perfil.modelos_da_auditoria()
    auditoria.veredito = _audita_os_eixos(raiz, prompts, modelos)
    for eixo, motivo in auditoria.veredito.indisponiveis.items():
        auditoria.avisos.append(f"sem veredito de {eixo}: {motivo}")

    if auditoria.desfecho is Desfecho.FINDING:
        auditoria.relatorio = consolida(
            raiz,
            escopo,
            auditoria.avisos,
            auditoria.veredito,
            modelos.get(CONSOLIDADOR_DA_AUDITORIA, ""),
        ) + rodape(raiz)
    elif auditoria.desfecho is Desfecho.SEGUE:
        auditoria.relatorio = (
            _cabecalho(escopo, auditoria.avisos)
            + "Auditoria completa — nada a sinalizar ≥0.8 nos três eixos.\n"
        )
    return _registra(raiz, auditoria, registro, agora)


def onde_ficam_as_excecoes(raiz: Path) -> str:
    """O arquivo de precedentes que vale, e nao a copia instalada, que a reinstalacao reescreve."""
    for pasta, como in (
        (Path(".loopproof"), "versionado; o time revisa no pull request"),
        (Path(".claude") / "harness" / "perfil-local", "so nesta maquina"),
    ):
        if (raiz / pasta).is_dir():
            return f"{(pasta / 'precedentes.md').as_posix()} ({como})"
    return "o que o perfil declara em PERFIL_PRECEDENTES"


def rodape(raiz: Path) -> str:
    """O que o time precisa saber de todo relatorio com achado, escrito pelo codigo."""
    return (
        "\n---\n\n"
        "**Este achado volta em toda auditoria até ser corrigido.** A auditoria seguinte parte "
        "do mesmo ponto desta, e não do commit atual: só uma auditoria limpa move o ponto de "
        "partida.\n\n"
        "Se algum achado for decisão consciente do time, e não defeito, registre a exceção no "
        f"arquivo de precedentes ({onde_ficam_as_excecoes(raiz)}) — pela aba Instalação da janela (precedentes.md, "
        "depois Atualizar) ou no próprio arquivo. Um item por decisão, no formato "
        "`- **o caso** — a razão`, com o caso específico (o arquivo, o recurso, a porta): o "
        "item dispensa só o que descreve. O revisor do portão lê o mesmo arquivo.\n"
    )


def _registra(
    raiz: Path, auditoria: Auditoria, registro: Registro, agora: datetime | None
) -> Auditoria:
    """Grava o relatorio, o evento de limite e o registro; a base so avanca quando limpa."""
    escopo = auditoria.escopo
    if escopo is None:
        return auditoria
    instante = agora or datetime.now()
    diretorio = registro.arquivo.parent
    if auditoria.relatorio:
        auditoria.arquivo = diretorio / f"{instante.strftime('%Y%m%d-%H%M%S')}.md"
        auditoria.arquivo.write_text(
            auditoria.relatorio, encoding="utf-8", newline="\n"
        )
    limite = auditoria.veredito.limite
    if auditoria.desfecho is Desfecho.LIMITE and limite is not None:
        revisao.grava_o_limite(diretorio / LIMITE_DE_USO, limite)
    registro.ultima = {
        "commit": escopo.cabeca,
        "quando": instante.isoformat(timespec="seconds"),
        "escopo": escopo.descricao(),
        "desfecho": auditoria.desfecho.value,
        "relatorio": auditoria.arquivo.relative_to(raiz).as_posix()
        if auditoria.arquivo
        else "",
    }
    if auditoria.desfecho is Desfecho.SEGUE:
        registro.base = escopo.cabeca
    if auditoria.desfecho in COM_VEREDITO:
        registro.pendente = False
        registro.tarefas = 0
    registro.salva()
    return auditoria


def _diz(texto: str) -> None:
    print(f"auditoria: {texto}", file=sys.stderr)


def anuncia(auditoria: Auditoria) -> None:
    """Uma linha por eixo que ficou sem veredito, e a do desfecho, com o relatorio quando ha."""
    if auditoria.escopo is None:
        _diz("o repositorio ainda nao tem commit — nada a auditar.")
        return
    if auditoria.escopo.vazio:
        _diz(f"nada mudou desde a ultima auditoria ({auditoria.escopo.base[:12]}).")
        return
    _diz(f"escopo: {auditoria.escopo.descricao()}.")
    for aviso in auditoria.avisos:
        _diz(aviso)
    veredito = auditoria.veredito
    desfecho = auditoria.desfecho
    relatorio = auditoria.arquivo.as_posix() if auditoria.arquivo else ""
    if desfecho is Desfecho.FINDING:
        _diz(f"finding(s) — relatorio em {relatorio}.")
    elif desfecho is Desfecho.LIMITE and veredito.limite is not None:
        _diz(
            "sem veredito pelo limite de uso do plano, que reabre às "
            f"{limite_de_uso.legivel(veredito.limite.reabre)}."
        )
    elif desfecho is Desfecho.INDISPONIVEL:
        faltaram = " ".join(veredito.indisponiveis)
        _diz(f"sem veredito de {faltaram} — a auditoria nao conta como feita.")
    else:
        _diz(f"nada a sinalizar ≥0.8 nos tres eixos — relatorio em {relatorio}.")


def fase_fechou(
    raiz: Path, perfil: perfil_do_repositorio.Perfil, id_tarefa: str
) -> bool:
    """A fase da tarefa tem `**Checkpoint**:` e nada nela resta para o laco fazer.

    Tarefa manual nao segura o checkpoint: o time a faz por fora, e o que o laco compos na
    fase ja esta inteiro para ler.
    """
    try:
        feature = resolve(raiz)
        fila = le_fila(feature.tasks.read_text(encoding="utf-8"))
    except (FeatureNaoApontada, ForaDoTemplate, OSError):
        return False
    tarefa = fila.tarefa(id_tarefa)
    if tarefa is None or tarefa.fase not in fila.checkpoints:
        return False
    prefixo = f"{feature.nome}/"
    manuais = {m.removeprefix(prefixo) for m in perfil.manual if m.startswith(prefixo)}
    return all(
        t.marcada or t.id in manuais for t in fila.tarefas if t.fase == tarefa.fase
    )


def _cabeca(raiz: Path) -> str:
    return _git(
        raiz, "rev-parse", "--verify", "--quiet", "HEAD^{commit}"
    ).stdout.strip()


def motivo_no_laco(
    raiz: Path,
    perfil: perfil_do_repositorio.Perfil,
    momento: str,
    tarefa: str,
    registro: Registro,
) -> str | None:
    """Por que auditar agora, ou `None` quando nao e hora.

    A auditoria que ficou devendo vem primeiro, em qualquer ponto: sem ela o efeito somado
    passaria sem leitura ate o proximo checkpoint. O fim da fila audita em todo modo automatico,
    para que as tarefas depois do ultimo checkpoint, ou da ultima contagem, nao fiquem de fora.
    O commit que a ultima auditoria com veredito ja leu nao e lido de novo.
    """
    quando = perfil.auditoria
    if quando == "sob-demanda":
        return None
    if momento == "commit" and quando == "a-cada":
        registro.tarefas += 1
        registro.salva()
    motivo = None
    if registro.pendente:
        motivo = "a auditoria devida antes ficou sem veredito"
    elif momento == "fim-da-fila":
        motivo = "a fila da feature acabou"
    elif (
        momento == "commit"
        and quando == "checkpoint"
        and fase_fechou(raiz, perfil, tarefa)
    ):
        motivo = f"a fase de {tarefa} chegou ao checkpoint"
    elif (
        momento == "commit"
        and quando == "a-cada"
        and registro.tarefas >= perfil.auditoria_a_cada
    ):
        motivo = f"{registro.tarefas} tarefa(s) desde a ultima auditoria"
    if motivo is None:
        return None
    ja_lido = registro.ultima.get("commit") == _cabeca(raiz) and registro.ultima.get(
        "desfecho"
    ) in {d.value for d in COM_VEREDITO}
    return None if ja_lido else motivo


def no_laco(
    raiz: Path, perfil: perfil_do_repositorio.Perfil, momento: str, tarefa: str = ""
) -> int:
    """A auditoria no ponto que o perfil declara, e o codigo que diz ao laco o que fazer.

    0 o laco segue: nao era hora, nada a sinalizar, ou achado com `PERFIL_AUDITORIA_ACHADO=segue`;
    1 achado que para a rodada; 3 sem veredito; 4 limite de uso. Sem veredito, a auditoria fica
    devendo, e o proximo ponto do laco comeca por ela.
    """
    arquivo = raiz / DIRETORIO / REGISTRO
    motivo = motivo_no_laco(raiz, perfil, momento, tarefa, Registro.le(arquivo))
    if motivo is None:
        return 0
    _diz(f"{motivo} — auditando ({perfil.auditoria_escopo}).")
    feita = audita(raiz, perfil, perfil.auditoria_escopo, "laco")
    anuncia(feita)
    if feita.desfecho not in COM_VEREDITO:
        registro = Registro.le(arquivo)
        registro.pendente = True
        registro.salva()
    if feita.desfecho is Desfecho.FINDING and perfil.auditoria_achado == "segue":
        _diz(
            "o laco segue (PERFIL_AUDITORIA_ACHADO=segue); leve o relatorio ao fluxo do time, "
            "como o /speckit.tasks."
        )
        return 0
    return _SAIDAS[feita.desfecho]


_SAIDAS = {
    Desfecho.SEGUE: 0,
    Desfecho.FINDING: 1,
    Desfecho.INDISPONIVEL: SAIDA_INDISPONIVEL,
    Desfecho.LIMITE: SAIDA_LIMITE,
}


def _do_perfil(raiz: Path) -> perfil_do_repositorio.Perfil:
    """O perfil instalado; sem perfil, o vazio, que audita sem precedentes."""
    try:
        return perfil_do_repositorio.exige(raiz / ".claude" / "harness")
    except perfil_do_repositorio.PerfilAusente:
        return perfil_do_repositorio.Perfil()


def main(argv: list[str]) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(newline="\n", encoding="utf-8")
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("comando", choices=("roda", "laco"))
    parser.add_argument("--raiz", required=True)
    parser.add_argument("--escopo", choices=ESCOPOS_DA_AUDITORIA)
    parser.add_argument("--quem", choices=QUEM_LE, default="laco")
    parser.add_argument("--momento", choices=MOMENTOS_DO_LACO)
    parser.add_argument("--tarefa", default="")
    argumentos = parser.parse_args(argv)
    raiz = Path(argumentos.raiz).resolve()
    try:
        perfil = _do_perfil(raiz)
    except perfil_do_repositorio.PerfilInvalido as erro:
        _diz(f"perfil invalido: {erro}")
        return 2
    if argumentos.comando == "laco":
        if argumentos.momento is None:
            _diz("laco pede --momento")
            return 2
        return no_laco(raiz, perfil, argumentos.momento, argumentos.tarefa)
    escopo = argumentos.escopo or perfil.auditoria_escopo
    auditoria = audita(raiz, perfil, escopo, argumentos.quem)
    anuncia(auditoria)
    if auditoria.arquivo is not None:
        print(auditoria.arquivo.as_posix())
    return _SAIDAS[auditoria.desfecho]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
