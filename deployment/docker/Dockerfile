# ============================================================
# Многостадийная сборка Docker-образов системы кредитного скоринга
# Этап 1: builder — установка Python-зависимостей
# Этап 2: dvc — pull данных/моделей через DVC (версионирование данных)
# Этап 3: final — лёгкий runtime-образ API сервиса
# ============================================================

# ---------- Build stage: зависимости ----------
FROM python:3.12-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# ---------- DVC stage: данные и модели ----------
FROM python:3.12-slim AS dvc
WORKDIR /app
COPY --from=builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH

RUN apt-get update && apt-get install -y --no-install-recommends git && \
    rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "dvc[s3]"

COPY . .
RUN dvc pull -R || true

# ---------- Final stage: runtime ----------
FROM python:3.12-slim
WORKDIR /app

# библиотеки для onnxruntime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /root/.local /root/.local
COPY --from=dvc /app/models ./models
# api-код и конфиги
COPY api/ ./api
COPY config/ ./config

ENV PATH=/root/.local/bin:$PATH
EXPOSE 8000

# healthcheck для K8s
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8000"]