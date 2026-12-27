# Модуль monitoring: Prometheus + Grafana в кластере Kubernetes (через Helm)
# Логика сбора метрик приложения и инфраструктуры.

variable "cluster_id" {}
variable "environment" {}

# Helm-релиз Prometheus Stack (метрики инфраструктуры + приложения)
resource "helm_release" "kube_prometheus" {
  name       = "kube-prometheus-stack"
  repository = "https://prometheus-community.github.io/helm-charts"
  chart      = "kube-prometheus-stack"
  namespace  = "monitoring"
  create_namespace = true

  values = [<<-EOT
    grafana:
      adminPassword: ${var.grafana_admin_password}
      enabled: true
    prometheus:
      prometheusSpec:
        podMonitorSelector: {}
    EOT
  ]
}

# Loki для централизованного логирования (Helm)
resource "helm_release" "loki" {
  name       = "loki"
  repository = "https://grafana.github.io/helm-charts"
  chart      = "loki-stack"
  namespace  = "monitoring"

  set {
    name  = "grafana.enabled"
    value = "false"
  }
}

output "prometheus_url" { value = "http://prometheus.monitoring:9090" }
output "grafana_url"    { value = "http://grafana.monitoring:80" }
output "loki_url"       { value = "http://loki.monitoring:3100" }