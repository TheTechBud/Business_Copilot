# ============================================================================
# docker/frontend.Dockerfile — Streamlit dashboard
# ============================================================================
# Build:  docker build -f docker/frontend.Dockerfile -t bic-frontend .
# Run:    docker run -e API_BASE_URL=http://backend:8000 -p 8501:8501 bic-frontend
# ============================================================================

FROM python:3.12-slim

# Prevent .pyc files and enable immediate log flushing
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first for layer caching
COPY requirements.frontend.txt .
RUN pip install --no-cache-dir -r requirements.frontend.txt

# Copy the frontend source code
COPY frontend/ ./frontend/

# Create a non-root user and switch to it
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid appuser --shell /bin/sh appuser \
    && chown -R appuser:appuser /app
USER appuser

# Default backend URL — overridden by docker-compose
ENV API_BASE_URL=http://backend:8000

EXPOSE 8501

# Healthcheck — Streamlit /healthz endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/healthz')" || exit 1

CMD ["python", "-m", "streamlit", "run", "frontend/app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
