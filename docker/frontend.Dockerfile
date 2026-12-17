# ============================================================================
# docker/frontend.Dockerfile — Multi-stage build for Streamlit dashboard
# ============================================================================
# Build:  docker build -f docker/frontend.Dockerfile -t bic-frontend .
# Run:    docker run -e API_BASE_URL=http://api:8000 -p 8501:8501 bic-frontend
# ============================================================================

# ---- Stage 1: Build dependencies ----
FROM python:3.12-slim AS builder

WORKDIR /build

COPY requirements.frontend.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.frontend.txt


# ---- Stage 2: Runtime ----
FROM python:3.12-slim AS runtime

# Prevent .pyc files and enable immediate log flushing
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Copy installed Python packages from builder
COPY --from=builder /install /usr/local

WORKDIR /app

# Copy the frontend source code
COPY frontend/ ./frontend/

# Create a non-root user and switch to it
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid appuser --shell /bin/sh appuser \
    && chown -R appuser:appuser /app
USER appuser

# Default backend URL — overridden by docker-compose
ENV API_BASE_URL=http://api:8000

EXPOSE 8501

# Healthcheck — Streamlit /healthz endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/healthz')" || exit 1

CMD ["python", "-m", "streamlit", "run", "frontend/app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
