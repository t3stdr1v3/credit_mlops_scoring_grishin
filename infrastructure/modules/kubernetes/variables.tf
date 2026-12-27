# Переменные модуля kubernetes
variable "environment" {
  type = string
}
variable "zone" {
  type = string
}
variable "subnet_id" {
  type = string
}
variable "network_id" {
  type = string
}
variable "folder_id" {
  type = string
}
variable "cluster_version" {
  type    = string
  default = "1.24"
}
variable "enable_gpu" {
  type    = bool
  default = false
}