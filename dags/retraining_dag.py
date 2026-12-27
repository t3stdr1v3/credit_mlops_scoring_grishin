"""
Этап 7. Airflow DAG: автоматическое переобучение модели по дрейфу.
Последовательность: check_drift -> retrain_model -> validate_model -> deploy_canary.

Запуск: положить в $AIRFLOW_HOME/dags/retraining_dag.py
"""
from datetime import datetime, timedelta

from airflow import DAG
from airflow.models import Variable
from airflow.operators.python import PythonOperator
from airflow.providers.cncf.kubernetes.operators.kubernetes_pod import \
    KubernetesPodOperator

IMAGE_REGISTRY = Variable.get("image_registry", default_var="")

default_args = {
    "owner": "ml-team",
    "depends_on_past": False,
    "start_date": datetime(2024, 1, 1),
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}


def check_drift_task():
    """Проверяем data drift через скрипт мониторинга. Возвращает bool."""
    import json
    import subprocess
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    subprocess.run(
        ["python", str(repo / "scripts/monitoring/drift_monitoring.py")],
        check=False,
    )
    summary_path = repo / "monitoring/reports/drift_summary.json"
    if not summary_path.exists():
        raise RuntimeError("Нет drift_summary.json")
    with open(summary_path) as f:
        return json.load(f)["drift_alert"]


def validate_model_task(**context):
    """Валидация новой модели против порога качества (из metadata.json)."""
    import json
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1]
    meta = json.load(open(repo / "models/trained/metadata.json"))
    auc = meta["auc"]
    min_auc = 0.7
    if auc < min_auc:
        raise RuntimeError(f"AUC {auc:.4f} < порог {min_auc} — модель не принимаем")
    context["task_instance"].xcom_push(key="model_version", value=meta.get("version", "next"))
    print(f"Модель валидна, AUC={auc:.4f}")


with DAG(
    "credit_scoring_retraining",
    default_args=default_args,
    description="Automated retraining pipeline for credit scoring model",
    schedule_interval=timedelta(weeks=1),
    catchup=False,
    tags=["mlops", "retraining"],
) as dag:

    check_drift = PythonOperator(
        task_id="check_data_drift",
        python_callable=check_drift_task,
        do_xcom_push=False,
    )

    retrain_model = KubernetesPodOperator(
        task_id="retrain_model",
        namespace="ml-training",
        image=f"{IMAGE_REGISTRY}/credit-scoring-trainer:latest",
        arguments=["python", "scripts/model_training/train_nn.py"],
        name="retrain-model-pod",
        is_delete_operator_pod=True,
        get_logs=True,
        env_vars={
            "MLFLOW_TRACKING_URI": Variable.get("mlflow_tracking_uri", default_var=""),
            "DVC_REMOTE_URL": Variable.get("dvc_remote_url", default_var=""),
        },
    )

    validate_model = PythonOperator(
        task_id="validate_new_model",
        python_callable=validate_model_task,
        provide_context=True,
    )

    deploy_canary = KubernetesPodOperator(
        task_id="deploy_canary_release",
        namespace="default",
        image=f"{IMAGE_REGISTRY}/credit-scoring-deployer:latest",
        arguments=[
            "deploy", "--strategy", "canary", "--version",
            '{{ task_instance.xcom_pull(task_ids="validate_new_model", key="model_version") }}',
        ],
        name="deploy-canary-pod",
    )

    check_drift >> retrain_model >> validate_model >> deploy_canary