"""Le e grava o arquivo de estado do laco, para a travessia do repositorio de prova.

O estado de cada tarefa vive fora da fila, num JSON por feature:

    {"tarefas": {"T002": {"estado": "bloqueada", "tentativas": 3, "bloqueio": "..."}}}

A travessia precisa de duas coisas que o portao nao oferece: semear um estado antes de
dirigi-lo — uma tarefa ja bloqueada, uma contagem ja em curso — e conferir o estado que ele
deixou. Fazer isso em bash exigiria `jq`, que o harness nao usa; o resumo de bloqueio carrega
espaco, `=` e barra invertida, que e justamente o que um formato de linha nao aguenta.

Uso:
    uv run --no-project fixture/estado.py le     <arquivo> <id> <campo>
    uv run --no-project fixture/estado.py grava  <arquivo> <id> <campo>=<valor> [...]
    uv run --no-project fixture/estado.py inicia <arquivo> <id>
    uv run --no-project fixture/estado.py sessoes <arquivo> <id>

`le` imprime vazio quando a tarefa ou o campo nao existem: ausencia de estado e um estado
legitimo, o da tarefa que o laco nunca tocou. `sessoes` imprime uma linha por sessao que o laco
abriu para a tarefa: desfecho, commit, log do fluxo, log dos ganchos e trabalho guardado,
separados por tabulacao, com `-` no campo vazio — o `read` do bash junta tabulacoes seguidas.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

CAMPOS_INTEIROS = frozenset({"tentativas"})


@dataclass
class Estado:
    """Estado do laco de uma feature, por id de tarefa."""

    tarefas: dict[str, dict[str, object]] = field(default_factory=dict)

    @classmethod
    def carrega(cls, arquivo: Path) -> Estado:
        if not arquivo.exists():
            return cls()
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        return cls(tarefas=dict(dados.get("tarefas", {})))

    def salva(self, arquivo: Path) -> None:
        """Grava por arquivo temporario e troca, para nunca deixar um JSON pela metade."""
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        conteudo = json.dumps({"tarefas": self.tarefas}, ensure_ascii=False, indent=2)
        descritor, temporario = tempfile.mkstemp(dir=arquivo.parent, suffix=".tmp")
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            saida.write(conteudo + "\n")
        Path(temporario).replace(arquivo)


def valor_tipado(campo: str, bruto: str) -> str | int:
    return int(bruto) if campo in CAMPOS_INTEIROS else bruto


def le(arquivo: Path, tarefa: str, campo: str) -> str:
    valor = Estado.carrega(arquivo).tarefas.get(tarefa, {}).get(campo, "")
    return str(valor)


def grava(arquivo: Path, tarefa: str, atribuicoes: list[str]) -> None:
    estado = Estado.carrega(arquivo)
    registro = estado.tarefas.setdefault(tarefa, {})
    for atribuicao in atribuicoes:
        campo, separador, bruto = atribuicao.partition("=")
        if not separador:
            raise SystemExit(f"estado: atribuicao sem '=': {atribuicao}")
        registro[campo] = valor_tipado(campo, bruto)
    estado.salva(arquivo)


def inicia(arquivo: Path, tarefa: str) -> None:
    """Marca a tarefa em andamento so quando o laco ainda nao a tocou.

    E o que o laco faz antes de abrir a sessao. Sobrescrever um registro existente apagaria a
    contagem de tentativas que a travessia esta acumulando de proposito.
    """
    estado = Estado.carrega(arquivo)
    if tarefa not in estado.tarefas:
        estado.tarefas[tarefa] = {"estado": "em-andamento", "tentativas": 0}
        estado.salva(arquivo)


def sessoes(arquivo: Path, tarefa: str) -> list[str]:
    registro = Estado.carrega(arquivo).tarefas.get(tarefa, {})
    lista = registro.get("sessoes", [])
    campos = ("desfecho", "commit", "log_fluxo", "log_ganchos", "trabalho_guardado")
    return [
        "\t".join(str(s.get(campo, "")) or "-" for campo in campos)
        for s in (lista if isinstance(lista, list) else [])
    ]


def main(argumentos: list[str]) -> int:
    if len(argumentos) < 3:
        print(__doc__, file=sys.stderr)
        return 1
    comando, arquivo, tarefa, *resto = argumentos
    caminho = Path(arquivo)
    if comando == "le" and len(resto) == 1:
        print(le(caminho, tarefa, resto[0]))
    elif comando == "grava" and resto:
        grava(caminho, tarefa, resto)
    elif comando == "sessoes" and not resto:
        for linha in sessoes(caminho, tarefa):
            print(linha)
    elif comando == "inicia" and not resto:
        inicia(caminho, tarefa)
    else:
        print(__doc__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
