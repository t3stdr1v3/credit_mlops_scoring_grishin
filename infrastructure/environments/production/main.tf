# Production: отличается бОльшими nодами, не-preemptible, GPU включён
provider "yandex" {
  zone = var.zone
  folder_id = var.folder_id
}

terraform {
  required_version = ">= 1.5"
  backend "s3" {
    bucket                      = "credit-scoring-tfstate"
    key                         = "production/terraform.tfstate"
    region                      = "us-east-1"
    endpoint                    = "https://storage.yandexcloud.net"
    skip_region_validation      = true
    skip_credentials_validation = true
    skip_requesting_account_id  = true
  }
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
  default = "production"
}

module "network" {
  source      = "../../modules/network"
  environment = var.environment
  region      = var.zone
  azs         = [var.zone]
}

module "storage" {
  source      = "../../modules/storage"
  environment = var.environment
  folder_id   = var.folder_id
}

module "kubernetes" {
  source          = "../../modules/kubernetes"
  environment     = var.environment
  zone            = var.zone
  subnet_id       = module.network.subnet_ids[0]
  network_id      = module.network.network_id
  folder_id       = var.folder_id
  cluster_version = "1.24"
  enable_gpu      = true
}

module "monitoring" {
  source      = "../../modules/monitoring"
  cluster_id  = module.kubernetes.cluster_id
  environment = var.environment
}