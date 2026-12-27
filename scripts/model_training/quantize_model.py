"""
Этап 1. Оптимизация модели: quantization (int8 dynamic) ONNX-модели.
Применён quantization для уменьшения размера модели.
Сравниваются:
  - размеры (float32 vs int8 quantized)
  - метрики (ROC-AUC) до/после
  - качество (max diff предсказаний)
"""
import os
import sys
import json
import numpy as np
import pandas as pd
import onnx
import onnxruntime as ort
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_nn import N_FEATURES, ROOT  # noqa: E402

ONNX_DIR = os.path.join(ROOT, "models", "onnx")
DATA_DIR = os.path.join(ROOT, "data", "processed")
ONNX_PATH = os.path.join(ONNX_DIR, "credit_default_nn.onnx")
ONNX_QUANT_PATH = os.path.join(ONNX_DIR, "credit_default_nn_int8.onnx")


def infer(onnx_path, X):
    sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    iname = sess.get_inputs()[0].name
    oname = sess.get_outputs()[0].name
    logits = sess.run([oname], {iname: X})[0].ravel()
    return 1.0 / (1.0 + np.exp(-logits))


def main():
    assert os.path.exists(ONNX_PATH), "Сначала onnx_conversion.py"
    df = pd.read_csv(os.path.join(DATA_DIR, "val.csv"))
    X_val = df[[f"f{i}" for i in range(N_FEATURES)]].values.astype(np.float32)
    y_val = df["default"].values

    # ---- quantization int8 (dynamic) ----
    from onnxruntime.quantization import quantize_dynamic, QuantType

    quantize_dynamic(
        ONNX_PATH,
        ONNX_QUANT_PATH,
        weight_type=QuantType.QInt8,
    )
    size_fp32 = os.path.getsize(ONNX_PATH)
    size_int8 = os.path.getsize(ONNX_QUANT_PATH)

    # ---- метрики до/после ----
    probs_fp32 = infer(ONNX_PATH, X_val)
    probs_int8 = infer(ONNX_QUANT_PATH, X_val)
    auc_fp32 = roc_auc_score(y_val, probs_fp32)
    auc_int8 = roc_auc_score(y_val, probs_int8)
    max_diff = float(np.abs(probs_fp32 - probs_int8).max())

    print(f"Размер FP32 : {size_fp32} байт")
    print(f"Размер INT8 : {size_int8} байт  (уменьшение {100*(1-size_int8/size_fp32):.1f}%)")
    print(f"ROC-AUC FP32 : {auc_fp32:.4f}")
    print(f"ROC-AUC INT8 : {auc_int8:.4f}")
    print(f"Дельта AUC   : {auc_fp32 - auc_int8:+.4f}")
    print(f"Max|diff| предсказаний: {max_diff:.2e}")

    result = {
        "size_fp32": int(size_fp32),
        "size_int8": int(size_int8),
        "size_reduction_pct": round(100 * (1 - size_int8 / size_fp32), 1),
        "auc_fp32": round(float(auc_fp32), 4),
        "auc_int8": round(float(auc_int8), 4),
        "max_pred_diff": max_diff,
    }
    with open(os.path.join(ONNX_DIR, "quantization_results.json"), "w") as f:
        json.dump(result, f, indent=2)
    print("=== Quantization выполнен ===")


if __name__ == "__main__":
    main()