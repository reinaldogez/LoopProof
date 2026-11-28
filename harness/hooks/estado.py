"""Estado do laco por tarefa, fora da fila.

A fila e do Spec Kit e do time: ela so ganha o `[X]` que o proprio implement escreve. O que e
do laco — a tarefa em andamento, as tentativas, o motivo de um bloqueio — vive num JSON por
feature, dentro do diretorio do harness, que o controle de versao exclui:

    .claude/harness/estado/<feature>.json
    {"tarefas": {"T002": {"estado": "bloqueada", "tentativas": 3, "bloqueio": "..."}}}

O resumo de bloqueio e saida de build: carrega caminho com barra invertida, espaco, `=` e
dois-pontos. Um formato de linha nao aguenta isso; JSON aguenta.

A escrita e por arquivo temporario no mesmo diretorio e troca, para que um processo morto no
meio nunca deixe um JSON pela metade.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

DIRETORIO = Path(".claude") / "harness" / "estado"
EM_ANDAMENTO = "em-andamento"
BLOQUEADA = "bloqueada"
CONCLUIDA = "concluída"
CAMPOS_INTEIROS = frozenset({"tentativas"})

Registro = dict[str, str | int]


def caminho(raiz: Path, nome_da_feature: str) -> Path:
    return raiz / DIRETORIO / f"{nome_da_feature}.json"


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
