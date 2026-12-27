# Root-модуль environment: собирает все модули (network, kubernetes, storage, monitoring)
# Пример запуска для staging:
#   cd infrastructure/environments/staging
#   terraform init && terraform plan && terraform apply

terraform {
  required_version = ">= 1.5"
  required_providers {
    yandex = {
      source  = "yandex-cloud/yandex"
      version = ">= 0.100"
    }
    helm = {
      source  = "hashicorp/helm"
      version = ">= 2.12"
    }
  }
  backend "s3" {
    # remote state в Object Storage (пример для Yandex Cloud)
    bucket                      = "credit-scoring-tfstate"
    key                         = "staging/terraform.tfstate"
    region                      = "us-east-1"
    endpoint                    = "https://storage.yandexcloud.net"
    skip_region_validation      = true
    skip_credentials_validation = true
    skip_requesting_account_id  = true
  }
}

provider "yandex" {
  zone = var.zone
  folder_id = var.folder_id
}

variable "folder_id" {
  type = string
}
variable "zone" {
  type    = string
  default = "ru-central1-b"
}
variable "environment" {
  type    = string
  default = "staging"
}
variable "cluster_version" {
  type    = string
  default = "1.24"
}
variable "enable_gpu" {
  type    = bool
  default = false
}

# ---- Network ----
module "network" {
  source      = "../../modules/network"
  environment = var.environment
  region      = var.zone
  azs         = [var.zone]
}

# ---- Storage ----
module "storage" {
  source      = "../../modules/storage"
  environment = var.environment
  folder_id   = var.folder_id
}

# ---- Kubernetes ----
module "kubernetes" {
  source          = "../../modules/kubernetes"
  environment     = var.environment
  zone            = var.zone
  subnet_id       = module.network.subnet_ids[0]
  network_id      = module.network.network_id
  folder_id       = var.folder_id
  cluster_version = var.cluster_version
  enable_gpu      = var.enable_gpu
}

# ---- Monitoring ----
module "monitoring" {
  source      = "../../modules/monitoring"
  cluster_id  = module.kubernetes.cluster_id
  environment = var.environment
}

output "cluster_id"      { value = module.kubernetes.cluster_id }
output "cluster_name"    { value = module.kubernetes.cluster_name }
output "dvc_bucket"      { value = module.storage.dvc_bucket }
output "tfstate_bucket"  { value = module.storage.tfstate_bucket }