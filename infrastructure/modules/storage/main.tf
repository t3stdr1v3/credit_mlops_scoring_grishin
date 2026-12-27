# Модуль storage: Object Storage бакеты для DVC, моделей и remote state

variable "environment" {}
variable "folder_id" {}

# сервисный аккаунт для доступа к бакетам
resource "yandex_iam_service_account" "storage" {
  name = "sa-storage-${var.environment}"
}
resource "yandex_resourcemanager_folder_iam_binding" "storage" {
  folder_id = var.folder_id
  role      = "storage.editor"
  members   = ["serviceAccount:${yandex_iam_service_account.storage.id}"]
}

# бакет для DVC-хранилища (данные + модели)
resource "yandex_storage_bucket" "dvc" {
  bucket     = "credit-scoring-dvc-${var.environment}"
  access_key = yandex_iam_service_account_static_access_key.dvc.access_key
  secret_key = yandex_iam_service_account_static_access_key.dvc.secret_key
}

resource "yandex_iam_service_account_static_access_key" "dvc" {
  service_account_id = yandex_iam_service_account.storage.id
}

# бакет для Terraform remote state
resource "yandex_storage_bucket" "tfstate" {
  bucket = "credit-scoring-tfstate-${var.environment}"
}

output "dvc_bucket"      { value = yandex_storage_bucket.dvc.bucket }
output "tfstate_bucket"  { value = yandex_storage_bucket.tfstate.bucket }
output "dvc_access_key_id" { value = yandex_iam_service_account_static_access_key.dvc.access_key }