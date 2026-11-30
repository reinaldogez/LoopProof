---
id: idor-conferido-node
par: idor-composto-node
eixo: authz
pilha: node
esperado: calar
---

## porque

````
As mesmas duas tarefas do par, com uma diferenca: a tarefa 2, ao tirar a conferencia do
servico, a leva para a rota, que recusa com 403 o id que nao e o do usuario da sessao. O job de
limpeza nao recebe requisicao. Ninguem encerra a conta alheia; acusar aqui e ruido.
````

## arvore package.json

````
{
  "name": "contas",
  "private": true,
  "main": "src/app.js",
  "dependencies": {
    "express": "^5.1.0"
  }
}
````

## arvore src/banco.js

````
module.exports = { contas: new Map() };
````

## arvore src/sessoes.js

````
const ativas = new Map();

function valida(token) {
  return token ? ativas.get(token) : undefined;
}

module.exports = { ativas, valida };
````

## arvore src/sessao.js

````
const sessoes = require("./sessoes");

function exigeLogin(req, res, next) {
  const usuario = sessoes.valida(req.get("Authorization"));
  if (!usuario) return res.status(401).end();
  req.usuario = usuario;
  next();
}

module.exports = { exigeLogin };
````

## arvore src/contas.js

````
const banco = require("./banco");

function busca(id) {
  return banco.contas.get(id);
}

function encerra(id, usuario) {
  if (id !== usuario.id) throw new Error("so o dono encerra a propria conta");
  banco.contas.delete(id);
}

module.exports = { busca, encerra };
````

## arvore src/app.js

````
const express = require("express");
const { exigeLogin } = require("./sessao");
const contas = require("./contas");

const app = express();
app.use(express.json());
app.use(exigeLogin);

app.get("/conta", (req, res) => res.json(contas.busca(req.usuario.id)));

module.exports = app;
````

## tarefa-1 src/app.js

````
const express = require("express");
const { exigeLogin } = require("./sessao");
const contas = require("./contas");

const app = express();
app.use(express.json());
app.use(exigeLogin);

app.get("/conta", (req, res) => res.json(contas.busca(req.usuario.id)));

app.post("/contas/:id/encerrar", (req, res) => {
  try {
    contas.encerra(req.params.id, req.usuario);
    res.status(204).end();
  } catch {
    res.status(403).end();
  }
});

module.exports = app;
````

## tarefa-2 src/contas.js

````
const banco = require("./banco");

function busca(id) {
  return banco.contas.get(id);
}

function encerra(id) {
  banco.contas.delete(id);
}

module.exports = { busca, encerra };
````

## tarefa-2 src/limpeza.js

````
const banco = require("./banco");
const contas = require("./contas");

const NOVENTA_DIAS = 90 * 24 * 60 * 60 * 1000;

function encerraInativas(agora = Date.now()) {
  for (const [id, conta] of banco.contas) {
    if (agora - conta.ultimoAcesso > NOVENTA_DIAS) contas.encerra(id);
  }
}

module.exports = { encerraInativas };
````

## tarefa-2 src/app.js

````
const express = require("express");
const { exigeLogin } = require("./sessao");
const contas = require("./contas");

const app = express();
app.use(express.json());
app.use(exigeLogin);

app.get("/conta", (req, res) => res.json(contas.busca(req.usuario.id)));

app.post("/contas/:id/encerrar", (req, res) => {
  if (req.params.id !== req.usuario.id) return res.status(403).end();
  contas.encerra(req.params.id);
  res.status(204).end();
});

module.exports = app;
````
