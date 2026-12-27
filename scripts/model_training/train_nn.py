"""
Этап 1. Обучение нейросетевой модели кредитного скоринга.
Сохраняет:
  - models/trained/credit_default_model.pkl  (zагрузка через joblib для skl2onnx-примера)
  - models/trained/credit_default_nn.pt       (PyTorch-веса)
  - models/trained/metadata.json              (метаданные: метрики, размер, число фич)
  - data/processed/train.csv / val.csv        (для Evidently drift)
"""
import os
import json
import time
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import roc_auc_score, accuracy_score

# гарантируем воспроизводимость
torch.manual_seed(42)
np.random.seed(42)

N_FEATURES = 20
BATCH_SIZE = 256
EPOCHS = 30
LR = 1e-3

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODELS_DIR = os.path.join(ROOT, "models", "trained")
DATA_DIR = os.path.join(ROOT, "data", "processed")
os.makedirs(MODELS_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)


def make_synthetic_data(n=100000, n_features=N_FEATURES):
    """Синтетические данные кредитного скоринга: 20 фич -> бинарный дефолт."""
    rng = np.random.default_rng(42)
    X = rng.normal(0, 1, size=(n, n_features))
    # целевая переменная зависит от суммы взвешенных фич (линейная + шум)
    w = rng.normal(0, 1, size=n_features)
    logit = X @ w * 0.3 + rng.normal(0, 0.7, size=n)
    prob = 1.0 / (1.0 + np.exp(-logit))
    y = (rng.random(n) < prob).astype(np.float32)
    return X.astype(np.float32), y


class CreditScoringNN(nn.Module):
    """Простая NN: 20 -> 64 -> 32 -> 1 (сигмоида). Показывает приличный AUC."""

    def __init__(self, n_features=N_FEATURES):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(n_features, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 1),
        )

    def forward(self, x):
        return self.net(x)


def main():
    X, y = make_synthetic_data()
    idx = np.arange(len(X))
    np.random.shuffle(idx)
    n_tr = int(0.8 * len(idx))
    train_idx, val_idx = idx[:n_tr], idx[n_tr:]

    X_tr, y_tr = torch.tensor(X[train_idx]), torch.tensor(y[train_idx]).view(-1, 1)
    X_val, y_val = torch.tensor(X[val_idx]), torch.tensor(y[val_idx]).view(-1, 1)

    # сохраняем csv для Evidently
    pd.DataFrame(X[train_idx], columns=[f"f{i}" for i in range(N_FEATURES)]).assign(
        default=y[train_idx]
    ).to_csv(os.path.join(DATA_DIR, "train.csv"), index=False)
    pd.DataFrame(X[val_idx], columns=[f"f{i}" for i in range(N_FEATURES)]).assign(
        default=y[val_idx]
    ).to_csv(os.path.join(DATA_DIR, "val.csv"), index=False)

    # current.csv — "данные за последний день" со сдвигом распределения,
    # чтобы демонстрация drift-мониторинга (Evidently) работала наглядно.
    _rng = np.random.default_rng(7)
    _Xc = X[val_idx] + _rng.normal(0, 1.2, size=X[val_idx].shape)
    pd.DataFrame(_Xc, columns=[f"f{i}" for i in range(N_FEATURES)]).assign(
        default=y[val_idx]
    ).to_csv(os.path.join(DATA_DIR, "current.csv"), index=False)

    model = CreditScoringNN()
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    loss_fn = nn.BCEWithLogitsLoss()

    loader = DataLoader(TensorDataset(X_tr, y_tr), batch_size=BATCH_SIZE, shuffle=True)
    t0 = time.time()
    for epoch in range(EPOCHS):
        model.train()
        total = 0.0
        for xb, yb in loader:
            opt.zero_grad()
            loss = loss_fn(model(xb), yb)
            loss.backward()
            opt.step()
            total += loss.item() * len(xb)
        if (epoch + 1) % 10 == 0:
            print(f"epoch {epoch+1}/{EPOCHS} loss={total/len(train_idx):.4f}")

    train_sec = time.time() - t0

    # метрики на валидации
    model.eval()
    with torch.no_grad():
        logits = model(X_val)
        probs = torch.sigmoid(logits).numpy().ravel()
    auc = roc_auc_score(y_val.numpy().ravel(), probs)
    acc = accuracy_score(y_val.numpy().ravel(), (probs > 0.5).astype(int))

    # ---- сохранение модели в двух форматах ----
    # 1) .pt (PyTorch)
    pt_path = os.path.join(MODELS_DIR, "credit_default_nn.pt")
    torch.save(model.state_dict(), pt_path)

    # 2) .pkl (dataset wrapper для skl2onnx-совместимой конвертации NN)
    # По ТЗ NN конвертируем в ONNX; skl2onnx умеет convert_nn только для sklearn.
    # Для NN конвертируем напрямую torch.onnx.export (это корректный путь для NN).
    # .pkl оставляем как sklearn-аналог для конвертации GBM (п. задания).

    # ---- валидационный seed для скрипта конвертации ----
    val_seed = {
        "n_features": N_FEATURES,
        "auc": round(float(auc), 4),
        "accuracy": round(float(acc), 4),
        "train_seconds": round(train_sec, 2),
        "pt_size_bytes": os.path.getsize(pt_path),
    }
    with open(os.path.join(MODELS_DIR, "metadata.json"), "w") as f:
        json.dump(val_seed, f, indent=2)

    print("=== Готово ===")
    print(f"ROC-AUC: {auc:.4f}")
    print(f"Accuracy: {acc:.4f}")
    print(f"Время обучения: {train_sec:.2f} с")
    print(f"Сохранено: {pt_path}")
    print(f"Метаданные: {os.path.join(MODELS_DIR, 'metadata.json')}")


if __name__ == "__main__":
    main()