# CardioEdgeAI Web Dashboard (`website/`)

Live ECG inference & model benchmark dashboard for **CardioEdgeAI**, powered directly by real trained/optimized models in `models/trained_models/` and `models/optimized_models/` with zero static/demo placeholders.

## Run it

From the `CardioEdgeAI/` project root:

```bash
./tools/launch_web.sh
```

This refreshes `models/optimized_models/` + `website/data/models.json` + `website/js/models-data.js`, then starts `tools/web_server.py` at `http://localhost:8080`:

- **`http://localhost:8080/index.html`** — Upload real ECG files (`.dat/.hea`, `.mat/.hea`, `.csv`, `.txt`, `.edf`, `.wav`, `.zip`), run live inference across all trained `float32` & `INT8` models (`POST /api/analyze`), view the scrolling ECG trace, 3-layer beat/rhythm/pattern verdicts, automatic signal-quality / short-clip (`< 10 s`) / pediatric-age notices, and printable PNG/PDF ECG printout.
- **`http://localhost:8080/models.html`** — 3-tab benchmark & comparison lab:
  1. **Trained Models** (`#trained-lab`) — Filterable benchmarks across Test A–D, confusion matrix, training metadata, operators.
  2. **Optimized Models (ESP32-S3)** (`#optimized-report`) — Full-INT8 / C-port sizes, compression ratios, TFLM RAM arena checks, and `.h` / `.tflite` artifact paths.
  3. **Comparison (Trained vs Optimized)** (`#compare-report`) — Side-by-side Before vs After chart, metrics delta table, and cross-dataset retention across all 4 test sets.

## Accepted file formats (`index.html`)

| Format | What it is | Typical source |
|---|---|---|
| `.dat` + `.hea` | WFDB signal + header pair | PhysioNet databases — MIT-BIH, PTB-XL, INCART, AFDB, SVDB |
| `.mat` + `.hea` | WFDB-MAT signal + header pair | CPSC 2018, Chapman-Shaoxing, Challenge 2017 |
| `.csv` | Sample columns (`time_s, mV` or `mV`) | Most vendor & research exports |
| `.mat` | MATLAB array recording | CPSC 2018, Chapman-Shaoxing |
| `.edf` | European Data Format | Hospital ECG machines & Holter monitors |
| `.txt` | One voltage sample per line (or 2-col) | Custom / serial-logger captures |
| `.wav` | Single/multi-channel PCM audio | Exported ECG audio logs |
| `.zip` | Archive holding any of the above | Batch or `.dat/.mat + .hea` pair uploads |

