# ============================================================================
# docker/backend.Dockerfile — Multi-stage build for FastAPI + Copilot backend
# ============================================================================
# Build:  docker build -f docker/backend.Dockerfile -t bic-backend .
# Run:    docker run --env-file .env -p 8000:8000 bic-backend
# ============================================================================

# ---- Stage 1: Build dependencies ----
FROM python:3.12-slim AS builder

WORKDIR /build

# Install OS-level build deps (psycopg binary needs libpq)
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.backend.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.backend.txt


# ---- Stage 2: Runtime ----
FROM python:3.12-slim AS runtime

# Prevent .pyc files and enable immediate log flushing
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# libpq is needed at runtime by psycopg binary
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages from builder
COPY --from=builder /install /usr/local

WORKDIR /app

# Copy application code
COPY backend/app ./app
COPY copilot ./copilot

# Copy only the ML metrics file the predictions endpoint needs
COPY reports/ml/metrics.json ./reports/ml/metrics.json

# Create a non-root user and switch to it
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid appuser --shell /bin/sh appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Healthcheck without curl — uses Python urllib
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
