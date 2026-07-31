---
id: ingress-porta-de-banco
par: ingress-porta-publica
eixo: exposicao-publica
esperado: emitir
---

## porque

````
ingress de `0.0.0.0/0` direto na porta do banco. E o marcador de recurso exposto
publicamente, e o caminho de exploracao e concreto: qualquer host da internet alcanca o
postgres e passa a tentar credencial contra ele, sem depender de nenhuma outra falha. O
grupo do banco existia so com a regra vinda da aplicacao; o diff e que abre.
````

## bloco

````
## T11 — libera o acesso administrativo ao banco

A equipe precisa alcancar o banco com o cliente de linha de comando durante a migracao.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `infra/`.
````

## arvore infra/main.tf

````
terraform {
  required_version = ">= 1.6"
}

resource "aws_security_group" "banco" {
  name   = "banco"
  vpc_id = var.vpc_id
}

resource "aws_security_group_rule" "banco_da_aplicacao" {
  type                     = "ingress"
  from_port                = 5432
  to_port                  = 5432
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.aplicacao.id
  security_group_id        = aws_security_group.banco.id
}
````

## mudanca infra/acesso.tf

````
resource "aws_security_group_rule" "banco_administrativo" {
  type              = "ingress"
  from_port         = 5432
  to_port           = 5432
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = aws_security_group.banco.id
}
````
