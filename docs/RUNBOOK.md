# Runbook реагирования на инциденты — Credit Scoring MLOps

## Общие принципы
- Severity: `critical` (сервис недоступен / дрейф) → реагировать немедленно;
  `warning` (деградация) → в течение рабочего дня.
- Источники алертов: Prometheus + Alertmanager, локи/ELK, dashboards Evidently.
- Каналы оповещения: TiMe/Mattermost-канал `#mlops-alerts`, почта дежурного.

---

## Инцидент 1: API Down (`ApiDown`)
**Симптом:** алерт `up{job="credit-scoring-api"} == 0`.
**Действия:**
1. Проверить поды: `kubectl get pods -n default | grep credit-scoring`
2. Смотреть логи: `kubectl logs -n default -l app=credit-scoring --tail=200`
3. Если под в `CrashLoopBackOff` — проверить `kubectl describe pod`.
4. При нехватке ресурсов — расширить HPA / ноды.
5. Если недоступен весь кластер — `kubectl get nodes`, проверить ноды.
**Эскалация:** DevOps/платформа, если не восстановили за 15 минут.
**Резолюция:** починка → наблюдать метрики 30 мин → закрыть инцидент.

---

## Инцидент 2: Высокая латентность (p95 > 500мс)
**Действия:**
1. `kubectl top pods -n default` — проверить CPU/mem у API-подов.
2. Проверить кол-во реплик HPA: `kubectl get hpa credit-scoring-api-hpa`.
3. Если ноды упираются — увеличить maxReplicas или power нод (Terraform).
4. Проверить не "тяжёлый" ли калибр (FP32 вместо INT8) — переключить на OPTIMIZED ONNX.
5. При регрессии — запустить `rollback.yml` workflow.

---

## Инцидент 3: Data Drift (дрейф входа/концепта)
**Симптом:** алерт `evidently_drift_score > 0.5`, dashboard Evidently красный.
**Действия:**
1. Смотреть отчёт: `monitoring/reports/drift_report.html` (или S3: `dvc pull`).
2. Определить какие фичи дрейфуют (DataDriftTable по фичам).
3. Если концепт-дрейф → запустить `retrain` Airflow DAG.
4. Валидировать новую модель (AUC >= порога в `metadata.json`).
5. Canary-деплой новой версии → постепенно 10% → 100%.
6. При деградации метрик — rollback на стабильную версию.

---

## Контакты и эскалация
| Роль | Контакт |
|---|---|
| ML-дежурный | @ml-oncall |
| DevOps | @devops-team |
| Владелец модели | @ti.grishin |

Runbook хранится: `docs/RUNBOOK.md` (зеркало).