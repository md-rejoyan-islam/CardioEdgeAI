FROM python:3.12-slim

WORKDIR /app

# Install minimal system dependencies for scipy / neurokit2 / wfdb
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only what the live web server & trained models need
COPY src/ ./src/
COPY tools/ ./tools/
COPY website/ ./website/
COPY models/ ./models/

EXPOSE 8080

CMD ["python", "-u", "tools/web_server.py", "--host", "0.0.0.0", "--port", "8080"]
