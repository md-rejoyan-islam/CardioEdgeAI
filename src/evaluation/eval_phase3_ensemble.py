"""Evaluate individual beat models + multi-architecture weighted Ensemble,
comparing raw argmax vs strictly val-calibrated per-class multipliers (zero test leakage).

    py -3.14 -I src/evaluation/eval_phase3_ensemble.py --models 7,8,11 --tag phase2
    py -3.14 -I src/evaluation/eval_phase3_ensemble.py --models 7,8,11,10kd --tag phase3
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import warnings
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
warnings.filterwarnings("ignore")

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.config import MODELS_DIR  # noqa: E402
from src.evaluation import common_bench as bench  # noqa: E402
from src.models import candidates, common_data  # noqa: E402


def _load_probs_tflite(blob_path: Path, x_dict: dict, chunk: int = 16384) -> np.ndarray:
    import tensorflow as tf

    blob = blob_path.read_bytes()
    interp = tf.lite.Interpreter(model_content=blob, num_threads=4)
    in_det = interp.get_input_details()
    out_det = interp.get_output_details()[0]
    n = len(next(iter(x_dict.values())))
    out_cls = int(out_det["shape"][-1])
    out = np.zeros((n, out_cls), dtype=np.float32)

    for start in range(0, n, chunk):
        end = min(n, start + chunk)
        bs = end - start
        for d in in_det:
            shape = list(d["shape"])
            shape[0] = bs
            interp.resize_tensor_input(d["index"], shape)
        interp.allocate_tensors()
        for d in in_det:
            nm = d["name"].lower()
            arr = x_dict["rr"][start:end] if "rr" in nm else x_dict["window"][start:end]
            if d["dtype"] == np.int8:
                scale, zp = d["quantization"]
                arr = np.clip(np.round(arr / scale + zp), -128, 127).astype(np.int8)
            else:
                arr = arr.astype(np.float32)
            interp.set_tensor(d["index"], arr)
        interp.invoke()
        y = interp.get_tensor(out_det["index"]).astype(np.float32)
        if out_det["dtype"] == np.int8:
            scale, zp = out_det["quantization"]
            y = (y - zp) * scale
        out[start:end] = y
    return out


def _macro_f1(y_true: np.ndarray, y_pred: np.ndarray, n_cls: int = 3) -> float:
    f1s = []
    for c in range(n_cls):
        tp = float(np.sum((y_true == c) & (y_pred == c)))
        fp = float(np.sum((y_true != c) & (y_pred == c)))
        fn = float(np.sum((y_true == c) & (y_pred != c)))
        denom = 2 * tp + fp + fn
        f1s.append((2 * tp / denom) if denom > 0 else 0.0)
    return float(np.mean(f1s))


def _fit_val_multipliers(y_val: np.ndarray, p_val: np.ndarray, n_cls: int = 3) -> list[float]:
    """Grid-search per-class probability multipliers strictly on `val` to maximize Macro-F1."""
    best_m = [1.0] * n_cls
    best_f1 = _macro_f1(y_val, np.argmax(p_val, axis=1), n_cls)
    grid_s = np.linspace(0.45, 1.35, 19)
    grid_v = np.linspace(0.65, 1.35, 15)
    for ms in grid_s:
        for mv in grid_v:
            m = np.array([1.0, float(ms), float(mv)], dtype=np.float32)
            f1 = _macro_f1(y_val, np.argmax(p_val * m, axis=1), n_cls)
            if f1 > best_f1:
                best_f1 = f1
                best_m = [1.0, round(float(ms), 3), round(float(mv), 3)]
    return best_m


def _metrics_dict(y_true: np.ndarray, y_pred: np.ndarray, classes: tuple[str, ...]) -> dict:
    m = bench.metrics(y_true, y_pred, classes=classes)
    return {
        "accuracy": round(float(m["accuracy"]), 4),
        "macro_f1": round(float(m["macro_f1"]), 4),
        "per_class_f1": {c: round(float(m["per_class"][c]["f1"]), 4) for c in classes},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--models", default="7,8,11", help="Comma-separated beat model keys")
    ap.add_argument("--tag", default="phase2", help="Folder tag under models/trained_models/")
    ap.add_argument("--stage", choices=("float32", "int8"), default="float32")
    ap.add_argument("--out", default=str(MODELS_DIR / "calibration" / "phase3_ensemble_audit.json"))
    args = ap.parse_args()

    keys = [k.strip() for k in args.models.split(",") if k.strip()]
    base_dir = MODELS_DIR / "trained_models" / args.tag
    model_paths = {}
    for k in keys:
        p = base_dir / k / f"{args.stage}.tflite"
        if not p.is_file():
            raise SystemExit(f"Missing model: {p}")
        model_paths[k] = p

    beats = common_data.load_beats(task="beat")
    classes = tuple(beats["classes"])
    m_all = common_data.masks(beats, extra=True, deploy=True, task="beat")
    sets = ("val", "mitbih", "common", "svdb_incart")
    x_sets, y_sets = {}, {}
    for s in sets:
        idx = np.flatnonzero(m_all[s])
        x_sets[s] = {"window": beats["X"][idx][:, :, None], "rr": beats["rr"][idx]}
        y_sets[s] = beats["y"][idx]
        print(f"Split {s:12s}: {len(idx):,} beats", flush=True)

    probs_by_model = {k: {} for k in keys}
    indiv_report = {}
    weights = {}
    for k in keys:
        print(f"\nEvaluating {k}__{args.tag} ({args.stage})...", flush=True)
        for s in sets:
            probs_by_model[k][s] = _load_probs_tflite(model_paths[k], x_sets[s])
        mult = _fit_val_multipliers(y_sets["val"], probs_by_model[k]["val"], len(classes))
        val_f1_raw = _macro_f1(y_sets["val"], np.argmax(probs_by_model[k]["val"], axis=1), len(classes))
        weights[k] = max(0.01, val_f1_raw)
        rec = {"val_multipliers": mult, "argmax": {}, "val_calibrated": {}}
        for s in sets:
            rec["argmax"][s] = _metrics_dict(y_sets[s], np.argmax(probs_by_model[k][s], axis=1), classes)
            rec["val_calibrated"][s] = _metrics_dict(
                y_sets[s], np.argmax(probs_by_model[k][s] * np.array(mult, dtype=np.float32), axis=1), classes
            )
        indiv_report[k] = rec
        print(f"  {k} val_mult={mult} | mitbih argmax F1={rec['argmax']['mitbih']['macro_f1']:.4f} "
              f"-> cal={rec['val_calibrated']['mitbih']['macro_f1']:.4f} | "
              f"common acc={rec['val_calibrated']['common']['accuracy']*100:.2f}% "
              f"F1={rec['val_calibrated']['common']['macro_f1']:.4f}", flush=True)

    # Val-F1-weighted probability ensemble
    w_sum = sum(weights.values())
    norm_w = {k: round(weights[k] / w_sum, 4) for k in keys}
    ens_probs = {
        s: sum(norm_w[k] * probs_by_model[k][s] for k in keys)
        for s in sets
    }
    ens_mult = _fit_val_multipliers(y_sets["val"], ens_probs["val"], len(classes))
    ens_report = {"teacher_weights": norm_w, "val_multipliers": ens_mult, "argmax": {}, "val_calibrated": {}}
    for s in sets:
        ens_report["argmax"][s] = _metrics_dict(y_sets[s], np.argmax(ens_probs[s], axis=1), classes)
        ens_report["val_calibrated"][s] = _metrics_dict(
            y_sets[s], np.argmax(ens_probs[s] * np.array(ens_mult, dtype=np.float32), axis=1), classes
        )
    print(f"\n=== ENSEMBLE ({'+'.join(keys)}) weights={norm_w} mult={ens_mult} ===", flush=True)
    for s in ("mitbih", "common", "svdb_incart"):
        a = ens_report["argmax"][s]
        c = ens_report["val_calibrated"][s]
        print(f"  {s:12s} | argmax Acc={a['accuracy']*100:.2f}% F1={a['macro_f1']:.4f} {a['per_class_f1']} "
              f"| cal Acc={c['accuracy']*100:.2f}% F1={c['macro_f1']:.4f} {c['per_class_f1']}", flush=True)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "tag": args.tag,
        "stage": args.stage,
        "models": keys,
        "individual": indiv_report,
        "ensemble": ens_report,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nSaved -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
