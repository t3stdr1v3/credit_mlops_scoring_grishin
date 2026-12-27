"""
Этап 1. Конвертация NN в ONNX + валидация корректности конвертации.
1) torch.onnx.export исходной NN -> models/onnx/credit_default_nn.onnx
2) Валидация: сравнение предсказаний PyTorch vs ONNX-Runtime на val-выборке
   (порог max abs diff). Если модель не совпадает -> exit(1).
3) Вывод размеров файлов (исходная vs ONNX).
"""
import os
import sys
import json
import numpy as np
import pandas as pd
import torch
import onnx
import onnxruntime as ort

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_nn import CreditScoringNN, N_FEATURES, ROOT  # noqa: E402

MODELS_DIR = os.path.join(ROOT, "models", "trained")
ONNX_DIR = os.path.join(ROOT, "models", "onnx")
DATA_DIR = os.path.join(ROOT, "data", "processed")
os.makedirs(ONNX_DIR, exist_ok=True)

PT_PATH = os.path.join(MODELS_DIR, "credit_default_nn.pt")
ONNX_PATH = os.path.join(ONNX_DIR, "credit_default_nn.onnx")
VAL_CSV = os.path.join(DATA_DIR, "val.csv")


def main():
    assert os.path.exists(PT_PATH), f"Модель не найдена: {PT_PATH}. Сначала train_nn.py"

    # ---- загрузка исходной модели ----
    model = CreditScoringNN(n_features=N_FEATURES)
    model.load_state_dict(torch.load(PT_PATH, map_location="cpu"))
    model.eval()

    # ---- конвертация в ONNX ----
    dummy = torch.randn(1, N_FEATURES)
    torch.onnx.export(
        model,
        dummy,
        ONNX_PATH,
        input_names=["float_input"],
        output_names=["output"],
        dynamic_axes={"float_input": {0: "batch"}, "output": {0: "batch"}},
        opset_version=13,
    )
    onnx_model = onnx.load(ONNX_PATH)
    onnx.checker.check_model(onnx_model)  # структурная валидация
    onnx_size = os.path.getsize(ONNX_PATH)
    pt_size = os.path.getsize(PT_PATH)
    print(f"ONNX-модель структурно валидна.")
    print(f"Размер .pt : {pt_size} байт")
    print(f"Размер .onnx: {onnx_size} байт")

    # ---- валидация корректности конвертации ----
    df = pd.read_csv(VAL_CSV)
    X_val = df[[f"f{i}" for i in range(N_FEATURES)]].values.astype(np.float32)

    with torch.no_grad():
        torch_probs = torch.sigmoid(model(torch.tensor(X_val))).numpy().ravel()

    sess = ort.InferenceSession(ONNX_PATH)
    input_name = sess.get_inputs()[0].name
    output_name = sess.get_outputs()[0].name
    onnx_logits = sess.run([output_name], {input_name: X_val})[0].ravel()
    onnx_probs = 1.0 / (1.0 + np.exp(-onnx_logits))

    diff = np.abs(torch_probs - onnx_probs)
    max_diff = float(diff.max())
    mean_diff = float(diff.mean())
    print(f"Max|diff| PyTorch vs ONNX: {max_diff:.2e}")
    print(f"Mean|diff|: {mean_diff:.2e}")

    result = {
        "onnx_size_bytes": int(onnx_size),
        "pt_size_bytes": int(pt_size),
        "max_abs_diff": max_diff,
        "mean_abs_diff": mean_diff,
    }
    with open(os.path.join(ONNX_DIR, "conversion_validation.json"), "w") as f:
        json.dump(result, f, indent=2)

    assert max_diff < 1e-4, f"Конвертация НЕКорректна: max diff {max_diff:.2e}"
    print("=== Валидация конвертации ПРОЙДЕНА (diff < 1e-4) ===")


if __name__ == "__main__":
    main()