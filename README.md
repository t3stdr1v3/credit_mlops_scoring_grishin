# Промышленное развертывание кредитной скоринговой системы

**Полный MLOps-цикл:** обучение NN → ONNX → оптимизация → контейнеризация →
Kubernetes → CI/CD → мониторинг → дрейф данных → автоматическое переобучение.

Проект по предмету «Автоматизация процессов доставки и развертывания моделей
машинного обучения» (Трек 2, итоговый проект PJ).

---

## ⚙️ 1. Обучение модели и подготовка к продакшену (Этап 1)

**Стек:** PyTorch NN → ONNX → ONNX Runtime, quantization int8.

NN-модель кредитного скоринга (20 признаков → вероятность дефолта).

```bash
pip install -r requirements.txt

# 1) Обучение NN + сохранение .pt / .pkl + метрик + train/val/current csv
python scripts/model_training/train_nn.py

# 2) Конвертация в ONNX + ВАЛИДАЦИЯ корректности конвертации
#    (сравнение предсказаний PyTorch vs ONNX, max diff < 1e-4)
python scripts/model_training/onnx_conversion.py

# 3) Quantization (int8 dynamic) — уменьшение размера + сравнение метрик
python scripts/model_training/quantize_model.py

# 4) Benchmark инференса на CPU (PyTorch vs ONNX FP32 vs ONNX INT8)
python scripts/model_training/benchmark.py
```

Результаты сохраняются в `models/onnx/*.json`:
- `conversion_validation.json` — max/mean diff PyTorch vs ONNX;
- `quantization_results.json` — размеры, AUC до/после, дельта;
- `benchmark_results.json` — время/пропускная способность.

> **Инференс-сервис (FastAPI):** `api/app.py` отдаёт `/predict`, `/health`,
> `/metrics` (формат Prometheus) и использует оптимизированную INT8-модель.

---

## ☁️ 2. Cloud Infrastructure as Code (Этап 2) — Terraform / Yandex Cloud

Модульная структура:

```
infrastructure/
├── modules/
│   ├── network/      # VPC, подсети, security groups
│   ├── kubernetes/   # Managed K8s (CPU+GPU ноды), автоскейлинг, KMS
│   ├── storage/      # Object Storage бакеты (DVC, remote state)
│   └── monitoring/   # Prometheus Stack + Loki (Helm)
├── environments/
│   ├── staging/      # preemptible-ноды
│   └── production/   # не-preemptible, GPU, KMS-шифрование
└── scripts/
```

Remote state — в Object Storage (`backend "s3"` с endpoint Yandex Cloud).

```bash
cd infrastructure/environments/staging
export YC_TOKEN=... YC_FOLDER_ID=... YC_ZONE=ru-central1-b
terraform init
terraform plan
terraform apply
```

---

## 🐳 3. Контейнеризация и Kubernetes (Этап 3)

**Docker:** многостадийная сборка (`builder` → `dvc` → `final`) в
`deployment/docker/Dockerfile`. Данные/модели тянутся через **DVC**,
runtime-образ минимальный. API порт `8000`.

**Kubernetes-манифесты** в `deployment/kubernetes/app/`:
- `deployment.yaml` — RollingUpdate + ресурсы + liveness/readiness + HPA (3–10 подов);
- `service-ingress.yaml` — Service (ClusterIP) + Ingress (TLS);
- `configmap.yaml` / `secret.yaml` — конфигурация и секреты.

```bash
# локальный тест API (без Kubernetes)
uvicorn api.app:app --reload
# деплой в кластер
./scripts/deployment/deploy.sh
```

---

## 🚀 4. CI/CD (Этап 4) — GitHub Actions

`multi-stage pipeline: build → test → deploy → monitor`:

| Workflow | Назначение |
|---|---|
| `ci-cd.yml` | build+test, security scan (pip-audit, Trivy), deploy staging → prod; авто-rollback при фейле |
| `canary-release.yml` | Canary-релиз: 10% трафика → наблюдение → 100% (Istio) |
| `rollback.yml` | Автоматический откат к предыдущей версии |

Секреты: `REGISTRY_*`, `KUBECONFIG`.

---

## 📊 5. Мониторинг и observability (Этап 5)

- **Prometheus** — `monitoring/prometheus/` (`prometheus.yml` + алерты `alerts/rules.yml`);
- **Grafana** — dashboard `monitoring/grafana/credit-scoring-dashboard.json`
  (PPS, p95 latency, availability, drift gauge, CPU);
- **Loki** — централизованное логирование (`monitoring/loki/`);
- **Алертинг** — `api-down`, `high-latency`, `traffic-anomaly`, `high-node-cpu`,
  `data-drift` (Alertmanager);
- **Runbook** — `docs/RUNBOOK.md`.

Установка в кластер: модуль `monitoring` (Helm) или
`kubectl apply -f deployment/kubernetes/monitoring/`.

---

## 🧊 6. Мониторинг дрифта (Этап 6) — Evidently AI

`scripts/monitoring/drift_monitoring.py` — сравнение `train.csv` (эталон) с
`current.csv` (текущие данные дня). При доле дрейфующих фич > порога (по умолчанию
0.5) скрипт возвращает ненулевой код → триггер переобучения.

```bash
python scripts/monitoring/drift_monitoring.py --threshold 0.5
```

Артефакты: `monitoring/reports/drift_report.html` + `drift_summary.json`.

> Тестовые данные обучаются со сдвигом распределения, поэтому демо дрейфа
> срабатывает наглядно.

---

## 🔄 7. Автоматическое переобучение (Этап 7) — Airflow

`dags/retraining_dag.py`:

```
check_data_drift → retrain_model → validate_new_model → deploy_canary_release
```

- `check_data_drift` — запускает Evidently-скрипт;
- `retrain_model` — KubernetesPodOperator (образ `credit-scoring-trainer`);
- `validate_new_model` — порог AUC ≥ 0.7;
- `deploy_canary_release` — канареечный деплой новой версии.

---

## 🧪 Тесты

```bash
python -m pytest tests/ -v
```

---

## 🎯 Итог по этапам и баллам

| Этап | Файлы | Баллы |
|---|---|---|
| 1. Модель (ONNX/quant/benchmark) | `scripts/model_training/*` | 5 |
| 2. Cloud Terraform | `infrastructure/**` | 7 |
| 3. Docker + K8s | `deployment/**` | 8 |
| 4. CI/CD | `.github/workflows/*` | 5 |
| 5. Мониторинг | `monitoring/**`, `docs/RUNBOOK.md` | 8 |
| 6. Дрифт (Evidently) | `scripts/monitoring/drift_monitoring.py` | 7 |
| 7. Переобучение | `dags/retraining_dag.py` | 5 |
| Документация | `README.md` | 5 |
| **Итого** | | **50** |