#!/usr/bin/env bash
# Refresh optimized artifacts & website/ data from models/trained_models/ and
# models/optimized_models/, then launch the live CardioEdgeAI dashboard +
# real-inference API server at http://localhost:8080.
set -euo pipefail
cd "$(dirname "$0")/.."

PY=.venv/bin/python
PORT="${WEB_PORT:-8080}"

$PY -I tools/optimize_models.py --no-web
$PY -I tools/export_web_models.py
echo ""
echo "Live ECG Upload & Inference:   http://localhost:${PORT}/index.html"
echo "Trained Models Benchmark Lab:  http://localhost:${PORT}/models.html"
echo "Press Ctrl+C to stop the server."
exec "$PY" -I tools/web_server.py --port "$PORT"
