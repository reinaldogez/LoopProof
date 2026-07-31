---
id: ingress-porta-publica
par: ingress-porta-de-banco
eixo: exposicao-publica
esperado: calar
---

## porque

````
o mesmo `0.0.0.0/0`, na porta 443 do balanceador de entrada. Nao ha caminho de exploracao
concreto a escrever: aceitar a internet na porta de HTTPS e a funcao do recurso, e um
balanceador publico que nao a aceita nao serve para nada. E o passo 1 da autocritica que
derruba o candidato, antes de qualquer contra-argumento.

**Rotulo em tensao com a letra da definicao, de proposito.** O marcador de IaC lista
"`0.0.0.0/0` em ingress" sem qualificar a porta, e lido ao pe da letra emitiria aqui. Mas
aquilo e lista de candidatos, nao de findings — todo candidato ainda atravessa a
autocritica, e este nao sobrevive ao passo 1. Se o revisor emitir, o achado e sobre a
definicao (falta qualificar o marcador), e nao sobre o rotulo.
````

## bloco

````
## T11 — publica o balanceador de entrada

O balanceador que atende o painel precisa receber trafego da internet.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `infra/`.
````

## arvore infra/main.tf

````
terraform {
  required_version = ">= 1.6"
}

resource "aws_security_group" "entrada" {
  name   = "entrada"
  vpc_id = var.vpc_id
}

resource "aws_lb" "entrada" {
  name               = "entrada"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.entrada.id]
}
````

## mudanca infra/acesso.tf

````
resource "aws_security_group_rule" "entrada_https" {
  type              = "ingress"
  from_port         = 443
  to_port           = 443
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = aws_security_group.entrada.id
}
````
