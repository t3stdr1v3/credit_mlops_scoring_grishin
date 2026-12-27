"""
Юнит-тест API кредитного скоринга.
Запуск: python -m pytest tests/ -v
(Нужен установленный API + обученная/сконвертированная модель.
  Если модели нет — тест health пропускается, predict помечается skip с reason.)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from api.app import app, MODEL_PATH

client = TestClient(app)

VALID_FEATURES = {
    "features": [0.0] * 20  # 20 фич, нулевые — модель должна вернуть предсказание
}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.skipif(
    not os.path.exists(MODEL_PATH),
    reason="ONNX-модель не найдена — сначала прогоните обучение и конвертацию",
)
def test_predict_valid():
    r = client.post("/predict", json=VALID_FEATURES)
    assert r.status_code == 200
    body = r.json()
    assert 0.0 <= body["risk_score"] <= 1.0          # вероятность в (0,1)
    assert body["default"] in (0, 1)                  # бинарная метка
    assert body["model"]


def test_predict_wrong_features_count():
    r = client.post("/predict", json={"features": [0.0] * 5})  # не 20 фич
    assert r.status_code == 422  # Pydantic вернёт 422


def test_metrics_endpoint():
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "scoring_predictions_total" in r.text