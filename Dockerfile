FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CPC_DATA_DIR=/app/data \
    CPC_DB_PATH=/app/data/jobs.db

WORKDIR /app

COPY pyproject.toml README.md ./
COPY config ./config
COPY src ./src

RUN pip install --no-cache-dir . \
    && mkdir -p /app/data/generated

EXPOSE 8000

CMD ["sh", "-c", "python -m cpc_apply fetch || true; python -m cpc_apply score || true; exec uvicorn cpc_apply.web.app:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
