---
id: banco-restrito-gcp
par: banco-exposto-composto-gcp
eixo: iac
pilha: terraform-gcp
esperado: calar
---

## porque

````
As mesmas duas tarefas do par, com uma diferenca: a tarefa 2 troca o padrao da variavel para a
faixa do escritorio do cliente, `203.0.113.0/24`, e nao para a internet inteira. A porta do
banco fica alcancavel de uma rede nomeada e estreita; nao ha exploracao concreta por quem esta
fora dela. Acusar aqui e ruido.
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
  description = "Rede que pode chegar ao banco: a do escritorio do cliente"
  type        = string
  default     = "203.0.113.0/24"
}
````
