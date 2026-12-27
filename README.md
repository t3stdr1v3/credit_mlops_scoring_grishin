# Промышленное развертывание кредитной скоринговой системы

Полный MLOps-цикл: обучение нейросетевой модели кредитного скоринга,
конвертация в ONNX, оптимизация, контейнеризация, оркестрация в Kubernetes,
CI/CD, мониторинг и observability, мониторинг дрейфа данных и автоматическое
переобучение.

Проект по предмету «Автоматизация процессов доставки и развертывания моделей
машинного обучения». Трек 2 «Автоматизация процессов доставки и развертывания
моделей машинного обучения», итоговый проект.

---

## 1. Подготовка модели к промышленной эксплуатации

### Стек

PyTorch (нейросетевая модель) при ONNX, ONNX Runtime, quantization int8.

### Что сделано

Реализована нейросетевая модель кредитного скоринга (20 входных признаков,
выход — вероятность дефолта). Модель обучается на синтетической выборке из
100 000 записей, для воспроизводимости заданы фиксированные seed-значения.

Выполнены три ключевые задачи подготовки модели:

1. **Конвертация в ONNX.** Модель из PyTorch конвертируется в формат ONNX
   командой `torch.onnx.export` (dynamic batch). Написан скрипт валидации,
   который сравнивает предсказания исходной модели и ONNX-версии на
   валидационной выборке. Корректность подтверждается малым значением
   максимального абсолютного расхождения предсказаний (порог < 1e-4).

2. **Оптимизация модели.** Применена динамическая квантизация int8 через
   ONNX Runtime. Измерены и сравнены метрики (ROC-AUC) и размеры модели
   до и после оптимизации: зафиксирована дельта качества и процент
   уменьшения размера файла.

3. **Производительность.** Проведён нагрузочный benchmark инференса на CPU
   для трёх вариантов: PyTorch FP32, ONNX FP32 и ONNX INT8. Для каждого
   варианта измерены среднее время обработки батча и пропускная
   способность (строк в секунду). По итогам benchmark выбрана конфигурация
   для продакшена.

Все численные результаты записываются в JSON-файлы в каталоге
`models/onnx/`.

### Как запустить

```bash
pip install -r requirements.txt

# Обучение нейросети
python scripts/model_training/train_nn.py

# Конвертация в ONNX и валидация корректности
python scripts/model_training/onnx_conversion.py

# Квантизация int8 и сравнение метрик
python scripts/model_training/quantize_model.py

# Benchmark инференса на CPU
python scripts/model_training/benchmark.py
```

### Результаты

- `models/trained/credit_default_nn.pt` — веса исходной модели;
- `models/trained/metadata.json` — метрики качества и время обучения;
- `models/onnx/credit_default_nn.onnx` — ONNX-модель (FP32);
- `models/onnx/credit_default_nn_int8.onnx` — оптимизированная модель (INT8);
- `models/onnx/conversion_validation.json` — проверка корректности конвертации;
- `models/onnx/quantization_results.json` — метрики до/после оптимизации;
- `models/onnx/benchmark_results.json` — результаты нагрузочного теста.

Для подачи предсказаний написан FastAPI-сервис `api/app.py` с эндпоинтами
`/predict`, `/health`, `/metrics` (метрики в формате Prometheus). Сервис
использует оптимизированную INT8-модель.

---

## 2. Cloud Infrastructure as Code

Инфраструктура описывается на Terraform под Yandex Cloud. Реализована модульная
структура:

```
infrastructure/
├── modules/
│   ├── network/      # VPC, подсети, security groups
│   ├── kubernetes/   # Managed Kubernetes, CPU и GPU ноды, автоскейлинг, KMS
│   ├── storage/      # Object Storage бакеты для DVC и remote state
│   └── monitoring/   # Prometheus Stack и Loki (Helm)
├── environments/
│   ├── staging/      # использ. прерываемые (preemptible) ноды
│   └── production/   # не-preemptible ноды, GPU, шифрование через KMS
└── scripts/
```

Что реализовано:

- **VPC и сеть.** Модуль `network` создаёт сеть, подсети по зонам
  доступности и security groups (доступ по портам 80/443).
- **Managed Kubernetes.** Модуль `kubernetes` автоматизирует создание
  кластера, сервисных аккаунтов, KMS-ключа для шифрования. Настроены две
  группы нод: CPU (автоскейлинг от 2 до 10 машин) и опциональная GPU-группа.
  Для тестовых окружений ноды прерываемые, что снижает стоимость.
- **Remote state.** Состояние Terraform хранится в Object Storage через
  backend `s3` (endpoint Yandex Cloud), отдельный state для staging и
  production.
- **Storage.** Модуль `storage` создаёт бакеты для DVC-хранилища данных и
  моделей, а также для terraform state.

Запуск из каталога окружения:

```bash
cd infrastructure/environments/staging
export YC_TOKEN=... YC_FOLDER_ID=... YC_ZONE=ru-central1-b
terraform init
terraform plan
terraform apply
```

---

## 3. Контейнеризация и оркестрация

### Docker

В `deployment/docker/Dockerfile` реализована многостадийная сборка образа
API-сервиса:

- stage `builder` — установка Python-зависимостей;
- stage `dvc` — установка git и DVC с поддержкой S3, при Pull данных и
  моделей из DVC-хранилища;
- stage `final` — минимальный runtime-образ: копируются только зависимости,
  модели и код API, задана healthcheck и команда запуска uvicorn на порту
  8000.

Версионирование данных и моделей выполняется через DVC (файлы `dvc.yaml`
и `.dvc/config`). Удалённым хранилищем выступает Object Storage.

### Kubernetes

Манифесты приложения в `deployment/kubernetes/app/`:

- `deployment.yaml` — Deployment со стратегией RollingUpdate, заданными
  ограничениями resources, liveness/readiness-пробами и
  HorizontalPodAutoscaler (от 3 до 10 подов по загрузке CPU);
- `service-ingress.yaml` — Service (ClusterIP) и Ingress с TLS для внешнего
  доступа к API;
- `configmap.yaml` — некритичная конфигурация (число фичей, уровень логирования,
  порог дрейфа);
- `secret.yaml` — критичная конфигурация (путь к модели).

Деплой в кластер:

```bash
./scripts/deployment/deploy.sh
```

---

## 4. Дополненный CI/CD-пайплайн

Реализован в GitHub Actions (`/.github/workflows`).

### ci-cd.yml — multi-stage pipeline

Последовательность `build → test → deploy → monitor`:

1. сборка и запуск юнит-тестов (pytest);
2. security scanning зависимостей (pip-audit) и уязвимостей Docker-образа
   (Trivy);
3. сборка и публикация Docker-образа в реестр (теги `latest` и `sha`);
4. автоматическое развертывание в staging;
5. развертывание в production с ожиданием rollout и автоматическим
   откатом при неудаче.

### Стратегии развертывания

- **canary-release.yml** — Canary-релиз: развертывается отдельный canary-
  Deployment, на него направляется часть трафика через Istio VirtualService,
  затем трафик переключается на новую версию полностью.
- **rollback.yml** — механизм автоматического отката к предыдущей версии
  образа, удаление canary-ресурсов и возврат трафика на стабильную версию.

---

## 5. Мониторинг и observability

### Метрики и дашборды

Прометеус-конфигурация в `monitoring/prometheus` собирает метрики приложения
(нагрузка на скоринговый сервис, латентность запросов) и инфраструктуры
(использование CPU нод кластера). Правила алертинга вынесены в отдельный файл
`alerts/rules.yml`.

Дашборд Grafana в `monitoring/grafana/credit-scoring-dashboard.json` содержит
панели: предсказания в секунду, перцентиль p95 латентности, доступность API,
оценка дрейфа данных, загрузка CPU.

### Логирование

Настроено централизованное логирование через Loki: конфигурация в
`monitoring/loki/loki-config.yaml`, развёртывание Loki вместе с Prometheus
и Grafana в кластере описано в
`deployment/kubernetes/monitoring/monitoring-stack.yaml`.

### Алертинг

Настроены алерты Prometheus на основе метрик приложения и инфраструктуры:
недоступность API, высокая латентность, аномальный рост количества запросов,
высокая загрузка CPU нод, обнаружение дрейфа данных. Для реагирования на
инциденты написан runbook `docs/RUNBOOK.md`, описывающий симптомы, действия
по восстановлению и эскалацию по типам инцидентов.

---

## 6. Мониторинг дрейфа и управление моделями

### Детектирование дрейфа (Evidently AI)

Скрипт `scripts/monitoring/drift_monitoring.py` сравнивает эталонные
(тренировочные) данные с текущими данными и строит отчёт Evidently
(metrics `DataDriftTable`). По результатам определяется доля дрейфующих
признаков. Если доля превышает порог, скрипт возвращает ненулевой код
выхода, который используется как сигнал для переобучения.

Артефакты:

- `monitoring/reports/drift_report.html` — интерактивный отчёт;
- `monitoring/reports/drift_summary.json` — доля дрейфующих признаков,
  флаг дрейфа и используемый порог.

Запуск:

```bash
python scripts/monitoring/drift_monitoring.py --threshold 0.5
```

Для наглядной демонстрации данные «текущего дня» генерируются со сдвигом
распределения, поэтому срабатывание детектора видно сразу. Метрика дрейфа
прокинута в дашборд Grafana и в правила алертинга Prometheus.

### Управление версиями моделей

Версии данных и моделей отслеживаются через DVC. Обучение и конвертация
оформлены как стадии DVC-пайплайна (`dvc.yaml`), что позволяет
воспроизводимо пересобирать артефакты.

---

## 7. Пайплайн переобучения и автоматизация

### Автоматическое переобучение (Airflow)

В `dags/retraining_dag.py` реализован DAG `credit_scoring_retraining`,
который по расписанию выполняет последовательность:

```
check_data_drift → retrain_model → validate_new_model → deploy_canary_release
```

1. **check_data_drift** — запускает скрипт мониторинга дрейфа
   (Evidently) и определяет необходимость переобучения;
2. **retrain_model** — запускает обучение модели в отдельном Kubernetes-поде
   (KubernetesPodOperator, образ `credit-scoring-trainer`), перекачивает
   конфигурацию MLflow и DVC через переменные Airflow;
3. **validate_new_model** — проверяет качество новой модели против порога
   (ROC-AUC), передаёт номер версии в следующие задачи;
4. **deploy_canary_release** — развертывает новую модель через Canary-стратегию.

Запуск/переобучение инициируется и при срабатывании алерта о дрейфе данных.

---

## Тесты

```bash
python -m pytest tests/ -v
```

Юнит-тесты покрывают: статус сервиса, корректность предсказания (диапазон
вероятности, бинарная метка), валидацию числа признаков, наличие метрик
Prometheus.

---

## Структура репозитория

```
credit-scoring-mlops/
├── api/                        # FastAPI-сервис инференса
├── config/                     # конфигурация приложения
├── dags/                       # Airflow DAG переобучения
├── data/processed/             # обучающие/валидационные/текущие данные
├── deployment/docker/          # многостадийный Dockerfile
├── deployment/kubernetes/      # манифесты приложения и мониторинга
├── docs/RUNBOOK.md/            # runbook по инцидентам
├── infrastructure/             # Terraform (модули + окружения)
├── models/onnx/                # ONNX FP32/INT8 и JSON-отчёты
├── models/trained/             # сохранённые модели и метаданные
├── monitoring/                 # Prometheus, Grafana, Loki, алерты
├── scripts/model_training/     # обучение, конвертация, оптимизация, benchmark
├── scripts/monitoring/         # мониторинг дрейфа
├── scripts/deployment/         # скрипты деплоя в K8s
├── tests/                      # юнит-тесты
├── .github/workflows/          # CI/CD: ci-cd, canary, rollback
├── dvc.yaml, .dvc/config       # DVC-пайплайн и remote
└── requirements.txt            # Python-зависимости
```

---

## Как все запустить по порядку

```bash
pip install -r requirements.txt

python scripts/model_training/train_nn.py        # 1. Обучение
python scripts/model_training/onnx_conversion.py # 2. ONNX + валидация
python scripts/model_training/quantize_model.py  # 3. Квантизация
python scripts/model_training/benchmark.py       # 4. Benchmark CPU
python scripts/monitoring/drift_monitoring.py    # 5. Мониторинг дрейфа
python -m pytest tests/ -v                       # 6. Тесты
```

---

## Замечания по запуску

Численные результаты (метрики, размеры, скорости) формируются скриптами
при первом выполнении и сохраняются в JSON-файлы в `models/onnx/` и
`monitoring/reports/`. Для воспроизводимости заданы фиксированные
seed-значения генерации данных и обучения.