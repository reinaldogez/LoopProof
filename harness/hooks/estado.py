"""Estado do laco por tarefa, fora da fila.

A fila e do Spec Kit e do time: ela so ganha o `[X]` que o proprio implement escreve. O que e
do laco — a tarefa em andamento, as tentativas, o motivo de um bloqueio — vive num JSON por
feature, dentro do diretorio do harness, que o controle de versao exclui:

    .claude/harness/estado/<feature>.json
    {"tarefas": {"T002": {"estado": "bloqueada", "tentativas": 3, "bloqueio": "...",
                          "sessoes": [{"sessao": "...", "inicio": "...", "fim": "...",
                                       "desfecho": "commit", "commit": "1a2b3c4",
                                       "log_fluxo": "...", "log_ganchos": "..."}]}}}

O resumo de bloqueio e saida de build: carrega caminho com barra invertida, espaco, `=` e
dois-pontos. Um formato de linha nao aguenta isso; JSON aguenta.

`tentativas` conta reprovacoes do portao, e `sessoes` lista cada sessao que o laco abriu para
a tarefa: uma sessao pode passar por varias reprovacoes, e uma reprovacao nao abre sessao. A
lista e o indice dos logs — quem quer o log de uma tarefa le a lista dela, e nao procura
arquivo por data.

A escrita e por arquivo temporario no mesmo diretorio e troca, para que um processo morto no
meio nunca deixe um JSON pela metade.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

DIRETORIO = Path(".claude") / "harness" / "estado"
DIRETORIO_DE_LOGS = Path(".claude") / "harness" / "logs"
EM_ANDAMENTO = "em-andamento"
BLOQUEADA = "bloqueada"
CONCLUIDA = "concluída"
# O desfecho da sessao que parou no limite de uso do plano: o trabalho esta na arvore e a
# mesma sessao pode ser retomada quando o limite reabrir.
LIMITE_DE_USO = "limite-de-uso"
CAMPOS_INTEIROS = frozenset({"tentativas"})

Sessao = dict[str, str]
Registro = dict[str, str | int | list[Sessao]]


def caminho(raiz: Path, nome_da_feature: str) -> Path:
    return raiz / DIRETORIO / f"{nome_da_feature}.json"


def base_do_log(
    nome_da_feature: str, id_tarefa: str, carimbo: str, sessao: str
) -> Path:
    """O caminho dos logs de uma sessao, relativo a raiz e sem extensao.

    Por feature e por tarefa, e nao por rodada: o que se procura depois e o que aconteceu com
    uma tarefa. Fica no diretorio do harness, que o controle de versao exclui e que nem o
    sistema nem o laco limpam.
    """
    return DIRETORIO_DE_LOGS / nome_da_feature / id_tarefa / f"{carimbo}-{sessao}"


def agora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Estado:
    arquivo: Path
    tarefas: dict[str, Registro] = field(default_factory=dict)

    @classmethod
    def carrega(cls, arquivo: Path) -> Estado:
        if not arquivo.is_file():
            return cls(arquivo)
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        tarefas = dados.get("tarefas", {}) if isinstance(dados, dict) else {}
        return cls(arquivo, dict(tarefas))

    def salva(self) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        conteudo = (
            json.dumps({"tarefas": self.tarefas}, ensure_ascii=False, indent=2) + "\n"
        )
        descritor, temporario = tempfile.mkstemp(dir=self.arquivo.parent, suffix=".tmp")
        with os.fdopen(descritor, "w", encoding="utf-8", newline="\n") as saida:
            saida.write(conteudo)
        Path(temporario).replace(self.arquivo)

    def registro(self, id_tarefa: str) -> Registro:
        return self.tarefas.get(id_tarefa, {})

    def estado_de(self, id_tarefa: str) -> str:
        return str(self.registro(id_tarefa).get("estado", ""))

    def tentativas_de(self, id_tarefa: str) -> int:
        return int(self.registro(id_tarefa).get("tentativas", 0))

    def bloqueio_de(self, id_tarefa: str) -> str:
        return str(self.registro(id_tarefa).get("bloqueio", ""))

    def com_estado(self, valor: str) -> list[str]:
        return [
            id_tarefa
            for id_tarefa, r in self.tarefas.items()
            if r.get("estado") == valor
        ]

    def grava(self, id_tarefa: str, **campos: str | int) -> None:
        """Atualiza campos de uma tarefa e salva.

        Sair do bloqueio apaga o motivo junto: ele descreve por que a tarefa parou, e uma
        tarefa que voltou a andar nao tem por que parou.
        """
        registro = self.tarefas.setdefault(id_tarefa, {})
        for nome, valor in campos.items():
            registro[nome] = int(valor) if nome in CAMPOS_INTEIROS else valor
        if registro.get("estado") != BLOQUEADA:
            registro.pop("bloqueio", None)
        self.salva()

    def desbloqueia(self, id_tarefa: str) -> None:
        """Devolve ao laco a tarefa bloqueada, como aberta e sem tentativas.

        O desbloqueio e de uma pessoa: isto so registra que ela resolveu a causa. A tarefa volta
        sem estado, e nao em andamento, porque nenhuma sessao a esta executando; a ordem da fila
        decide quando ela roda. As sessoes ficam, porque sao o indice dos logs das tentativas.
        """
        if self.estado_de(id_tarefa) != BLOQUEADA:
            raise ValueError(f"{id_tarefa} nao esta bloqueada")
        registro = self.tarefas[id_tarefa]
        registro.pop("estado", None)
        registro.pop("bloqueio", None)
        registro["tentativas"] = 0
        self.salva()

    def trabalho_guardado(self, id_tarefa: str) -> str:
        """A referencia em que o laco guardou o que a ultima sessao da tarefa deixou, ou vazio."""
        sessoes = self.sessoes_de(id_tarefa)
        return str(sessoes[-1].get("trabalho_guardado", "")) if sessoes else ""

    def sessoes_de(self, id_tarefa: str) -> list[Sessao]:
        sessoes = self.registro(id_tarefa).get("sessoes", [])
        return list(sessoes) if isinstance(sessoes, list) else []

    def abre_sessao(self, id_tarefa: str, sessao: Sessao) -> None:
        """Poe a tarefa em andamento e acrescenta a sessao que o laco vai abrir para ela."""
        registro = self.tarefas.setdefault(id_tarefa, {})
        registro["sessoes"] = [*self.sessoes_de(id_tarefa), dict(sessao)]
        self.grava(id_tarefa, estado=EM_ANDAMENTO)

    def fecha_sessao(self, id_tarefa: str, sessao: str, **campos: str) -> None:
        """Completa o registro da sessao com o fim e o desfecho, quando ela volta ao laco."""
        sessoes = self.sessoes_de(id_tarefa)
        for registro in reversed(sessoes):
            if registro.get("sessao") == sessao:
                registro.update(campos)
                break
        else:
            sessoes.append({"sessao": sessao, **campos})
        self.tarefas.setdefault(id_tarefa, {})["sessoes"] = sessoes
        self.salva()

    def parada_no_limite(self) -> tuple[str, Sessao] | None:
        """A tarefa em andamento cuja ultima sessao parou no limite de uso, e essa sessao."""
        for id_tarefa in self.com_estado(EM_ANDAMENTO):
            sessoes = self.sessoes_de(id_tarefa)
            if sessoes and sessoes[-1].get("desfecho") == LIMITE_DE_USO:
                return id_tarefa, sessoes[-1]
        return None

    def registra_tentativa(self, id_tarefa: str, resumo: str, teto: int) -> bool:
        """Conta uma tentativa. Devolve `True` quando ela bateu o teto e bloqueou a tarefa.

        Este e o unico lugar que sabe o que a enesima falha significa: build, estilo, teste,
        procedencia, segredo e revisao passam todos por aqui.
        """
        tentativas = self.tentativas_de(id_tarefa) + 1
        if tentativas >= teto:
            self.grava(
                id_tarefa,
                estado=BLOQUEADA,
                tentativas=tentativas,
                bloqueio=resumo or "falha repetida sem resumo",
            )
            return True
        self.grava(id_tarefa, tentativas=tentativas)
        return False
