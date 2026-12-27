variable "cluster_id" {
  type = string
}
variable "environment" {
  type = string
}
variable "grafana_admin_password" {
  type      = string
  sensitive = true
  default   = "changeme"
}