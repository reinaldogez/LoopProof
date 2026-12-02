"""O que aconteceu com cada tarefa de uma feature, lido do estado do laco e dos logs.

A lista de sessoes de cada tarefa no estado e o indice dos logs: a tela nunca procura arquivo
por data. Para uma sessao, a execucao legivel junta duas fontes — o fluxo de eventos do agente,
traduzido como o laco o traduz no terminal, e o que os ganchos escreveram no log de depuracao,
de onde saem o veredito do portao e o dos revisores.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import fluxo
from estado import BLOQUEADA, Estado, caminho
from tarefas import ForaDoTemplate, le_fila

# As linhas que o portao, a revisao e as guardas de commit escrevem no fluxo de erro do gancho.
PREFIXOS_DOS_GANCHOS = ("build-gate:", "review:", "leak:", "pre-commit:")
# Um texto entre aspas no formato JSON, com as aspas e barras escapadas dentro dele.
TEXTO_JSON = re.compile(r'"((?:[^"\\]|\\.)*)"')


@dataclass(frozen=True)
class Sessao:
    sessao: str
    inicio: str
    fim: str
    desfecho: str
    commit: str
    log_fluxo: Path | None
    log_ganchos: Path | None

    @property
    def rotulo(self) -> str:
        desfecho = self.desfecho or "em andamento"
        commit = f" · {self.commit}" if self.commit else ""
        return f"{self.inicio or '?'} · {desfecho}{commit}"


@dataclass(frozen=True)
class LinhaDaTarefa:
    id: str
    descricao: str
    marcada: bool
    estado: str
    tentativas: int
    bloqueio: str
    sessoes: list[Sessao] = field(default_factory=list)

    @property
    def bloqueada(self) -> bool:
        return self.estado == BLOQUEADA

    @property
    def situacao(self) -> str:
        if self.estado:
            return self.estado
        return "concluída" if self.marcada else "aberta"


def _caminho(raiz: Path, valor: str) -> Path | None:
    if not valor:
        return None
    relativo = Path(valor)
    return relativo if relativo.is_absolute() else raiz / relativo


def _sessoes(raiz: Path, registros: list[dict[str, str]]) -> list[Sessao]:
    return [
        Sessao(
            sessao=r.get("sessao", ""),
            inicio=r.get("inicio", ""),
            fim=r.get("fim", ""),
            desfecho=r.get("desfecho", ""),
            commit=r.get("commit", ""),
            log_fluxo=_caminho(raiz, r.get("log_fluxo", "")),
            log_ganchos=_caminho(raiz, r.get("log_ganchos", "")),
        )
        for r in registros
    ]


def tarefas(raiz: Path, feature: str) -> list[LinhaDaTarefa]:
    """As tarefas da fila na ordem do arquivo, cada uma com o que o laco registrou dela."""
    diretorio = raiz / feature
    try:
        fila = le_fila((diretorio / "tasks.md").read_text(encoding="utf-8"))
    except (OSError, ForaDoTemplate):
        return []
    estado = Estado.carrega(caminho(raiz, diretorio.name))
    return [
        LinhaDaTarefa(
            id=t.id,
            descricao=t.descricao,
            marcada=t.marcada,
            estado=estado.estado_de(t.id),
            tentativas=estado.tentativas_de(t.id),
            bloqueio=estado.bloqueio_de(t.id),
            sessoes=_sessoes(raiz, estado.sessoes_de(t.id)),
        )
        for t in fila.tarefas
    ]


def desbloqueia(raiz: Path, feature: str, id_tarefa: str) -> str:
    """Devolve ao laco a tarefa bloqueada; o retorno e a referencia do trabalho guardado dela.

    Vazio quando o laco nao guardou nada da ultima sessao.
    """
    estado = Estado.carrega(caminho(raiz, (raiz / feature).name))
    estado.desbloqueia(id_tarefa)
    return estado.trabalho_guardado(id_tarefa)


def recupera(referencia: str) -> str:
    """O comando que traz para a arvore o trabalho guardado, sem commitar."""
    return f"git cherry-pick --no-commit {referencia} && git reset -q"


def linhas_dos_ganchos(texto: str) -> list[str]:
    """As mensagens do portao e dos revisores, desembrulhadas do log de depuracao.

    O log de depuracao guarda a saida de cada gancho como texto JSON, com as quebras escapadas
    numa linha so. Desembrulhar aqui, e nao no gancho, deixa o log intacto para quem precisar
    dele inteiro.
    """
    mensagens: list[str] = []
    for linha in texto.splitlines():
        if not any(prefixo in linha for prefixo in PREFIXOS_DOS_GANCHOS):
            continue
        for literal in TEXTO_JSON.findall(linha):
            try:
                saida = json.loads(f'"{literal}"')
            except json.JSONDecodeError:
                continue
            mensagens.extend(_mensagens(saida))
    return mensagens


def _mensagens(saida: str) -> list[str]:
    """As linhas com prefixo de gancho, e as recuadas logo abaixo delas, que as continuam."""
    escolhidas: list[str] = []
    continuando = False
    for linha in saida.splitlines():
        if linha.startswith(PREFIXOS_DOS_GANCHOS):
            escolhidas.append(linha)
            continuando = True
        elif continuando and linha.startswith((" ", "\t")):
            escolhidas.append(linha)
        else:
            continuando = False
    return escolhidas


def execucao(sessao: Sessao) -> str:
    """A sessao legivel: o que o agente fez e, depois, o que os ganchos decidiram."""
    partes = []
    if sessao.log_fluxo is not None and sessao.log_fluxo.is_file():
        texto = sessao.log_fluxo.read_text(encoding="utf-8", errors="replace")
        partes.append("".join(fluxo.legivel(texto.splitlines())))
    else:
        partes.append("(o log do fluxo desta sessão não existe mais)\n")
    partes.append("\n── portão e revisores ──\n")
    if sessao.log_ganchos is not None and sessao.log_ganchos.is_file():
        texto = sessao.log_ganchos.read_text(encoding="utf-8", errors="replace")
        mensagens = linhas_dos_ganchos(texto)
        partes.append("\n".join(mensagens) + "\n" if mensagens else "(nada)\n")
    else:
        partes.append("(o log dos ganchos desta sessão não existe mais)\n")
    return "".join(partes)
