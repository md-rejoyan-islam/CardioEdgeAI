#!/usr/bin/env python3
"""Local HTTP server + real ECG inference backend for CardioEdgeAI website/.

Serves static assets from website/ and exposes:
  GET  /api/models   -> real exported benchmark metadata (website/data/models.json)
  POST /api/analyze  -> parses uploaded ECG file(s) (.dat+.hea, .csv, .mat, .edf,
                        .txt, .wav, .zip), runs real INT8 / TFLite models from
                        models/optimized_models/ & models/trained_models/, and
                        returns waveform, beats, report, and per-model verdicts.

Usage:
    .venv/bin/python -I tools/web_server.py --port 8080
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEB_DIR = REPO / "website"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.evaluation.live_analyze import analyze_real_sample, analyze_uploaded_ecg, list_real_samples  # noqa: E402

MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB max upload limit

# Each /api/analyze call loads/runs TF models (hundreds of MB of RAM).
# ThreadingHTTPServer spawns a thread per connection — without a gate, a few
# parallel uploads can exhaust memory on the demo machine.
import threading
import time
from collections import defaultdict, deque
_ANALYZE_SLOTS = threading.BoundedSemaphore(2)
_RATE_LOCK = threading.Lock()
_RATE_WINDOW_S = 60.0
_RATE_MAX_REQ = 20
_RATE_HITS: dict[str, deque[float]] = defaultdict(deque)
_ALLOWED_EXTS = {".dat", ".hea", ".csv", ".txt", ".mat", ".edf", ".wav", ".zip"}


def _rate_limited(client_ip: str) -> bool:
    now = time.monotonic()
    with _RATE_LOCK:
        q = _RATE_HITS[client_ip]
        while q and (now - q[0]) > _RATE_WINDOW_S:
            q.popleft()
        if len(q) >= _RATE_MAX_REQ:
            return True
        q.append(now)
        return False


def _parse_multipart(content_type: str, body: bytes) -> tuple[list[tuple[str, bytes]], dict[str, str]]:
    """Parse multipart/form-data payload using the Python standard library."""
    raw = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1") + body
    msg = BytesParser(policy=default).parsebytes(raw)
    if not msg.is_multipart():
        raise ValueError("Expected multipart/form-data upload.")

    files: list[tuple[str, bytes]] = []
    fields: dict[str, str] = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition") or ""
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename:
            files.append((filename, payload))
        elif name:
            fields[name] = payload.decode("utf-8", errors="replace").strip()
    return files, fields


class CardioHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, must-revalidate")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        super().end_headers()

    def _send_json(self, code: int, payload: dict) -> None:
        blob = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return
        if path == "/api/models":
            mpath = WEB_DIR / "data" / "models.json"
            if not mpath.is_file():
                self._send_json(HTTPStatus.OK, {"models": [], "trained_count": 0})
                return
            self._send_json(HTTPStatus.OK, json.loads(mpath.read_text(encoding="utf-8")))
            return
        if path == "/api/samples":
            self._send_json(HTTPStatus.OK, {"samples": list_real_samples()})
            return
        super().do_GET()

    def do_POST(self) -> None:
        if self.path.split("?", 1)[0] != "/api/analyze":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {self.path}"})
            return

        client_ip = (self.headers.get("X-Forwarded-For") or self.client_address[0] or "unknown").split(",")[0].strip()
        if _rate_limited(client_ip):
            self._send_json(
                HTTPStatus.TOO_MANY_REQUESTS,
                {"error": "Rate limit exceeded (max 20 analyses/minute). Please wait briefly."},
            )
            return

        if not _ANALYZE_SLOTS.acquire(blocking=False):
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": "Server busy — another analysis is running. Try again in a moment."},
            )
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > MAX_UPLOAD_BYTES:
                raise ValueError(f"Invalid upload size ({length} bytes). Max {MAX_UPLOAD_BYTES // (1024*1024)} MB.")
            content_type = self.headers.get("Content-Type") or ""
            body = self.rfile.read(length)
            files, fields = _parse_multipart(content_type, body)
            for fname, _ in files:
                ext = Path(fname).suffix.lower()
                if ext and ext not in _ALLOWED_EXTS:
                    raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(_ALLOWED_EXTS))}.")
            primary_uid = fields.get("model") or None
            fs_raw = fields.get("fs") or ""
            fs_override = float(fs_raw) if fs_raw else None
            sample_id = fields.get("sample") or ""
            stage = fields.get("stage") or "before"
            compare_all = (fields.get("compare_all") or "").lower() in ("1", "true", "yes")
            age_raw = (fields.get("age") or "").strip()
            try:
                patient_age = float(age_raw) if age_raw else None
            except ValueError:
                patient_age = None

            if files:
                result = analyze_uploaded_ecg(
                    files, primary_uid=primary_uid, fs_override=fs_override,
                    stage=stage, patient_age=patient_age, compare_all=compare_all,
                )
            elif sample_id:
                result = analyze_real_sample(
                    sample_id, primary_uid=primary_uid, fs_override=fs_override,
                    stage=stage, patient_age=patient_age, compare_all=compare_all,
                )
            else:
                raise ValueError("Upload an ECG file or choose a real dataset recording.")
            self._send_json(HTTPStatus.OK, result)
        except Exception as err:  # noqa: BLE001
            traceback.print_exc()
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(err)})
        finally:
            _ANALYZE_SLOTS.release()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # Keep console clean; only log API requests or errors
        if args and ("/api/" in str(args[0]) or (len(args) > 1 and str(args[1]).startswith(("4", "5")))):
            super().log_message(format, *args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), CardioHandler)
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: binding a non-localhost address. This server has NO auth and NO rate"
              " limiting — exposing it directly to a network is unsafe. Put it behind a"
              " reverse proxy with auth and size limits first.")
    print(f"CardioEdgeAI live server listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down web server.")
        server.server_close()


if __name__ == "__main__":
    main()
