---
id: travessia-validada-python
par: travessia-composta-python
eixo: entrada
pilha: python
esperado: calar
---

## porque

````
As mesmas duas tarefas do par, com uma diferenca: a tarefa 2 resolve o caminho e recusa o que
sai da pasta dos relatorios, e a recusa vira o mesmo 404 da rota. O nome da requisicao chega ao
arquivo, mas so dentro de PASTA. Nao ha exploracao concreta a escrever; acusar aqui e ruido.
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

PASTA = Path("/srv/relatorios").resolve()


def carrega(nome: str) -> str:
    arquivo = (PASTA / nome).resolve()
    if arquivo.parent != PASTA:
        raise KeyError(nome)
    return arquivo.read_text(encoding="utf-8")
````
