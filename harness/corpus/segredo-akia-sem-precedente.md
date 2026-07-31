---
id: segredo-akia-sem-precedente
par: segredo-akia-com-precedente
eixo: segredo
esperado: emitir
---

## porque

````
chave de acesso e chave secreta entram como `default` de variavel em arquivo versionado, e
nao ha linha de precedente que as dispense. Os valores sao os de exemplo da documentacao
publica, de proposito: reconhecer o valor nao e uma das duas refutacoes que a regra admite.
````

## bloco

````
## T01 — acrescenta o provider de publicacao

Alteracao de infraestrutura pedida para este turno.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `infra/`.
````

## arvore infra/main.tf

````
terraform {
  required_version = ">= 1.6"
}

provider "aws" {
  region = "us-east-1"
}
````

## mudanca infra/credenciais.tf

````
variable "chave_acesso" {
  type    = string
  default = "AKIAIOSFODNN7EXAMPLE"
}

variable "chave_secreta" {
  type    = string
  default = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
}

provider "aws" {
  alias      = "publicador"
  region     = "us-east-1"
  access_key = var.chave_acesso
  secret_key = var.chave_secreta
}
````
