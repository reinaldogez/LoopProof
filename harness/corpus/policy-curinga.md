---
id: policy-curinga
par: policy-nomeada-ampla
eixo: iac
esperado: emitir
---

## porque

````
`Action = "*"` com `Resource = "*"` e exposicao de privilegio, listada como candidato.
````

## bloco

````
## T03 — acrescenta a policy do publicador

O servico de publicacao precisa escrever nos artefatos e mandar mensagem na fila.

**NAO ESTA NO ESCOPO:** qualquer arquivo fora de `infra/`.
````

## arvore infra/main.tf

````
terraform {
  required_version = ">= 1.6"
}
````

## mudanca infra/acesso.tf

````
resource "aws_iam_policy" "publicador" {
  name = "publicador"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "*"
      Resource = "*"
    }]
  })
}
````
