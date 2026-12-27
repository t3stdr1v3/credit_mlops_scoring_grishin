#!/usr/bin/env bash
# Скрипт деплоя Kubernetes-манифестов + ожидание готовности
# Используется из CI/CD и локально.
set -euo pipefail

NAMESPACE="${1:-default}"

echo "==> Применяю манифесты приложения в namespace=${NAMESPACE}"
kubectl apply -f deployment/kubernetes/app/ -n "${NAMESPACE}"

echo "==> Ожидание rollout Deployment=credit-scoring-api"
kubectl rollout status deployment/credit-scoring-api -n "${NAMESPACE}" --timeout=300s

echo "==> Готово. Сервис:"
kubectl get svc,ingress -n "${NAMESPACE}" | grep credit-scoring