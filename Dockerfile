FROM python:3.12-slim

WORKDIR /app

# Minimal system dependencies for scipy / neurokit2 / wfdb
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for container security
RUN useradd --create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only what the live web server & trained models need
COPY src/ ./src/
COPY tools/ ./tools/
COPY website/ ./website/
COPY models/ ./models/

RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=4)" || exit 1

CMD ["python", "-u", "tools/web_server.py", "--host", "0.0.0.0", "--port", "8080"]
