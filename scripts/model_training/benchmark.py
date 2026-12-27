"""
Этап 1. Нагрузочный benchmark инференса на CPU.
Сравнивает среднее время инференса (и пропускную способность) для:
  - PyTorch модель (.pt, float32)
  - ONNX float32
  - ONNX int8 (optimized)
Определяет оптимальную конфигурацию для продакшена в отчёте.
"""
import os
import sys
import time
import json
import numpy as np
import onnxruntime as ort
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from train_nn import CreditScoringNN, N_FEATURES, ROOT  # noqa: E402

ONNX_DIR = os.path.join(ROOT, "models", "onnx")
MODELS_DIR = os.path.join(ROOT, "models", "trained")
BATCH = 256
N_RUNS = 200


def timeit(fn, batch=BATCH, n_runs=N_RUNS):
    x = np.random.randn(batch, N_FEATURES).astype(np.float32)
    fn(x)  # warmup
    times = []
    for _ in range(n_runs):
        t0 = time.perf_counter()
        fn(x)
        times.append(time.perf_counter() - t0)
    avg = float(np.mean(times))
    return avg, batch / avg  # avg seconds per batch, batches/sec * batch = rows/sec


def main():
    results = {}

    # ---- PyTorch CPU ----
    model = CreditScoringNN(n_features=N_FEATURES)
    model.load_state_dict(torch.load(os.path.join(MODELS_DIR, "credit_default_nn.pt"), map_location="cpu"))
    model.eval()
    model.to("cpu")

    def pt_infer(x):
        with torch.no_grad():
            return model(torch.tensor(x)).numpy()

    avg, tput = timeit(pt_infer)
    results["pytorch_fp32"] = {"avg_sec_per_batch": avg, "rows_per_sec": round(tput, 1)}
    print(f"PyTorch FP32 : {avg*1000:.2f} ms/batch | {tput:.0f} rows/s")

    # ---- ONNX FP32 ----
    def make_infer(path, providers=["CPUExecutionProvider"]):
        sess = ort.InferenceSession(path, providers=providers)
        iname = sess.get_inputs()[0].name
        oname = sess.get_outputs()[0].name

        def fn(x):
            return sess.run([oname], {iname: x})[0]
        return fn

    avg, tput = timeit(make_infer(os.path.join(ONNX_DIR, "credit_default_nn.onnx")))
    results["onnx_fp32"] = {"avg_sec_per_batch": avg, "rows_per_sec": round(tput, 1)}
    print(f"ONNX FP32    : {avg*1000:.2f} ms/batch | {tput:.0f} rows/s")

    # ---- ONNX INT8 ----
    avg, tput = timeit(make_infer(os.path.join(ONNX_DIR, "credit_default_nn_int8.onnx")))
    results["onnx_int8"] = {"avg_sec_per_batch": avg, "rows_per_sec": round(tput, 1)}
    print(f"ONNX INT8    : {avg*1000:.2f} ms/batch | {tput:.0f} rows/s")

    with open(os.path.join(ONNX_DIR, "benchmark_results.json"), "w") as f:
        json.dump(results, f, indent=2)

    # ---- вывод рекомендации ----
    best = min(results, key=lambda k: results[k]["avg_sec_per_batch"])
    print("\n=== Рекомендация ==")
    print(f"Самая быстрая конфигурация: {best} — для online-инференса в продакшене.")


if __name__ == "__main__":
    main()