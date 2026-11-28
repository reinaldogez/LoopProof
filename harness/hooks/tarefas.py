"""Leitor do `tasks.md` que o GitHub Spec Kit gera.

O harness le o arquivo exatamente como o Spec Kit o escreve e nao exige nada alem disso. Uma
tarefa e uma linha de checkbox com id:

    - [ ] T014 [P] [US1] Implement [Service] in src/services/[service].py (depends on T012)

O resto do arquivo da o contexto: o cabecalho `## Phase N:` diz a fase, o subtitulo
`### Tests for User Story N` diz que a tarefa e de teste, o `**Checkpoint**:` fecha a fase, e
as linhas recuadas logo abaixo de uma tarefa sao notas dela, que o implement escreve.

Um arquivo que o time reescreveu fora do template e recusado, e nao adivinhado: o laco commita
sozinho, e escolher a linha errada como tarefa e pior que parar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

LINHA_TAREFA = re.compile(r"^- \[(?P<marca>[ xX])\] (?P<id>T\d+)(?=\s|$)(?P<resto>.*)$")
LINHA_RESERVADA = re.compile(r"^- \[[ xX]\] TXXX(?=\s|$)")
LINHA_CHECKBOX = re.compile(r"^- \[[ xX]\] ")
CABECALHO_FASE = re.compile(r"^## Phase \d+:")
CABECALHO_SECAO = re.compile(r"^### (?P<titulo>.+)$")
CABECALHO_NIVEL_DOIS = re.compile(r"^## ")
MARCADOR_INICIAL = re.compile(r"^\s*\[(?P<marcador>P|US\d+)\]")
DEPENDENCIA = re.compile(r"\(depends on (?P<ids>[^)]*)\)")
ID_TAREFA = re.compile(r"\bT\d+\b")
CHECKPOINT = re.compile(r"^\*\*Checkpoint\*\*:")
SECAO_DE_TESTE = re.compile(r"^Tests for User Story \d+")

# O que cerca um caminho citado no texto e nao faz parte dele.
BORDAS_DE_CAMINHO = "`'\"()[]<>,;:."


class ForaDoTemplate(ValueError):
    """O `tasks.md` nao segue o template do Spec Kit e nao pode ser lido com seguranca."""


@dataclass(frozen=True)
class Tarefa:
    id: str
    marcada: bool
    paralela: bool
    historia: str | None
    descricao: str
    dependencias: tuple[str, ...]
    fase: str
    secao: str | None
    linha: str
    continuacao: tuple[str, ...]

    @property
    def de_teste(self) -> bool:
        return self.secao is not None and SECAO_DE_TESTE.match(self.secao) is not None

    @property
    def fundacional(self) -> bool:
        return "Foundational" in self.fase

    @property
    def caminhos(self) -> tuple[str, ...]:
        return caminhos_citados(self.descricao)


@dataclass
class Fila:
    tarefas: list[Tarefa] = field(default_factory=list)
    checkpoints: dict[str, str] = field(default_factory=dict)

    def tarefa(self, id_tarefa: str) -> Tarefa | None:
        return next((t for t in self.tarefas if t.id == id_tarefa), None)

    def abertas(self) -> list[Tarefa]:
        return [t for t in self.tarefas if not t.marcada]

    def bloco(self, id_tarefa: str) -> str:
        """O texto que o revisor recebe: a tarefa no contexto da fase, e o escopo que ela cita."""
        tarefa = self.tarefa(id_tarefa)
        if tarefa is None:
            raise KeyError(id_tarefa)
        partes = [tarefa.fase]
        if tarefa.secao:
            partes.append(f"### {tarefa.secao}")
        partes.append(tarefa.linha)
        partes.extend(tarefa.continuacao)
        checkpoint = self.checkpoints.get(tarefa.fase)
        if checkpoint:
            partes.append(checkpoint)
        partes.append("")
        partes.append(declaracao_de_escopo(tarefa))
        return "\n".join(partes)


def mudancas_fora_da_tarefa(antes: Fila, depois: Fila, id_tarefa: str) -> list[str]:
    """O que o turno mudou no `tasks.md` alem do `[X]` e das notas da propria tarefa.

    O implement foi restrito a uma tarefa. Checkbox marcado ou desmarcado em outra, linha de
    tarefa reescrita, tarefa acrescentada ou removida: nada disso e o turno que o laco pediu, e
    o commit levaria uma mudanca na fila que ninguem conferiu. Na propria tarefa so a marca e
    as notas recuadas podem mudar; o texto da linha e do time.
    """
    achados: list[str] = []
    ids = [t.id for t in antes.tarefas]
    ids += [t.id for t in depois.tarefas if t.id not in ids]
    for id_atual in ids:
        de, para = antes.tarefa(id_atual), depois.tarefa(id_atual)
        if de is None:
            achados.append(f"{id_atual}: tarefa acrescentada")
        elif para is None:
            achados.append(f"{id_atual}: tarefa removida")
        elif _sem_marca(de.linha) != _sem_marca(para.linha):
            achados.append(f"{id_atual}: o texto da linha mudou")
        elif id_atual == id_tarefa:
            continue
        elif de.marcada != para.marcada:
            acao = "marcado" if para.marcada else "desmarcado"
            achados.append(f"{id_atual}: checkbox {acao}")
        elif de.continuacao != para.continuacao:
            achados.append(f"{id_atual}: as notas sob a tarefa mudaram")
    return achados


def desmarca(texto: str, id_tarefa: str) -> str:
    """O texto com a linha da tarefa de volta para `[ ]`, e nada mais mudado."""
    padrao = re.compile(
        rf"^- \[[xX]\] (?={re.escape(id_tarefa)}(?:\s|$))", re.MULTILINE
    )
    return padrao.sub("- [ ] ", texto, count=1)


def _sem_marca(linha: str) -> str:
    return re.sub(r"^- \[[ xX]\] ", "- [ ] ", linha)


def declaracao_de_escopo(tarefa: Tarefa) -> str:
    if not tarefa.caminhos:
        return (
            "Sem escopo declarado: a tarefa nao cita caminho nenhum. Julgue o escopo pela "
            "descricao, e nao trate a ausencia de caminho como permissao nem como proibicao."
        )
    lista = "\n".join(f"- {caminho}" for caminho in tarefa.caminhos)
    return (
        "Escopo declarado: os caminhos que a tarefa cita. Arquivo do diff fora deles esta fora "
        f"do escopo declarado, salvo consequencia necessaria do que a tarefa pede.\n{lista}"
    )


def caminhos_citados(texto: str) -> tuple[str, ...]:
    """Caminhos de arquivo ou diretorio citados no texto, na ordem em que aparecem.

    Um caminho tem barra e termina em arquivo com extensao ou em diretorio com barra final; e
    isso que separa `src/Prova.Nucleo/Calculadora.cs` de um `e/ou` no meio da frase.
    """
    vistos: list[str] = []
    for bruto in texto.split():
        candidato = bruto.strip(BORDAS_DE_CAMINHO)
        if "/" not in candidato or "://" in candidato:
            continue
        ultimo = candidato.rstrip("/").rsplit("/", 1)[-1]
        if not (candidato.endswith("/") or "." in ultimo):
            continue
        if candidato not in vistos:
            vistos.append(candidato)
    return tuple(vistos)


def _marcadores(resto: str) -> tuple[bool, str | None, str]:
    paralela = False
    historia: str | None = None
    while marcador := MARCADOR_INICIAL.match(resto):
        valor = marcador.group("marcador")
        if valor == "P":
            paralela = True
        else:
            historia = valor
        resto = resto[marcador.end() :]
    return paralela, historia, resto.strip()


def _dependencias(descricao: str) -> tuple[str, ...]:
    ids: list[str] = []
    for trecho in DEPENDENCIA.finditer(descricao):
        ids.extend(ID_TAREFA.findall(trecho.group("ids")))
    return tuple(ids)


@dataclass
class _Leitura:
    """Onde a leitura esta no arquivo: a fase, a secao e a tarefa cujas notas ainda chegam."""

    fila: Fila = field(default_factory=Fila)
    fase: str = ""
    secao: str | None = None
    em_cerca: bool = False
    em_comentario: bool = False
    aberta: Tarefa | None = None
    notas: list[str] = field(default_factory=list)
    estranhas: list[str] = field(default_factory=list)

    def fecha_tarefa(self) -> None:
        if self.aberta is not None:
            completa = replace(self.aberta, continuacao=tuple(self.notas))
            self.fila.tarefas.append(completa)
        self.aberta = None
        self.notas = []

    def abre_tarefa(self, achado: re.Match[str], linha: str) -> None:
        paralela, historia, descricao = _marcadores(achado.group("resto"))
        self.aberta = Tarefa(
            id=achado.group("id"),
            marcada=achado.group("marca") != " ",
            paralela=paralela,
            historia=historia,
            descricao=descricao,
            dependencias=_dependencias(descricao),
            fase=self.fase,
            secao=self.secao,
            linha=linha.rstrip(),
            continuacao=(),
        )


def _pula_cerca_ou_comentario(leitura: _Leitura, linha: str) -> bool:
    """Bloco de codigo e comentario HTML nao tem tarefa: o template traz exemplos nos dois."""
    if linha.lstrip().startswith("```"):
        leitura.em_cerca = not leitura.em_cerca
        leitura.fecha_tarefa()
        return True
    if leitura.em_comentario or linha.lstrip().startswith("<!--"):
        leitura.em_comentario = "-->" not in linha
        return True
    return leitura.em_cerca


def _le_linha(leitura: _Leitura, linha: str) -> None:
    if leitura.aberta is not None and linha.strip() and linha[:1].isspace():
        leitura.notas.append(linha.rstrip())
        return
    leitura.fecha_tarefa()

    if CABECALHO_NIVEL_DOIS.match(linha):
        leitura.fase = linha.strip() if CABECALHO_FASE.match(linha) else ""
        leitura.secao = None
    elif secao := CABECALHO_SECAO.match(linha):
        leitura.secao = secao.group("titulo").strip()
    elif CHECKPOINT.match(linha) and leitura.fase:
        leitura.fila.checkpoints[leitura.fase] = linha.strip()
    elif LINHA_RESERVADA.match(linha):
        return
    elif achado := LINHA_TAREFA.match(linha):
        leitura.abre_tarefa(achado, linha)
    elif LINHA_CHECKBOX.match(linha):
        leitura.estranhas.append(linha.strip())


def le_fila(texto: str) -> Fila:
    """Le o `tasks.md`. Levanta `ForaDoTemplate` quando o arquivo nao segue o template."""
    leitura = _Leitura()
    for linha in texto.splitlines():
        if not _pula_cerca_ou_comentario(leitura, linha):
            _le_linha(leitura, linha)
    leitura.fecha_tarefa()
    _confere_template(leitura.fila, leitura.estranhas)
    return leitura.fila


def _confere_template(fila: Fila, estranhas: list[str]) -> None:
    if estranhas:
        raise ForaDoTemplate(
            "o tasks.md tem checkbox sem id de tarefa, fora do template do Spec Kit: "
            f"{estranhas[0]}"
        )
    if not fila.tarefas:
        raise ForaDoTemplate("o tasks.md nao tem nenhuma tarefa no formato do Spec Kit")
    vistos: set[str] = set()
    for tarefa in fila.tarefas:
        if tarefa.id in vistos:
            raise ForaDoTemplate(f"o tasks.md repete o id {tarefa.id}")
        vistos.add(tarefa.id)
