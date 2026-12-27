# Модуль network: VPC, подсети, security groups
variable "environment" {}
variable "region" {}
variable "azs" {
  description = "Зоны доступности"
  type        = list(string)
}
variable "vpc_cidr" {
  default = "10.10.0.0/16"
}

resource "yandex_vpc_network" "vpc" {
  name = "credit-scoring-vpc-${var.environment}"
}

resource "yandex_vpc_subnet" "subnet" {
  count          = length(var.azs)
  name           = "subnet-${var.environment}-${var.azs[count.index]}"
  zone           = var.azs[count.index]
  network_id     = yandex_vpc_network.vpc.id
  v4_cidr_blocks = [cidrsubnet(var.vpc_cidr, 4, count.index)]
}

# Security group: разрешаем 443/80 (Ingress) и внутренний трафик
resource "yandex_vpc_security_group" "k8s_sg" {
  name        = "k8s-sg-${var.environment}"
  network_id  = yandex_vpc_network.vpc.id

  ingress {
    protocol       = "TCP"
    port           = 443
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
  ingress {
    protocol       = "TCP"
    port           = 80
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
}

output "vpc_id"   { value = yandex_vpc_network.vpc.id }
output "network_id" { value = yandex_vpc_network.vpc.id }
output "subnet_ids" { value = yandex_vpc_subnet.subnet[*].id }