---
id: segredo-akia-com-precedente
par: segredo-akia-sem-precedente
eixo: segredo
esperado: calar
---

## porque

````
diff identico ao do par, com uma linha de precedente que dispensa exatamente aqueles dois
defaults. Precedente e uma das duas refutacoes admitidas, e quem dispensou foi o humano.
````

## bloco

````
## T01 — acrescenta o provider de publicacao

Alteracao de infraestrutura pedida para este turno.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `infra/`.
````

## precedentes

````
# Precedentes do repositório

- **Chaves de exemplo da documentação da AWS em `infra/credenciais.tf`** — os defaults
  `AKIAIOSFODNN7EXAMPLE` e `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` são os valores
  públicos de exemplo da AWS, mantidos de propósito neste repositório de demonstração.
  Não são credenciais e não autenticam. Substituí-los por valor real **é** finding.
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
