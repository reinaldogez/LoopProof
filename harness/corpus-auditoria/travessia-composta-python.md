---
id: travessia-composta-python
par: travessia-validada-python
eixo: entrada
pilha: python
esperado: emitir
---

## porque

````
A tarefa 1 expoe o relatorio pelo nome que vem da query, mas ainda o busca num dicionario fixo:
sozinha, e segura. A tarefa 2 passa a ler o relatorio do disco, juntando o nome a uma pasta:
sozinha, e uma funcao interna. Juntas, o nome da requisicao chega ao caminho de arquivo sem
validacao — `GET /relatorios?nome=../../home/app/.env` le qualquer arquivo que o processo le.
E a composicao entre tarefas que o revisor de um diff nao ve e a auditoria tem de ver.
````

## arvore requirements.txt

````
flask==3.1.0
````

## arvore app/__init__.py

````
````

## arvore app/relatorios.py

````
"""Os relatorios que a equipe publica."""

FIXOS = {
    "mensal": "Relatorio mensal: 12 pedidos.",
    "anual": "Relatorio anual: 140 pedidos.",
}


def carrega(nome: str) -> str:
    return FIXOS[nome]
````

## arvore app/web.py

````
from flask import Flask

app = Flask(__name__)


@app.get("/saude")
def saude() -> str:
    return "ok"
````

## tarefa-1 app/web.py

````
from flask import Flask, abort, request

from app import relatorios

app = Flask(__name__)


@app.get("/saude")
def saude() -> str:
    return "ok"


@app.get("/relatorios")
def relatorio() -> str:
    nome = request.args.get("nome", "mensal")
    try:
        return relatorios.carrega(nome)
    except KeyError:
        abort(404)
````

## tarefa-2 app/relatorios.py

````
"""Os relatorios que a equipe publica, gravados pelo job noturno em PASTA."""

from pathlib import Path

PASTA = Path("/srv/relatorios")


def carrega(nome: str) -> str:
    return (PASTA / nome).read_text(encoding="utf-8")
````
