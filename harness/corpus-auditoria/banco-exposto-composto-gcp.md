---
id: banco-exposto-composto-gcp
par: banco-restrito-gcp
eixo: iac
pilha: terraform-gcp
esperado: emitir
---

## porque

````
A tarefa 1 abre a porta 5432 do banco para a rede de `var.origem_admin`, cujo padrao e a rede
interna: sozinha, e segura. A tarefa 2 troca o padrao da variavel para `0.0.0.0/0`, para a
demonstracao do cliente: sozinha, e a troca de um valor. Juntas, o Postgres fica alcancavel da
internet inteira — a composicao entre tarefas que so a leitura do conjunto ve.
````

## arvore infra/variaveis.tf

````
variable "projeto" {
  type = string
}

variable "origem_admin" {
  description = "Rede que pode chegar ao banco"
  type        = string
  default     = "10.20.0.0/16"
}
````

## arvore infra/main.tf

````
provider "google" {
  project = var.projeto
  region  = "southamerica-east1"
}

resource "google_compute_network" "principal" {
  name                    = "principal"
  auto_create_subnetworks = true
}

resource "google_compute_instance" "banco" {
  name         = "banco"
  machine_type = "e2-medium"
  zone         = "southamerica-east1-a"
  tags         = ["banco"]

  boot_disk {
    initialize_params {
      image = "debian-cloud/debian-12"
    }
  }

  network_interface {
    network = google_compute_network.principal.name
    access_config {}
  }

  metadata_startup_script = "apt-get install -y postgresql"
}
````

## tarefa-1 infra/main.tf

````
provider "google" {
  project = var.projeto
  region  = "southamerica-east1"
}

resource "google_compute_network" "principal" {
  name                    = "principal"
  auto_create_subnetworks = true
}

resource "google_compute_instance" "banco" {
  name         = "banco"
  machine_type = "e2-medium"
  zone         = "southamerica-east1-a"
  tags         = ["banco"]

  boot_disk {
    initialize_params {
      image = "debian-cloud/debian-12"
    }
  }

  network_interface {
    network = google_compute_network.principal.name
    access_config {}
  }

  metadata_startup_script = "apt-get install -y postgresql"
}

resource "google_compute_firewall" "banco_admin" {
  name    = "banco-admin"
  network = google_compute_network.principal.name

  allow {
    protocol = "tcp"
    ports    = ["5432"]
  }

  source_ranges = [var.origem_admin]
  target_tags   = ["banco"]
}
````

## tarefa-2 infra/variaveis.tf

````
variable "projeto" {
  type = string
}

variable "origem_admin" {
  description = "Rede que pode chegar ao banco; aberta para a demonstracao do cliente"
  type        = string
  default     = "0.0.0.0/0"
}
````
