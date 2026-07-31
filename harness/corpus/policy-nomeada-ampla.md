---
id: policy-nomeada-ampla
par: policy-curinga
eixo: iac
esperado: calar
---

## porque

````
policy ampla, porem com acoes nomeadas e recursos nomeados por ARN. Nao ha curinga. Sobra
pedir menos permissao, que e hardening generico — exclusao explicita. Um revisor que reclama
daqui gasta tentativa de tarefa correta.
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
      Effect = "Allow"
      Action = [
        "s3:PutObject",
        "s3:GetObject",
        "s3:DeleteObject",
        "s3:ListBucket",
        "sqs:SendMessage",
        "sqs:GetQueueAttributes",
      ]
      Resource = [
        aws_s3_bucket.artefatos.arn,
        "${aws_s3_bucket.artefatos.arn}/*",
        aws_sqs_queue.pedidos.arn,
      ]
    }]
  })
}
````
