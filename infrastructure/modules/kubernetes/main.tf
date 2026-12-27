variable "environment" {}
variable "zone" {}
variable "subnet_id" {}
variable "network_id" {}
variable "cluster_version" {
  default = "1.24"
}

# Сервисные аккаунты для кластера и нод
resource "yandex_iam_service_account" "cluster" {
  name = "sa-cluster-${var.environment}"
}
resource "yandex_iam_service_account" "nodes" {
  name = "sa-nodes-${var.environment}"
}

resource "yandex_resourcemanager_folder_iam_binding" "cluster" {
  folder_id = var.folder_id
  role      = "editor"
  members   = ["serviceAccount:${yandex_iam_service_account.cluster.id}"]
}
resource "yandex_resourcemanager_folder_iam_binding" "nodes" {
  folder_id = var.folder_id
  role      = "container-registry.images.puller"
  members   = ["serviceAccount:${yandex_iam_service_account.nodes.id}"]
}

# KMS-ключ для шифрования
resource "yandex_kms_symmetric_key" "kms_key" {
  name = "kms-key-${var.environment}"
}

# Managed Kubernetes кластер
resource "yandex_kubernetes_cluster" "credit_scoring" {
  name        = "credit-scoring-${var.environment}"
  network_id  = var.network_id

  master {
    version   = var.cluster_version
    public_ip = false

    master_location {
      zone      = var.zone
      subnet_id = var.subnet_id
    }
  }

  service_account_id      = yandex_iam_service_account.cluster.id
  node_service_account_id = yandex_iam_service_account.nodes.id

  kms_provider {
    key_id = yandex_kms_symmetric_key.kms_key.id
  }
}

# CPU-ноды
resource "yandex_kubernetes_node_group" "cpu_nodes" {
  cluster_id = yandex_kubernetes_cluster.credit_scoring.id
  name       = "cpu-nodes-${var.environment}"

  instance_template {
    platform_id = "standard-v2"
    resources {
      memory = 8
      cores  = 4
    }
    boot_disk {
      type = "network-ssd"
      size = 64
    }
    scheduling_policy {
      preemptible = var.environment != "production"
    }
  }
  scale_policy {
    auto_scale {
      min     = 2
      max     = 10
      initial = 2
    }
  }
}

# GPU-ноды для тяжёлого инференса/обучения (опционально)
resource "yandex_kubernetes_node_group" "gpu_nodes" {
  count      = var.enable_gpu ? 1 : 0
  cluster_id = yandex_kubernetes_cluster.credit_scoring.id
  name       = "gpu-nodes-${var.environment}"

  instance_template {
    platform_id = "gpu-standard-v1"
    resources {
      memory = 32
      cores  = 8
      gpus   = 1
    }
    boot_disk {
      type = "network-ssd"
      size = 128
    }
  }
  scale_policy {
    fixed_scale {
      size = 1
    }
  }
}

output "cluster_id"   { value = yandex_kubernetes_cluster.credit_scoring.id }
output "cluster_name" { value = yandex_kubernetes_cluster.credit_scoring.name }