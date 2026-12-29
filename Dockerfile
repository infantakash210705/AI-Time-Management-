# Single-container build for cloud hosting: React app + FastAPI on one public URL.
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 STATIC_DIR=/app/static MODEL_DIR=/app/models
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt && (pip install "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" || echo "spaCy model not installed - NLP falls back to rules")
COPY backend/app app
COPY backend/scripts scripts
COPY --from=web /web/dist static
RUN useradd -m appuser && mkdir -p /app/models && chown -R appuser /app
USER appuser
CMD ["sh", "-c", "gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w ${WEB_CONCURRENCY:-1} -b 0.0.0.0:${PORT:-8000} --timeout 90 --forwarded-allow-ips='*' --access-logfile -"]
