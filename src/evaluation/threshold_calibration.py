#!/usr/bin/env python3
"""Per-class threshold calibration & clinical sensitivity/specificity + FA/h audit.

Evaluates CardioEdgeAI's primary patient-disjoint models strictly on held-out
validation (`val`) and test (`test`) splits:
  - Beat   (`10__aug`,       N/S/V)         on master_common.npz
  - Rhythm (`rhythm_10__aug`, SR/AFIB/AFL/OTHER) on master_common.npz
  - Beat7  (`10__beat7_aug`, N/L/R/S/V/F/Q) on master_beat7_diverse.npz

Thresholds are fitted EXCLUSIVELY on `val` (zero test leakage) and evaluated
on `test` to measure unbiased:
  - Sensitivity (Recall / TPR), Specificity (TNR), Precision (PPV), NPV, F1
  - FPR, FNR, AUROC, PR-AUC
  - Raw beat/window False Alarms per Hour (FA/h)
  - Debounced wearable Alarm FA/h (10 s cooldown + persistence rule)

Three operating points are calibrated per class on `val`:
  1. `balanced`          -> maximizes F1 on `val`
  2. `high_sensitivity`  -> lowest threshold with Sensitivity >= 0.90 on `val`
  3. `low_false_alarm`   -> lowest threshold with Specificity >= 0.98 on `val`

Outputs:
  models/calibration/per_class_thresholds.json

Usage:
    py -3.14 -I src/evaluation/threshold_calibration.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.config import DATA_PROCESSED_DIR, MODELS_DIR, SAMPLING_RATE_HZ, SEED  # noqa: E402
from src.models.cnn import RR_MEAN_S, RR_STD_S  # noqa: E402

OUT_JSON = MODELS_DIR / "calibration" / "per_class_thresholds.json"
BEAT_CLASSES = ("N", "S", "V")
RHYTHM_CLASSES = ("SR", "AFIB", "AFL", "OTHER")
BEAT7_CLASSES = ("N", "L", "R", "S", "V", "F", "Q")
NORMAL_CLASSES = {"N", "SR"}
COOLDOWN_SAMPLES = int(10.0 * SAMPLING_RATE_HZ)  # Matches kRhythmBuzzCooldownMs = 10 s


def _group_records(rec_ids: np.ndarray, r_idx: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return sort permutation, group start indices, and group end indices (O(N log N))."""
    order = np.lexsort((r_idx, rec_ids))
    rec_sorted = rec_ids[order]
    boundaries = np.flatnonzero(rec_sorted[1:] != rec_sorted[:-1]) + 1
    starts = np.concatenate(([0], boundaries))
    ends = np.concatenate((boundaries, [len(order)]))
    return order, starts, ends


def _rr_features_fast(r_sorted: np.ndarray, starts: np.ndarray, ends: np.ndarray) -> np.ndarray:
    """Exact same RR features as cnn.rr_feature_matrix, in O(N) on grouped records."""
    n = len(r_sorted)
    feats = np.zeros((n, 4), dtype=np.float32)
    inv_fs = 1.0 / float(SAMPLING_RATE_HZ)
    inv_std = 1.0 / RR_STD_S
    for s, e in zip(starts, ends):
        m = e - s
        if m <= 1:
            feats[s:e, 0] = 0.0
            feats[s:e, 1] = 0.0
            feats[s:e, 2] = 0.0
            feats[s:e, 3] = 0.0
            continue
        rr = np.diff(r_sorted[s:e]).astype(np.float64) * inv_fs
        pre = np.empty(m, dtype=np.float64)
        pre[0] = rr[0]
        pre[1:] = rr
        post = np.empty(m, dtype=np.float64)
        post[:-1] = rr
        post[-1] = rr[-1]
        csum = np.concatenate(([0.0], np.cumsum(rr)))
        k = np.arange(m)
        lo = np.maximum(0, k - 5)
        cnt = k - lo
        local = np.where(cnt > 0, (csum[k] - csum[lo]) / np.maximum(cnt, 1), pre)
        ratio = np.where(local > 0.0, (pre / local - 1.0) * inv_std, 0.0)
        feats[s:e, 0] = (pre - RR_MEAN_S) * inv_std
        feats[s:e, 1] = (post - RR_MEAN_S) * inv_std
        feats[s:e, 2] = (local - RR_MEAN_S) * inv_std
        feats[s:e, 3] = ratio
    return feats


def _build_ctx_indices(n: int, starts: np.ndarray, ends: np.ndarray, ctx: int = 5) -> np.ndarray:
    """For every beat in grouped records, compute clamped preceding context indices (n, ctx)."""
    base = np.arange(n)
    rec_start = np.empty(n, dtype=np.int64)
    for s, e in zip(starts, ends):
        rec_start[s:e] = s
    offsets = np.arange(ctx - 1, -1, -1)
    idx = np.maximum(base[:, None] - offsets[None, :], rec_start[:, None])
    return idx


def _recording_hours(r_sorted: np.ndarray, starts: np.ndarray, ends: np.ndarray) -> float:
    """Total duration in hours across evaluated recordings (minimum 1.0 s per 1-beat clip)."""
    total_s = 0.0
    for s, e in zip(starts, ends):
        if e - s >= 2:
            dur = float(r_sorted[e - 1] - r_sorted[s]) / float(SAMPLING_RATE_HZ)
            total_s += max(dur, 1.0)
        else:
            total_s += 1.0
    return total_s / 3600.0


def _sample_whole_records(
    rec_ids: np.ndarray,
    max_beats: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Select whole records uniformly at random (preserves true natural prevalence!)."""
    uniq, counts = np.unique(rec_ids, return_counts=True)
    if int(counts.sum()) <= max_beats:
        return np.ones(len(rec_ids), dtype=bool)
    perm = rng.permutation(len(uniq))
    chosen: list = []
    acc = 0
    for idx in perm:
        chosen.append(uniq[idx])
        acc += int(counts[idx])
        if acc >= max_beats:
            break
    return np.isin(rec_ids, np.asarray(chosen))


def _infer_tflite(
    tflite_path: Path,
    X: np.ndarray,
    RR: np.ndarray,
    ctx_idx: np.ndarray,
    batch_progress: str = "",
) -> np.ndarray:
    """Run TFLite inference beat-by-beat with strict per-record 5-beat context."""
    import re
    import tensorflow as tf

    interp = tf.lite.Interpreter(model_path=str(tflite_path), num_threads=4)
    interp.allocate_tensors()
    inputs = interp.get_input_details()
    out_det = interp.get_output_details()[0]
    n_out = int(out_det["shape"][-1])
    n = len(X)
    probs = np.zeros((n, n_out), dtype=np.float32)

    # Pre-map input tensor slots
    slot_map = []
    for d in inputs:
        name = d.get("name", "")
        m = re.search(r"beat_(\d+)", name)
        shp = tuple(int(s) for s in d["shape"])
        if m:
            slot_map.append((d["index"], "beat_slot", int(m.group(1)), d["dtype"], d["quantization"]))
        elif shp[1:] == (4,):
            slot_map.append((d["index"], "rr", 0, d["dtype"], d["quantization"]))
        else:
            slot_map.append((d["index"], "beat_single", 0, d["dtype"], d["quantization"]))

    # Detect quantization once
    out_dtype = out_det["dtype"]
    out_scale, out_zp = out_det["quantization"]
    out_idx = out_det["index"]

    t0 = time.perf_counter()
    for i in range(n):
        c_row = ctx_idx[i]
        for tidx, kind, slot, dtype, q in slot_map:
            if kind == "beat_slot":
                arr = X[c_row[slot]][None, :, None]
            elif kind == "rr":
                arr = RR[i : i + 1]
            else:
                arr = X[i][None, :, None]
            if dtype == np.int8:
                sc, zp = q
                arr = np.clip(np.round(arr / (sc or 1.0)) + zp, -128, 127).astype(np.int8)
            elif dtype == np.uint8:
                sc, zp = q
                arr = np.clip(np.round(arr / (sc or 1.0)) + zp, 0, 255).astype(np.uint8)
            interp.set_tensor(tidx, arr)
        interp.invoke()
        raw = interp.get_tensor(out_idx)[0]
        if out_dtype in (np.int8, np.uint8):
            p = (raw.astype(np.float32) - out_zp) * (out_scale or 1.0)
            p = np.clip(p, 0.0, None)
            s = float(p.sum())
            probs[i] = p / s if s > 1e-8 else p
        else:
            probs[i] = raw
        if batch_progress and (i + 1) % 25000 == 0:
            el = time.perf_counter() - t0
            print(f"    {batch_progress}: {i + 1:,}/{n:,} ({el:.1f}s)", flush=True)

    el = time.perf_counter() - t0
    print(f"    {batch_progress}: DONE {n:,} beats in {el:.1f}s ({1000.0 * el / max(n, 1):.3f} ms/beat)", flush=True)
    return probs


def _debounced_fp_alarms(
    y_true_bin: np.ndarray,
    y_pred_bin: np.ndarray,
    r_sorted: np.ndarray,
    starts: np.ndarray,
    ends: np.ndarray,
    min_run: int,
) -> int:
    """Count false-positive alarm events after persistence (min_run) + 10 s cooldown."""
    alarms = 0
    for s, e in zip(starts, ends):
        run = 0
        last_alarm_r = -10**12
        for i in range(s, e):
            if y_pred_bin[i]:
                run += 1
                if run >= min_run and (int(r_sorted[i]) - last_alarm_r) >= COOLDOWN_SAMPLES:
                    # True false alarm only if the triggering beat is NOT actually positive
                    if not y_true_bin[i]:
                        alarms += 1
                        last_alarm_r = int(r_sorted[i])
            else:
                run = 0
    return alarms


def _binary_metrics(
    y_true_bin: np.ndarray,
    y_pred_bin: np.ndarray,
    p_col: np.ndarray,
    hours: float,
    r_sorted: np.ndarray,
    starts: np.ndarray,
    ends: np.ndarray,
    min_run: int,
    include_auc: bool = True,
) -> dict:
    tp = int(np.sum(y_true_bin & y_pred_bin))
    fp = int(np.sum((~y_true_bin) & y_pred_bin))
    fn = int(np.sum(y_true_bin & (~y_pred_bin)))
    tn = int(np.sum((~y_true_bin) & (~y_pred_bin)))

    sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    npv = tn / (tn + fn) if (tn + fn) > 0 else 0.0
    f1 = (2.0 * tp) / (2.0 * tp + fp + fn) if (2.0 * tp + fp + fn) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0

    raw_fa_h = fp / hours if hours > 0 else 0.0
    debounced_fp = _debounced_fp_alarms(y_true_bin, y_pred_bin, r_sorted, starts, ends, min_run=min_run)
    debounced_fa_h = debounced_fp / hours if hours > 0 else 0.0

    out = {
        "support_pos": tp + fn,
        "support_neg": tn + fp,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "sensitivity": round(float(sens), 4),
        "specificity": round(float(spec), 4),
        "precision": round(float(prec), 4),
        "npv": round(float(npv), 4),
        "f1": round(float(f1), 4),
        "fpr": round(float(fpr), 4),
        "fnr": round(float(fnr), 4),
        "raw_fa_per_hour": round(float(raw_fa_h), 2),
        "debounced_fa_per_hour": round(float(debounced_fa_h), 2),
        "debounced_fp_events": debounced_fp,
    }
    if include_auc:
        if 0 < tp + fn < len(y_true_bin):
            out["auroc"] = round(float(roc_auc_score(y_true_bin.astype(np.int32), p_col)), 4)
            out["pr_auc"] = round(float(average_precision_score(y_true_bin.astype(np.int32), p_col)), 4)
        else:
            out["auroc"] = None
            out["pr_auc"] = None
    return out


def _calibrate_thresholds_on_val(val_probs: np.ndarray, val_y: np.ndarray, c: int) -> dict[str, dict]:
    """Grid-search per-class probability threshold ONLY on `val`."""
    y_bin = val_y == c
    p_col = val_probs[:, c]
    n_pos = int(np.sum(y_bin))
    n_neg = int(len(y_bin) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return {
            "balanced": {"threshold": 0.5, "val_sens": 0.0, "val_spec": 0.0, "val_f1": 0.0},
            "high_sensitivity": {"threshold": 0.5, "val_sens": 0.0, "val_spec": 0.0, "val_f1": 0.0, "target_met": False},
            "low_false_alarm": {"threshold": 0.5, "val_sens": 0.0, "val_spec": 0.0, "val_f1": 0.0, "target_met": False},
        }

    grid = np.linspace(0.05, 0.95, 181)
    best_bal = (-1.0, 0.5, 0.0, 0.0)
    best_hs = None
    best_lfa = None
    hs_fallback = (-1.0, 0.05, 0.0, 0.0)
    lfa_fallback = (-1.0, 0.95, 0.0, 0.0)

    for thr in grid:
        pred = p_col >= thr
        tp = float(np.sum(y_bin & pred))
        fp = float(np.sum((~y_bin) & pred))
        fn = float(n_pos - tp)
        tn = float(n_neg - fp)
        sens = tp / n_pos
        spec = tn / n_neg
        f1 = (2.0 * tp) / (2.0 * tp + fp + fn) if (2.0 * tp + fp + fn) > 0 else 0.0

        if f1 > best_bal[0]:
            best_bal = (f1, float(thr), sens, spec)
        # Highest specificity while keeping sensitivity >= 0.90
        if sens >= 0.90:
            if best_hs is None or spec > best_hs[0]:
                best_hs = (spec, float(thr), sens, f1)
        if sens > hs_fallback[0]:
            hs_fallback = (sens, float(thr), spec, f1)
        # Highest sensitivity while keeping specificity >= 0.98
        if spec >= 0.98:
            if best_lfa is None or sens > best_lfa[0]:
                best_lfa = (sens, float(thr), spec, f1)
        if spec > lfa_fallback[0]:
            lfa_fallback = (spec, float(thr), sens, f1)

    if best_hs is not None:
        hs_entry = {"threshold": round(best_hs[1], 3), "val_sens": round(best_hs[2], 4),
                    "val_spec": round(best_hs[0], 4), "val_f1": round(best_hs[3], 4), "target_met": True}
    else:
        hs_entry = {"threshold": round(hs_fallback[1], 3), "val_sens": round(hs_fallback[0], 4),
                    "val_spec": round(hs_fallback[2], 4), "val_f1": round(hs_fallback[3], 4), "target_met": False}

    if best_lfa is not None:
        lfa_entry = {"threshold": round(best_lfa[1], 3), "val_sens": round(best_lfa[0], 4),
                     "val_spec": round(best_lfa[2], 4), "val_f1": round(best_lfa[3], 4), "target_met": True}
    else:
        lfa_entry = {"threshold": round(lfa_fallback[1], 3), "val_sens": round(lfa_fallback[2], 4),
                     "val_spec": round(lfa_fallback[0], 4), "val_f1": round(lfa_fallback[3], 4), "target_met": False}

    return {
        "balanced": {"threshold": round(best_bal[1], 3), "val_sens": round(best_bal[2], 4),
                     "val_spec": round(best_bal[3], 4), "val_f1": round(best_bal[0], 4)},
        "high_sensitivity": hs_entry,
        "low_false_alarm": lfa_entry,
    }


def _evaluate_task(
    task_name: str,
    uid: str,
    model_path: Path,
    classes: tuple[str, ...],
    val_pack: tuple,
    test_pack: tuple,
    min_run_map: dict[str, int],
    note: str,
) -> dict:
    print(f"\n=== Calibrating {task_name} ({uid}) ===", flush=True)
    Xv, RRv, yv, rv, sv, ev, ctxv, hv = val_pack
    Xt, RRt, yt, rt, st, et, ctxt, ht = test_pack
    print(f"  val: {len(yv):,} beats ({hv:.2f} h) | test: {len(yt):,} beats ({ht:.2f} h)", flush=True)

    pv = _infer_tflite(model_path, Xv, RRv, ctxv, batch_progress=f"{uid} val")
    pt = _infer_tflite(model_path, Xt, RRt, ctxt, batch_progress=f"{uid} test")

    argmax_t = np.argmax(pt, axis=1)
    k = len(classes)
    confusion = [[int(np.sum((yt == i) & (argmax_t == j))) for j in range(k)] for i in range(k)]

    per_class: dict[str, dict] = {}
    for c, cls in enumerate(classes):
        y_true_bin = yt == c
        min_run = min_run_map.get(cls, 2)
        cals = _calibrate_thresholds_on_val(pv, yv, c)

        m_argmax = _binary_metrics(y_true_bin, argmax_t == c, pt[:, c], ht, rt, st, et, min_run=min_run, include_auc=True)
        m_bal = _binary_metrics(y_true_bin, pt[:, c] >= cals["balanced"]["threshold"], pt[:, c], ht, rt, st, et, min_run=min_run, include_auc=False)
        m_hs = _binary_metrics(y_true_bin, pt[:, c] >= cals["high_sensitivity"]["threshold"], pt[:, c], ht, rt, st, et, min_run=min_run, include_auc=False)
        m_lfa = _binary_metrics(y_true_bin, pt[:, c] >= cals["low_false_alarm"]["threshold"], pt[:, c], ht, rt, st, et, min_run=min_run, include_auc=False)

        per_class[cls] = {
            "is_normal": cls in NORMAL_CLASSES,
            "debounce_min_run": min_run,
            "val_thresholds": cals,
            "test_argmax": m_argmax,
            "test_balanced": m_bal,
            "test_high_sensitivity": m_hs,
            "test_low_false_alarm": m_lfa,
        }
        print(
            f"  [{cls:<5}] AUC={m_argmax['auroc']} | "
            f"argmax: Sens={m_argmax['sensitivity']:.3f} Spec={m_argmax['specificity']:.3f} F1={m_argmax['f1']:.3f} FA/h={m_argmax['raw_fa_per_hour']:.1f} (deb={m_argmax['debounced_fa_per_hour']:.1f}) | "
            f"bal(thr={cals['balanced']['threshold']:.2f}): Sens={m_bal['sensitivity']:.3f} Spec={m_bal['specificity']:.3f} F1={m_bal['f1']:.3f} | "
            f"hiSens(thr={cals['high_sensitivity']['threshold']:.2f}): Sens={m_hs['sensitivity']:.3f} Spec={m_hs['specificity']:.3f} | "
            f"lowFA(thr={cals['low_false_alarm']['threshold']:.2f}): Sens={m_lfa['sensitivity']:.3f} Spec={m_lfa['specificity']:.3f} debFA/h={m_lfa['debounced_fa_per_hour']:.1f}",
            flush=True,
        )

    macro_f1_argmax = float(np.mean([per_class[c]["test_argmax"]["f1"] for c in classes]))
    macro_f1_bal = float(np.mean([per_class[c]["test_balanced"]["f1"] for c in classes]))
    return {
        "task": task_name,
        "uid": uid,
        "model_path": str(model_path.relative_to(REPO)).replace("\\", "/"),
        "classes": list(classes),
        "note": note,
        "cooldown_s": COOLDOWN_SAMPLES / float(SAMPLING_RATE_HZ),
        "val_beats": int(len(yv)),
        "val_hours": round(hv, 2),
        "test_beats": int(len(yt)),
        "test_hours": round(ht, 2),
        "test_macro_f1_argmax": round(macro_f1_argmax, 4),
        "test_macro_f1_balanced_thr": round(macro_f1_bal, 4),
        "test_confusion_argmax": confusion,
        "per_class": per_class,
    }


def _pack_split(X: np.ndarray, r: np.ndarray, rec: np.ndarray, y: np.ndarray, max_beats: int, rng: np.random.Generator):
    keep = _sample_whole_records(rec, max_beats=max_beats, rng=rng)
    Xk = np.ascontiguousarray(X[keep], dtype=np.float32)
    rk = r[keep]
    reck = rec[keep]
    yk = y[keep]
    order, starts, ends = _group_records(reck, rk)
    Xs = np.ascontiguousarray(Xk[order], dtype=np.float32)
    rs = rk[order]
    ys = yk[order]
    rr = _rr_features_fast(rs, starts, ends)
    ctx = _build_ctx_indices(len(Xs), starts, ends, ctx=5)
    hrs = _recording_hours(rs, starts, ends)
    return (Xs, rr, ys, rs, starts, ends, ctx, hrs)


def main() -> None:
    rng = np.random.default_rng(SEED)
    results: dict[str, dict] = {}

    # 1. Load master_common.npz for Beat (N/S/V) and Rhythm (SR/AFIB/AFL/OTHER)
    mc_path = DATA_PROCESSED_DIR / "master_common.npz"
    print(f"Loading {mc_path} ...", flush=True)
    mc = np.load(mc_path, allow_pickle=True)
    X_all = mc["X"]
    r_all = mc["r"]
    rec_all = mc["record"]
    sp_all = mc["split"]
    y_all = mc["y"]
    y_vals = [str(v) for v in mc["y_values"]]
    rg_all = mc["rhythm_grp"]
    rg_vals = [str(v) for v in mc["rhythm_grp_values"]]

    # Beat (N/S/V) — best Phase 2 model: 7__phase2 (DS-CNN + RR)
    beat_model = REPO / "models/trained_models/phase2/7/float32.tflite"
    if beat_model.is_file():
        b_map = {y_vals.index(c): i for i, c in enumerate(BEAT_CLASSES)}
        valid_b = np.isin(y_all, list(b_map.keys()))
        y_b = np.full(len(y_all), -1, dtype=np.int32)
        for src_i, dst_i in b_map.items():
            y_b[y_all == src_i] = dst_i

        mv = (sp_all == "val") & valid_b
        mt = (sp_all == "test") & valid_b
        val_pack = _pack_split(X_all[mv], r_all[mv], rec_all[mv], y_b[mv], max_beats=40000, rng=rng)
        test_pack = _pack_split(X_all[mt], r_all[mt], rec_all[mt], y_b[mt], max_beats=80000, rng=rng)
        results["7__phase2"] = _evaluate_task(
            "beat", "7__phase2", beat_model, BEAT_CLASSES, val_pack, test_pack,
            min_run_map={"N": 1, "S": 2, "V": 2},
            note="Patient-disjoint whole-record natural-prevalence sample from master_common.npz (N/S/V).",
        )

    # Rhythm (SR/AFIB/AFL/OTHER — collapses BRADY/TACHY into SR matching live_analyze.py)
    rhy_targets = [
        ("rhythm_9__phase2", REPO / "models/rhythm_models/phase2/9/float32.tflite"),
        ("rhythm_8__phase2", REPO / "models/rhythm_models/phase2/8/float32.tflite"),
    ]
    r_map = {
        rg_vals.index("SR"): 0,
        rg_vals.index("BRADY"): 0,
        rg_vals.index("TACHY"): 0,
        rg_vals.index("AFIB"): 1,
        rg_vals.index("AFL"): 2,
        rg_vals.index("OTHER"): 3,
    }
    valid_r = np.isin(rg_all, list(r_map.keys()))
    y_r = np.full(len(rg_all), -1, dtype=np.int32)
    for src_i, dst_i in r_map.items():
        y_r[rg_all == src_i] = dst_i
    mv_r = (sp_all == "val") & valid_r
    mt_r = (sp_all == "test") & valid_r
    val_pack_r = _pack_split(X_all[mv_r], r_all[mv_r], rec_all[mv_r], y_r[mv_r], max_beats=40000, rng=rng)
    test_pack_r = _pack_split(X_all[mt_r], r_all[mt_r], rec_all[mt_r], y_r[mt_r], max_beats=80000, rng=rng)
    for r_uid, rhy_model in rhy_targets:
        if rhy_model.is_file():
            results[r_uid] = _evaluate_task(
                "rhythm", r_uid, rhy_model, RHYTHM_CLASSES, val_pack_r, test_pack_r,
                min_run_map={"SR": 1, "AFIB": 6, "AFL": 6, "OTHER": 4},
                note="Patient-disjoint whole-record natural-prevalence sample from master_common.npz (BRADY/TACHY collapsed to SR). Debounce uses 6/10-like persistence (6 consecutive for AFIB/AFL, 4 for OTHER) + 10 s cooldown.",
            )

    del mc, X_all, r_all, rec_all, sp_all, y_all, rg_all

    # 2. Beat7 (N/L/R/S/V/F/Q) on master_beat7_diverse.npz — best Phase 2 Beat7 INT8: 11__beat7_phase2
    b7_path = DATA_PROCESSED_DIR / "master_beat7_diverse.npz"
    b7_model = REPO / "models/trained_models/beat7_phase2/11/float32.tflite"
    if b7_path.is_file() and b7_model.is_file():
        print(f"\nLoading {b7_path} ...", flush=True)
        b7 = np.load(b7_path, allow_pickle=True)
        X7 = b7["X"]
        r7 = b7["r"]
        rec7 = b7["record"]
        sp7 = b7["split"]
        yb7_str = b7["y_beat7"]
        b7_map = {c: i for i, c in enumerate(BEAT7_CLASSES)}
        y7 = np.array([b7_map.get(str(v), -1) for v in yb7_str], dtype=np.int32)
        valid7 = y7 >= 0
        mv = (sp7 == "val") & valid7
        mt = (sp7 == "test") & valid7
        val_pack = _pack_split(X7[mv], r7[mv], rec7[mv], y7[mv], max_beats=40000, rng=rng)
        test_pack = _pack_split(X7[mt], r7[mt], rec7[mt], y7[mt], max_beats=60000, rng=rng)
        results["11__beat7_phase2"] = _evaluate_task(
            "beat7", "11__beat7_phase2", b7_model, BEAT7_CLASSES, val_pack, test_pack,
            min_run_map={"N": 1, "L": 3, "R": 3, "S": 2, "V": 2, "F": 2, "Q": 3},
            note="Patient-disjoint cohort from master_beat7_diverse.npz (expanded L/R/Q diversity). NOTE: cohort includes PTB-XL/Chapman dx-inherited beats; prevalence-independent Sensitivity/Specificity/AUROC are most informative.",
        )

    payload = {
        "schema_version": 1,
        "generated_by": "src/evaluation/threshold_calibration.py",
        "calibration_policy": "Thresholds fitted STRICTLY on patient-disjoint `val`; all reported clinical metrics evaluated on held-out `test`.",
        "seed": SEED,
        "models": results,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
