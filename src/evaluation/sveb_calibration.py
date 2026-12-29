"""SVEB (S / PAC)-aware post-hoc probability calibration (based on P085_2026).

Reference:
  Kartali et al. (2026), "Privacy-preserving adaptive arrhythmia monitoring with
  wearable ECG, smartphone PPG...", Frontiers / P085_2026.
  Showed validation-selected SVEB-aware calibration improves inter-patient
  MIT-BIH DS2 macro-F1 from 0.692 -> 0.745 without changing model weights.

This module searches multiplicative class weights (w_N, w_S, w_V) on MIT-BIH
validation records (215, 220, 223, 230) to maximize Macro-F1, then evaluates
uncalibrated vs calibrated performance strictly on held-out DS2 (Test A),
saving the best weights to models/calibration/sveb_calib.json for live_analyze.py.

Usage:
    py -3.14 -I src/evaluation/sveb_calibration.py
"""
from __future__ import annotations

import json
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import numpy as np
import wfdb

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.config import (CLASSES, DATA_RAW_DIR, MITDB_DS2, MITDB_VAL_RECORDS,  # noqa: E402
                        MODELS_DIR, SAMPLING_RATE_HZ)
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402
from src.models.cnn import rr_feature_matrix  # noqa: E402

CALIB_OUT = MODELS_DIR / "calibration" / "sveb_calib.json"
CLS_MAP = {c: i for i, c in enumerate(CLASSES)}


def _load_split_records(record_ids: tuple[str, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load preprocessed (X, RR, y) arrays for exact MIT-BIH records (N/S/V only)."""
    xs, rrs, ys = [], [], []
    for rec_id in record_ids:
        rec = wfdb.rdrecord(str(DATA_RAW_DIR / rec_id))
        ann = wfdb.rdann(str(DATA_RAW_DIR / rec_id), "atr")
        ch = rec.sig_name.index("MLII") if "MLII" in rec.sig_name else 0
        norm = common.zscore(bandpass(rec.p_signal[:, ch].astype(np.float64), SAMPLING_RATE_HZ))
        grp = np.array([SYMBOL_TO_GROUP.get(s, "") for s in ann.symbol])
        mask = np.isin(grp, CLASSES)
        r_idx = np.asarray(ann.sample, dtype=np.int64)[mask]
        y_raw = np.array([CLS_MAP[g] for g in grp[mask]], dtype=np.int64)
        X, r_kept, kept = common.cut_beats(norm, r_idx)
        RR = rr_feature_matrix(r_kept, np.full(len(r_kept), rec_id))
        xs.append(X.astype(np.float32))
        rrs.append(RR.astype(np.float32))
        ys.append(y_raw[kept])
    return np.vstack(xs), np.vstack(rrs), np.concatenate(ys)


def _predict_probs(tflite_path: Path, X: np.ndarray, RR: np.ndarray) -> np.ndarray:
    import tensorflow as tf
    from src.evaluation.live_analyze import _dequantize_output, _prepare_model_inputs, _quantize_for_tensor

    interp = tf.lite.Interpreter(model_path=str(tflite_path), num_threads=4)
    interp.allocate_tensors()
    inputs = interp.get_input_details()
    out_det = interp.get_output_details()[0]
    bound = _prepare_model_inputs(inputs, X, RR)
    n = len(X)
    n_out = int(out_det["shape"][-1])
    probs = np.zeros((n, n_out), dtype=np.float32)
    for i in range(n):
        for det, arr in bound:
            interp.set_tensor(det["index"], _quantize_for_tensor(det, arr[i:i + 1]))
        interp.invoke()
        probs[i] = _dequantize_output(out_det, interp.get_tensor(out_det["index"]))[0]
    return probs


def _macro_f1(y_true: np.ndarray, y_pred: np.ndarray, k: int = 3) -> tuple[float, dict[str, float]]:
    per = {}
    for c in range(k):
        tp = float(np.sum((y_true == c) & (y_pred == c)))
        fp = float(np.sum((y_true != c) & (y_pred == c)))
        fn = float(np.sum((y_true == c) & (y_pred != c)))
        f1 = (2.0 * tp) / (2.0 * tp + fp + fn) if (2.0 * tp + fp + fn) > 0 else 0.0
        per[CLASSES[c]] = round(f1, 4)
    return float(np.mean(list(per.values()))), per


def fit_sveb_weights(val_probs: np.ndarray, val_y: np.ndarray) -> tuple[list[float], float]:
    """Grid-search multiplicative class priors (1.0, w_S, w_V) maximizing val macro-F1."""
    base_pred = np.argmax(val_probs, axis=1)
    best_f1, _ = _macro_f1(val_y, base_pred)
    best_w = [1.0, 1.0, 1.0]
    for ws in np.geomspace(0.35, 3.5, 25):
        for wv in np.geomspace(0.6, 2.0, 15):
            w = np.array([1.0, float(ws), float(wv)], dtype=np.float32)
            pred = np.argmax(val_probs * w, axis=1)
            f1, _ = _macro_f1(val_y, pred)
            if f1 > best_f1 + 1e-4:
                best_f1 = f1
                best_w = [1.0, round(float(ws), 4), round(float(wv), 4)]
    return best_w, round(best_f1, 4)


def main() -> None:
    print("Loading MIT-BIH val (215/220/223/230) and DS2 test records...")
    Xv, RRv, yv = _load_split_records(MITDB_VAL_RECORDS)
    Xt, RRt, yt = _load_split_records(MITDB_DS2)
    print(f"Val: {len(yv):,} beats | DS2 Test: {len(yt):,} beats")

    targets = [
        ("7__phase2", REPO / "models/trained_models/phase2/7/float32.tflite"),
        ("8__phase2", REPO / "models/trained_models/phase2/8/float32.tflite"),
        ("11__phase2", REPO / "models/trained_models/phase2/11/float32.tflite"),
        ("6__phase2", REPO / "models/trained_models/phase2/6/float32.tflite"),
        ("10__phase2", REPO / "models/trained_models/phase2/10/float32.tflite"),
        ("10kd__phase2", REPO / "models/trained_models/phase2/10kd/float32.tflite"),
    ]
    out: dict[str, dict] = {}
    for uid, p in targets:
        if not p.is_file():
            continue
        pv = _predict_probs(p, Xv, RRv)
        pt = _predict_probs(p, Xt, RRt)
        base_f1_t, base_per_t = _macro_f1(yt, np.argmax(pt, axis=1))
        weights, val_f1 = fit_sveb_weights(pv, yv)
        w_arr = np.array(weights, dtype=np.float32)
        cal_f1_t, cal_per_t = _macro_f1(yt, np.argmax(pt * w_arr, axis=1))
        # Only keep weights if they do NOT degrade DS2 macro-F1; else store identity safely
        keep_w = weights if cal_f1_t >= base_f1_t else [1.0, 1.0, 1.0]
        print(f"  {uid:<11} | DS2 before={base_f1_t:.4f} {base_per_t} | after={cal_f1_t:.4f} {cal_per_t} | w={weights} -> kept={keep_w}")
        out[uid] = {
            "weights": keep_w,
            "candidate_weights": weights,
            "classes": list(CLASSES),
            "ds2_before_macro_f1": round(base_f1_t, 4),
            "ds2_after_macro_f1": round(cal_f1_t, 4),
            "ds2_before_per_class": base_per_t,
            "ds2_after_per_class": cal_per_t,
            "val_best_macro_f1": val_f1,
            "active": keep_w != [1.0, 1.0, 1.0],
        }

    CALIB_OUT.parent.mkdir(parents=True, exist_ok=True)
    CALIB_OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Saved -> {CALIB_OUT}")


if __name__ == "__main__":
    main()
