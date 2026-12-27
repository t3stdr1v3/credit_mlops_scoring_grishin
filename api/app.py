"""
FastAPI-сервис инференса кредитного скоринга.
Загружает ONNX-модель и отдаёт /predict, /health, /metrics (для Prometheus).
Запуск: uvicorn api.app:app --host 0.0.0.0 --port 8000
"""
import os
import numpy as np
import onnxruntime as ort
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.getenv(
    "MODEL_PATH",
    os.path.join(ROOT, "models", "onnx", "credit_default_nn.onnx"),
)
N_FEATURES = int(os.getenv("N_FEATURES", "20"))

app = FastAPI(title="Credit Scoring API", version="1.0.0")

# Predictions counter / latency histogram
PREDICTIONS = Counter("scoring_predictions_total", "Total predictions")
DRIFT_ALERTS = Counter("scoring_drift_alerts_total", "Drift alert flags")
LATENCY = Histogram("scoring_request_duration_seconds", "Inference latency (s)")


class Features(BaseModel):
    features: list[float] = Field(..., min_length=N_FEATURES, max_length=N_FEATURES)


class Prediction(BaseModel):
    risk_score: float       # вероятность дефолта в (0,1)
    default: int            # 1 если риск > 0.5
    model: str


try:
    _sess = ort.InferenceSession(MODEL_PATH, providers=["CPUExecutionProvider"])
    _iname = _sess.get_inputs()[0].name
    _oname = _sess.get_outputs()[0].name
except Exception as e:  # pragma: no cover
    raise RuntimeError(f"Не удалось загрузить ONNX-модель {MODEL_PATH}: {e}")


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_PATH}


@app.post("/predict", response_model=Prediction)
def predict(body: Features):
    x = np.array(body.features, dtype=np.float32).reshape(1, -1)
    with LATENCY.time():
        logits = _sess.run([_oname], {_iname: x})[0][0]
    prob = float(1.0 / (1.0 + np.exp(-logits)))
    PREDICTIONS.inc()
    return Prediction(risk_score=round(prob, 6), default=int(prob > 0.5), model="onnx_int8")


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)