#!/usr/bin/env python3
"""Collect, package, and generate ESP32-S3 optimization artifacts & reports into
CardioEdgeAI/models/optimized_models/ from models/trained_models/ and docs/common_results/.

For every trained run:
  - Copies int8.tflite -> models/optimized_models/models/<tag>/<key>/int8.tflite (for neural models)
  - Generates Arduino C header -> models/optimized_models/headers/<tag>_<key>_model.h
  - Computes Before vs After optimization metrics (size, compression ratio, accuracy,
    Macro-F1 delta, latency, RAM/arena vs ESP32-S3 48 KB limit, unsupported ops)
  - Writes models/optimized_models/reports/optimization_summary.json (read by export_web_models.py)

Usage:
    .venv/bin/python -I tools/optimize_models.py
    python3 models/optimize.py
"""
import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OPT_DIR = REPO / "models" / "optimized_models"
OPT_MODELS = OPT_DIR / "models"
OPT_HEADERS = OPT_DIR / "headers"
OPT_REPORTS = OPT_DIR / "reports"
ESP32_ARENA_LIMIT = 48 * 1024  # kTensorArenaSize in CardioEdgeAI.ino

# Same canonical model metadata as export_web_models.py
MODEL_INFO = {
    "6":    ("Two-Branch 1D-CNN + RR",        "neural",    True),
    "10kd": ("Distilled Student (CNN + RR)",  "neural",    True),
    "7":    ("Depthwise-Separable CNN + RR",  "neural",    True),
    "8":    ("Tiny ResNet-1D + RR",           "neural",    True),
    "9":    ("1D-CNN + Unrolled GRU",         "neural",    True),
    "10":   ("Tiny Transformer (5-Beat)",     "neural",    False),
    "5":    ("1D-CNN (Morphology-Only)",      "neural",    True),
    "1":    ("Logistic Regression",           "classical", True),
    "2":    ("Random Forest",                 "classical", True),
    "3x":   ("XGBoost",                       "classical", False),
    "3l":   ("LightGBM",                      "classical", False),
    "4l":   ("Linear SVM",                    "classical", True),
    "4r":   ("RBF SVM",                       "classical", False),
}


def parse_filename(stem: str) -> tuple[str, str]:
    is_rhythm = stem.startswith("rhythm_")
    clean = stem[len("rhythm_"):] if is_rhythm else stem
    for tag in ("beat7_deploy", "beat7_aug", "beat7", "deploynoaug", "deploy", "aug"):
        suffix = f"_{tag}"
        if clean.endswith(suffix):
            key = clean[: -len(suffix)]
            return (f"rhythm_{key}" if is_rhythm else key), (f"rhythm_{tag}" if is_rhythm else tag)
    return (f"rhythm_{clean}" if is_rhythm else clean), ("rhythm" if is_rhythm else "plain")


def fmt_bytes(b) -> str:
    if b is None:
        return "—"
    if b < 1024:
        return f"{int(b)} B"
    if b < 1024 * 1024:
        return f"{b / 1024:.1f} KB"
    return f"{b / (1024 * 1024):.2f} MB"


def export_c_header(tflite_path: Path, out_header: Path) -> None:
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from deploy.tflite.export_model_header import write_header
    write_header(tflite_path, out_header, generator="tools/optimize_models.py")


def find_int8_tflite(key: str, tag: str) -> Path | None:
    if key.startswith("rhythm_"):
        raw_key = key[len("rhythm_"):]
        sub = "" if tag == "rhythm" else tag[len("rhythm_"):] if tag.startswith("rhythm_") else tag
        base = REPO / "models" / "rhythm_models"
        d = (base / sub / raw_key) if sub else (base / raw_key)
    else:
        sub = "" if tag == "plain" else tag
        base = REPO / "models" / "trained_models"
        d = (base / sub / key) if sub else (base / key)
    p = d / "int8.tflite"
    return p if p.is_file() else None


def load_tflm_map() -> dict:
    for p in (
        REPO / "models" / "optimized_models" / "reports" / "tflm.json",
        REPO / "docs" / "common_results" / "tflm.json",
    ):
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8")).get("models", {})
    return {}


def collect_jsons() -> dict[tuple[str, str], Path]:
    sources: dict[tuple[str, str], Path] = {}
    search_paths = []
    for folder in (REPO / "models" / "trained_models", REPO / "models" / "rhythm_models"):
        if folder.is_dir():
            search_paths.extend(sorted(folder.rglob("*.json")))
    legacy = REPO / "docs" / "common_results"
    if legacy.is_dir():
        search_paths.extend(sorted(legacy.glob("*.json")))
    for path in search_paths:
        if path.stem in ("tflm", "filters", "robustness", "robustness_aug",
                         "test_c_by_database", "test_c_by_database_aug"):
            continue
        key, tag = parse_filename(path.stem)
        base_key = key[len("rhythm_"):] if key.startswith("rhythm_") else key
        if base_key not in MODEL_INFO:
            continue
        prev = sources.get((key, tag))
        if prev is None or path.stat().st_mtime > prev.stat().st_mtime:
            sources[(key, tag)] = path
    return sources


def ensure_int8_tflite(key: str, tag: str, jpath: Path) -> Path | None:
    """Return existing int8.tflite or quantize model.keras on this machine if missing."""
    existing = find_int8_tflite(key, tag)
    if existing is not None:
        return existing
    sub = "" if tag == "plain" else tag
    trained_dir = REPO / "models" / "trained_models"
    model_dir = (trained_dir / sub / key) if sub else (trained_dir / key)
    if not ((model_dir / "model.keras").is_file() or (model_dir / "model.weights.h5").is_file()):
        return None
    py = REPO / ".venv" / "bin" / "python"
    cmd = [
        str(py if py.is_file() else sys.executable),
        "-I",
        str(REPO / "src" / "models" / "train_common_nn.py"),
        "--quantize",
        "--models",
        key,
    ]
    if tag != "plain":
        cmd += ["--tag", tag]
    if tag == "deploy":
        cmd.append("--deploy")
    print(f"[optimize] Quantizing {tag}/{key} from {model_dir.relative_to(REPO)}/model.keras...")
    res = subprocess.run(cmd, cwd=REPO, check=False)
    if res.returncode != 0:
        print(f"[optimize] Quantization returned exit code {res.returncode} for {tag}/{key}")
    return find_int8_tflite(key, tag)


def package_classical(key: str, tag: str, jpath: Path, data: dict) -> None:
    """Save classical INT8 C-port summary (and MCU/trained joblib if present) into optimized_models/."""
    if key.startswith("rhythm_"):
        raw_key = key[len("rhythm_"):]
        sub = "" if tag == "rhythm" else tag[len("rhythm_"):] if tag.startswith("rhythm_") else tag
        base = REPO / "models" / "rhythm_models"
        src_dir = (base / sub / raw_key) if sub else (base / raw_key)
    else:
        sub = "" if tag == "plain" else tag
        src_dir = (REPO / "models" / "trained_models" / sub / key) if sub else (REPO / "models" / "trained_models" / key)
    dst_dir = OPT_MODELS / tag / key
    dst_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("model_small.joblib", "model.joblib"):
        src_file = src_dir / fname
        if src_file.is_file():
            shutil.copy2(src_file, dst_dir / fname)
    report = {
        "key": key,
        "tag": tag,
        "task": data.get("task", "rhythm" if key.startswith("rhythm_") else "beat"),
        "name": data.get("name"),
        "source_json": str(jpath.relative_to(REPO)),
        "before": data.get("before"),
        "after": data.get("after"),
    }
    (dst_dir / "int8_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-quantize", action="store_true", help="Skip auto-quantizing models missing int8.tflite")
    parser.add_argument("--no-web", action="store_true", help="Skip refreshing website/ data after optimization")
    args = parser.parse_args()

    OPT_MODELS.mkdir(parents=True, exist_ok=True)
    OPT_HEADERS.mkdir(parents=True, exist_ok=True)
    OPT_REPORTS.mkdir(parents=True, exist_ok=True)

    sources = collect_jsons()
    tflm_map = load_tflm_map()
    items = []

    for (key, tag), jpath in sorted(sources.items()):
        base_key = key[len("rhythm_"):] if key.startswith("rhythm_") else key
        name, kind, edge_fit = MODEL_INFO[base_key]
        if kind == "neural" and not args.no_quantize and find_int8_tflite(key, tag) is None:
            ensure_int8_tflite(key, tag, jpath)
        data = json.loads(jpath.read_text(encoding="utf-8"))
        before = data.get("before") or {}
        after = data.get("after") or {}

        # Baseline size: keras file bytes if larger/available for neural compression, else float32 size
        keras_bytes = data.get("keras_file_bytes") or 0
        before_bytes = before.get("size_bytes")
        ref_before_bytes = keras_bytes if (kind == "neural" and keras_bytes > (before_bytes or 0)) else before_bytes
        after_bytes = after.get("size_bytes")
        ratio = round(ref_before_bytes / after_bytes, 2) if (ref_before_bytes and after_bytes) else None

        # MIT-BIH (Test A) before vs after metrics (or Test B common if Test A absent)
        b_all = before.get("accuracy") or {}
        a_all = after.get("accuracy") or {}
        b_mit = b_all.get("mitbih") or b_all.get("common") or {}
        a_mit = a_all.get("mitbih") or a_all.get("common") or {}
        b_f1 = b_mit.get("macro_f1")
        a_f1 = a_mit.get("macro_f1")
        f1_delta = round(a_f1 - b_f1, 4) if (b_f1 is not None and a_f1 is not None) else None
        b_acc = round(b_mit["accuracy"] * 100, 2) if "accuracy" in b_mit else None
        a_acc = round(a_mit["accuracy"] * 100, 2) if "accuracy" in a_mit else None

        # Arena / RAM (prefer matching tflm entry; verify file_bytes matches to avoid stale fallback)
        tflm_tag_key = key if key.startswith("rhythm_") else (f"{tag}_{key}" if tag != "plain" else key)
        raw_tflm = ((tflm_map.get(tflm_tag_key) or tflm_map.get(key)) or {}).get("int8") or {}
        tflm_entry = raw_tflm if (not raw_tflm.get("file_bytes") or not after_bytes or raw_tflm.get("file_bytes") == after_bytes) else {}
        arena_bytes = tflm_entry.get("arena") or after.get("arena_estimate") or after.get("ram_bytes")
        unsupported = tflm_entry.get("unsupported") or []
        tflm_ms = (tflm_entry.get("ms") or {}).get("median")
        lat_after = (after.get("latency_ms") or {}).get("median")

        # Package int8.tflite + generate C header ONLY when result json matches this build
        saved_tflite = ""
        saved_header = ""
        if kind == "neural" and after_bytes:
            src_tflite = find_int8_tflite(key, tag)
            if src_tflite is not None:
                dst_dir = OPT_MODELS / tag / key
                dst_dir.mkdir(parents=True, exist_ok=True)
                dst_tflite = dst_dir / "int8.tflite"
                shutil.copy2(src_tflite, dst_tflite)
                saved_tflite = str(dst_tflite.relative_to(REPO))

                hdr_path = OPT_HEADERS / f"{tag}_{key}_model.h"
                export_c_header(dst_tflite, hdr_path)
                saved_header = str(hdr_path.relative_to(REPO))
        elif kind == "classical" and after_bytes:
            package_classical(key, tag, jpath, data)

        # ESP32-S3 verdict
        if not after_bytes:
            verdict = "NO_INT8"
        elif unsupported:
            verdict = "UNSUPPORTED_OPS"
        elif not edge_fit:
            verdict = "PC_ONLY"
        elif arena_bytes is not None and arena_bytes > ESP32_ARENA_LIMIT:
            verdict = "PSRAM_ONLY"
        else:
            verdict = "ESP32_READY"

        items.append({
            "uid": f"{key}__{tag}",
            "key": key,
            "tag": tag,
            "task": data.get("task", "rhythm" if key.startswith("rhythm_") else "beat"),
            "name": data.get("name") or name,
            "kind": kind,
            "optimization_type": "Full-INT8 TFLite" if kind == "neural" else (after.get("label") or "int8 C-port"),
            "before_size_bytes": ref_before_bytes,
            "before_size_human": fmt_bytes(ref_before_bytes),
            "float32_size_human": fmt_bytes(before_bytes),
            "after_size_bytes": after_bytes,
            "after_size_human": fmt_bytes(after_bytes),
            "compression_ratio": ratio,
            "before_acc_mitbih": b_acc,
            "after_acc_mitbih": a_acc,
            "before_f1_mitbih": round(b_f1, 4) if b_f1 is not None else None,
            "after_f1_mitbih": round(a_f1, 4) if a_f1 is not None else None,
            "f1_delta": f1_delta,
            "latency_ms": round(float(lat_after), 4) if lat_after is not None else None,
            "tflm_x86_ms": round(float(tflm_ms), 3) if tflm_ms is not None else None,
            "arena_bytes": arena_bytes,
            "arena_human": fmt_bytes(arena_bytes),
            "unsupported_ops": unsupported,
            "esp32_verdict": verdict,
            "saved_tflite": saved_tflite,
            "saved_header": saved_header,
        })

    # Rank ESP32_READY first, then highest after_f1
    v_rank = {"ESP32_READY": 0, "PSRAM_ONLY": 1, "PC_ONLY": 2, "UNSUPPORTED_OPS": 3, "NO_INT8": 4}
    items.sort(key=lambda x: (v_rank.get(x["esp32_verdict"], 9), -(x["after_f1_mitbih"] or 0)))

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "arena_limit_bytes": ESP32_ARENA_LIMIT,
        "ready_count": sum(1 for x in items if x["esp32_verdict"] == "ESP32_READY"),
        "total_count": len(items),
        "items": items,
    }
    out_json = OPT_REPORTS / "optimization_summary.json"
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Optimized report written -> {out_json.relative_to(REPO)} ({summary['ready_count']} ESP32-ready / {summary['total_count']} runs)")

    if not args.no_web:
        py = REPO / ".venv" / "bin" / "python"
        subprocess.run([str(py if py.is_file() else sys.executable), "-I", str(REPO / "tools" / "export_web_models.py")],
                       cwd=REPO, check=False)


if __name__ == "__main__":
    main()
