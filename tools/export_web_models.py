#!/usr/bin/env python3
"""Export measured results from CardioEdgeAI (models/trained_models and docs/common_results)
into website/ (data/models.json and js/models-data.js) so the dashboard displays
real accuracy, macro-F1, N/S/V F1, latency, size, RAM arena, and training metadata.

Usage:
    .venv/bin/python -I tools/export_web_models.py
"""
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEB_DIR = REPO / "website"
DEPLOY_MODEL_H = REPO / "deploy" / "esp32" / "CardioEdgeAI" / "model.h"

# Canonical order & concise descriptions for all 13 beat models
MODEL_META = [
    ("6",    "Two-Branch 1D-CNN + RR",        "neural",    True,  "Morphology Conv2D branch + 4 RR-timing features. Primary ESP32-S3 INT8 candidate."),
    ("10kd", "Distilled Student (CNN + RR)",  "neural",    True,  "Two-branch CNN+RR distilled from Transformer teacher (10) — transformer context in ~24 KB."),
    ("7",    "Depthwise-Separable CNN + RR",  "neural",    True,  "Depthwise + 1x1 pointwise TinyML convolutions — fewer MACs and smallest CNN parameter count."),
    ("8",    "Tiny ResNet-1D + RR",           "neural",    True,  "Residual skip-connection 1D-CNN for deeper multi-dataset ECG morphology."),
    ("9",    "1D-CNN + Unrolled GRU",         "neural",    True,  "5-beat sequential model using unrolled GRU layers for TFLite Micro INT8 compatibility."),
    ("10",   "Tiny Transformer (5-Beat)",     "neural",    False, "5-beat multi-head self-attention teacher model (desktop/GPU benchmark & distillation teacher)."),
    ("11",   "Tiny Dilated TCN + RR",         "neural",    True,  "Pure 4D dilated Conv2D residual TCN + RR timing — INT8/TFLite Micro friendly without GRU loops."),
    ("5",    "1D-CNN (Morphology-Only)",      "neural",    True,  "Ablation baseline without RR-timing features — demonstrates RR necessity for PAC (S) beats."),
    ("1",    "Logistic Regression",           "classical", True,  "Linear baseline on 35 handcrafted RR + morphology features (~413 B int8 C-port)."),
    ("2",    "Random Forest",                 "classical", True,  "300-tree full ensemble (PC) + 100-tree depth-capped MCU C-port."),
    ("3x",   "XGBoost",                       "classical", False, "300-round gradient boosted trees on 35 ECG features (PC benchmark)."),
    ("3l",   "LightGBM",                      "classical", False, "300-round histogram gradient boosted trees on 35 ECG features (PC benchmark)."),
    ("4l",   "Linear SVM",                    "classical", True,  "LinearSVC hyperplane baseline on 35 ECG features (< 1 KB int8 C-port)."),
    ("4r",   "RBF SVM",                       "classical", False, "RBF kernel SVM trained on 20k stratified beats (PC kernel benchmark)."),
]
META_MAP = {k: (name, kind, edge, note) for k, name, kind, edge, note in MODEL_META}
TAG_ORDER = ("phase3", "phase2", "deploy", "aug", "plain", "deploynoaug")
TAG_LABELS = {
    "plain": "Plain",
    "aug": "Augmented (--augment all)",
    "phase2": "Phase 2 (Focal + Oversample + ±20 Shift)",
    "phase3": "Phase 3 (Focal + LS 0.05 + Cosine + HNM + Ensemble-KD)",
    "deploy": "Deploy (--deploy + aug)",
    "deploynoaug": "Deploy (no aug)",
}


def detect_deployed_source() -> str:
    if not DEPLOY_MODEL_H.exists():
        return ""
    for line in DEPLOY_MODEL_H.read_text(encoding="utf-8", errors="replace").splitlines()[:6]:
        if line.startswith("// source:"):
            return line.split(":", 1)[1].strip()
    return ""


def parse_filename(stem: str) -> tuple[str, str]:
    for tag in ("deploynoaug", "deploy", "phase3", "phase2", "aug"):
        suffix = f"_{tag}"
        if stem.endswith(suffix):
            return stem[: -len(suffix)], tag
    return stem, "plain"


def fmt_bytes(b) -> str:
    if b is None:
        return "—"
    if b < 1024:
        return f"{int(b)} B"
    if b < 1024 * 1024:
        return f"{b / 1024:.1f} KB"
    return f"{b / (1024 * 1024):.2f} MB"


def simplify_stage(stage: dict) -> dict | None:
    if not isinstance(stage, dict) or "accuracy" not in stage:
        return None
    lat = stage.get("latency_ms") or {}
    acc_out = {}
    for tname, m in stage["accuracy"].items():
        pc = m.get("per_class") or {}
        acc_out[tname] = {
            "acc": round(float(m["accuracy"]) * 100, 2),
            "macro_f1": round(float(m["macro_f1"]), 4),
            "n": pc.get("N", {}),
            "s": pc.get("S", {}),
            "v": pc.get("V", {}),
            "confusion": m.get("confusion"),
        }
    return {
        "label": stage.get("label", ""),
        "size_bytes": stage.get("size_bytes"),
        "size_human": fmt_bytes(stage.get("size_bytes")),
        "arena_bytes": stage.get("arena_estimate") or stage.get("ram_bytes"),
        "arena_human": fmt_bytes(stage.get("arena_estimate") or stage.get("ram_bytes")),
        "activation_bytes": stage.get("activation_bytes"),
        "latency_median_ms": round(float(lat["median"]), 4) if "median" in lat else None,
        "latency_p95_ms": round(float(lat["p95"]), 4) if "p95" in lat else None,
        "operators": stage.get("operators", []),
        "accuracy": acc_out,
    }


def check_saved_files(key: str, tag: str) -> list[str]:
    sub = "" if tag == "plain" else tag
    base = REPO / "models" / "trained_models"
    d = (base / sub / key) if sub else (base / key)
    if not d.is_dir():
        return []
    return [p.name for p in sorted(d.iterdir()) if p.is_file()]


def collect_results() -> tuple[list[dict], list[str]]:
    sources: dict[tuple[str, str], Path] = {}
    search_paths = []
    trained = REPO / "models" / "trained_models"
    if trained.is_dir():
        search_paths.extend(sorted(trained.rglob("*.json")))
    legacy = REPO / "docs" / "common_results"
    if legacy.is_dir():
        search_paths.extend(sorted(legacy.glob("*.json")))
    for path in search_paths:
        if path.stem in ("tflm", "filters", "robustness", "robustness_aug",
                         "test_c_by_database", "test_c_by_database_aug"):
            continue
        key, tag = parse_filename(path.stem)
        if key not in META_MAP:
            continue
        prev = sources.get((key, tag))
        if prev is None or path.stat().st_mtime > prev.stat().st_mtime:
            sources[(key, tag)] = path

    deployed_src = detect_deployed_source()
    entries = []
    seen_keys = set()

    for (key, tag), path in sources.items():
        data = json.loads(path.read_text(encoding="utf-8"))
        name, kind, edge_fit, note = META_MAP[key]
        before = simplify_stage(data.get("before"))
        after = simplify_stage(data.get("after"))
        if not before and not after:
            continue
        seen_keys.add((key, tag))
        tr = data.get("training") or {}
        saved = check_saved_files(key, tag)
        is_deployed = bool(deployed_src) and (
            f"optimized_models/models/{tag}/{key}/" in deployed_src
            or (tag == "plain" and (f"trained_models/{key}/" in deployed_src or f"common/{key}/" in deployed_src))
            or (tag != "plain" and (f"trained_models/{tag}/{key}/" in deployed_src or f"/{tag}/{key}/" in deployed_src))
        )
        entries.append({
            "uid": f"{key}__{tag}",
            "key": key,
            "tag": tag,
            "tag_label": TAG_LABELS.get(tag, tag),
            "name": data.get("name") or name,
            "kind": kind,
            "edge_compatible": edge_fit,
            "status": "deployed" if is_deployed else "trained",
            "parameters": data.get("parameters"),
            "keras_size_human": fmt_bytes(data.get("keras_file_bytes")),
            "sequence": bool(data.get("sequence", False)),
            "note": note,
            "saved_files": saved,
            "source_json": str(path.relative_to(REPO)),
            "training": {
                "epochs_run": tr.get("epochs_run"),
                "best_epoch": tr.get("best_epoch"),
                "stopped_on": tr.get("stopped_on"),
                "seconds": tr.get("seconds"),
                "device": tr.get("device"),
                "tensorflow": tr.get("tensorflow"),
                "augmentation": tr.get("augmentation") or {},
                "snr_db": tr.get("snr_db"),
                "fit_beats": tr.get("fit_beats"),
                "val_beats": tr.get("val_beats"),
                "class_weights": tr.get("class_weights") or {},
            },
            "before": before,
            "after": after,
        })

    key_rank = {k: idx for idx, (k, *_) in enumerate(MODEL_META)}
    tag_rank = {t: idx for idx, t in enumerate(TAG_ORDER)}
    entries.sort(key=lambda e: (tag_rank.get(e["tag"], 99), key_rank.get(e["key"], 99)))
    return entries, [t for t in TAG_ORDER if any(e["tag"] == t for e in entries)]


def load_optimization_summary() -> dict | None:
    p = REPO / "models" / "optimized_models" / "reports" / "optimization_summary.json"
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> None:
    entries, available_tags = collect_results()
    opt_summary = load_optimization_summary()
    payload = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "deployed_header": detect_deployed_source(),
        "available_tags": available_tags,
        "trained_count": sum(1 for e in entries if e["status"] != "pending"),
        "models": entries,
        "optimization": opt_summary,
    }
    (WEB_DIR / "data").mkdir(parents=True, exist_ok=True)
    json_text = json.dumps(payload, indent=2, ensure_ascii=False)
    (WEB_DIR / "data" / "models.json").write_text(json_text + "\n", encoding="utf-8")
    (WEB_DIR / "js" / "models-data.js").write_text(
        "// Auto-generated by CardioEdgeAI/tools/export_web_models.py — do not edit manually.\n"
        f"window.CARDIOEDGE_MODELS = {json_text};\n",
        encoding="utf-8",
    )
    print(f"Exported {payload['trained_count']} real trained model run(s) -> website/")


if __name__ == "__main__":
    main()
