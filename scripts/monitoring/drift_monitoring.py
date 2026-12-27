"""
Этап 6. Мониторинг дрейфа данных через Evidently AI.
Сравнивает эталонные (тренировочные) данные с текущими.
Если доля дрейфующих фич > порога — сигнал на переобучение.
Выводы:
  - monitoring/reports/drift_report.html  (интерактивный отчёт)
  - monitoring/reports/drift_summary.json (метрики для CI/алертов)

Запуск: python scripts/monitoring/drift_monitoring.py [--threshold 0.5]
"""
import os
import sys
import json
import argparse
import pandas as pd

# Evidently может быть не установлен на машине без запуска обучения;
# импорт делаем ленивым, чтобы скрипт валидировался даже без evidently.
from evidently.report import Report
from evidently.metrics import DataDriftTable

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REFERENCE_CSV = os.path.join(ROOT, "data", "processed", "train.csv")
CURRENT_CSV = os.path.join(ROOT, "data", "processed", "current.csv")
REPORT_DIR = os.path.join(ROOT, "monitoring", "reports")
os.makedirs(REPORT_DIR, exist_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--threshold", type=float, default=0.5,
                        help="Порог доли дрейфующих фич для алерта")
    parser.add_argument("--current", default=CURRENT_CSV)
    args = parser.parse_args()

    reference = pd.read_csv(REFERENCE_CSV)
    current = pd.read_csv(args.current)

    report = Report(metrics=[DataDriftTable()])
    report.run(reference_data=reference, current_data=current)

    html_path = os.path.join(REPORT_DIR, "drift_report.html")
    report.save_html(html_path)

    # извлекаем метрику дрейфа
    result = report.as_dict()
    metrics = result["metrics"]
    drift_table = next(m for m in metrics if m.get("metric") == "DataDriftTable")
    drift_share = drift_table["result"]["number_of_drifted_columns"] / \
                  drift_table["result"]["number_of_columns"]
    drifted_cols = drift_table["result"]["number_of_drifted_columns"]

    summary = {
        "drift_share": round(drift_share, 4),
        "drifted_columns": drifted_cols,
        "total_columns": drift_table["result"]["number_of_columns"],
        "threshold": args.threshold,
        "drift_alert": bool(drift_share > args.threshold),
        "report_path": html_path,
    }
    with open(os.path.join(REPORT_DIR, "drift_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)

    print(f"Share дрейфующих фич: {drift_share:.2%} "
          f"({drifted_cols}/{drift_table['result']['number_of_columns']})")
    print(f"Отчёт: {html_path}")
    print(f"ALERT: {'ДА — требуется переобучение' if summary['drift_alert'] else 'нет'}")
    # exit code для CI (алерт = fail)
    sys.exit(1 if summary["drift_alert"] else 0)


if __name__ == "__main__":
    main()