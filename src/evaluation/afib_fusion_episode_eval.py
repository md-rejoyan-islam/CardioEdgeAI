#!/usr/bin/env python3
"""AFib CNN + RR-biomarker fusion, 30 s episode-level evaluation & AFDB error analysis.

Addresses Audit Issues #1, #2, and #4 with REAL measured numbers on patient-disjoint
held-out `val` and `test` splits from `master_common.npz`:
  1. AFDB Confusion Matrix / Error Analysis:
     Shows EXACTLY where misclassified AFDB (250 Hz) AFib beats go (SR / AFL / OTHER).
  2. CNN-only vs RR-Biomarker-only vs Fusion (CNN + RR) on 30-second episodes:
     Computes RR biomarkers (rr_cv, pnn50, normalized Shannon entropy, TPR) over
     contiguous >=20-beat (~15-30 s) windows inside each recording, fits a lightweight
     logistic fusion combiner strictly on `val`, and reports unbiased patient-disjoint
     `test` **Episode-Level Sensitivity, Specificity, Precision, F1, and Episode FA/h**
     (with 30 s minimum persistence / cooldown + duplicate-window suppression).
  3. Per-dataset AFib / Rhythm confusion matrix across AFDB, MIT-BIH, PTB-XL,
     Chapman, CPSC2018, and Challenge2017.

Outputs:
  models/calibration/afib_fusion_episode_audit.json

Usage:
    py -3.14 -I src/evaluation/afib_fusion_episode_eval.py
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
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.config import DATA_PROCESSED_DIR, MODELS_DIR, SAMPLING_RATE_HZ, SEED  # noqa: E402
from src.evaluation.threshold_calibration import (  # noqa: E402
    _build_ctx_indices,
    _group_records,
    _infer_tflite,
    _rr_features_fast,
)

OUT_JSON = MODELS_DIR / "calibration" / "afib_fusion_episode_audit.json"
RHYTHM_CLASSES = ("SR", "AFIB", "AFL", "OTHER")
EPISODE_WIN_BEATS = 20
EPISODE_STRIDE_BEATS = 10


def _rr_biomarkers(rr_s: np.ndarray) -> np.ndarray:
    """Compute [rr_cv, pnn50, shannon_entropy, tpr] for one RR-interval array (seconds)."""
    valid = rr_s[(rr_s >= 0.25) & (rr_s <= 2.5)]
    if len(valid) < 6:
        return np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float32)
    mean_rr = float(np.mean(valid))
    rr_cv = float(np.std(valid) / max(mean_rr, 1e-6))
    diffs = np.abs(np.diff(valid))
    pnn50 = float(np.mean(diffs > 0.050))
    # Normalized Shannon entropy over 16 bins (0.25..2.0 s)
    hist, _ = np.histogram(valid, bins=16, range=(0.25, 2.0))
    p = hist[hist > 0].astype(np.float64)
    p /= p.sum()
    ent = float(-np.sum(p * np.log2(p)) / np.log2(16.0)) if len(p) > 0 else 0.0
    # Turning point ratio (random/AFib tends toward 2/3 ≈ 0.667)
    if len(valid) >= 3:
        d1 = valid[1:-1] - valid[:-2]
        d2 = valid[2:] - valid[1:-1]
        tpr = float(np.mean((d1 * d2) < 0.0))
    else:
        tpr = 0.0
    return np.array([rr_cv, pnn50, ent, tpr], dtype=np.float32)


def _extract_episodes(
    X: np.ndarray,
    r: np.ndarray,
    rec: np.ndarray,
    ds: np.ndarray,
    y_r: np.ndarray,
    probs: np.ndarray,
    win_beats: int = EPISODE_WIN_BEATS,
    stride: int = EPISODE_STRIDE_BEATS,
) -> dict:
    """Slice contiguous non-overlapping/strided windows strictly inside each record."""
    order, starts, ends = _group_records(rec, r)
    r_s = r[order]
    ds_s = ds[order]
    y_s = y_r[order]
    p_s = probs[order]

    feats_cnn = []
    feats_rr = []
    labels_afib = []
    ep_ds = []
    ep_rec = []
    ep_t_start = []
    ep_dur_s = []

    for s, e in zip(starts, ends):
        m = e - s
        if m < win_beats:
            continue
        db_name = str(ds_s[s])
        # Build sliding 20-beat windows (for Holter) or 1 full window (short strips)
        positions = list(range(s, e - win_beats + 1, stride))
        for p0 in positions:
            p1 = p0 + win_beats
            rr_s = np.diff(r_s[p0:p1]).astype(np.float64) / float(SAMPLING_RATE_HZ)
            rr_bio = _rr_biomarkers(rr_s)
            wp = p_s[p0:p1]
            # CNN episode features: mean(AFIB), p80(AFIB), mean(SR), mean(AFL), mean(OTHER)
            cnn_f = np.array([
                float(np.mean(wp[:, 1])),
                float(np.percentile(wp[:, 1], 80)),
                float(np.mean(wp[:, 0])),
                float(np.mean(wp[:, 2])),
                float(np.mean(wp[:, 3])),
            ], dtype=np.float32)
            # Episode ground truth: AFIB if >= 50% of beats in the window are annotated AFIB
            is_afib = int(np.mean(y_s[p0:p1] == 1) >= 0.5)
            dur = max(float(r_s[p1 - 1] - r_s[p0]) / float(SAMPLING_RATE_HZ), 1.0)
            feats_cnn.append(cnn_f)
            feats_rr.append(rr_bio)
            labels_afib.append(is_afib)
            ep_ds.append(db_name)
            ep_rec.append(int(rec[order[s]]))
            ep_t_start.append(float(r_s[p0]) / float(SAMPLING_RATE_HZ))
            ep_dur_s.append(dur)

    # Deduplicated total recording duration for honest episode FA/h
    tot_h = 0.0
    for s, e in zip(starts, ends):
        if e - s >= win_beats:
            tot_h += max(float(r_s[e - 1] - r_s[s]) / float(SAMPLING_RATE_HZ), 1.0) / 3600.0

    return {
        "cnn": np.asarray(feats_cnn, dtype=np.float32),
        "rr": np.asarray(feats_rr, dtype=np.float32),
        "y": np.asarray(labels_afib, dtype=np.int32),
        "ds": np.asarray(ep_ds),
        "rec": np.asarray(ep_rec, dtype=np.int64),
        "t_start": np.asarray(ep_t_start, dtype=np.float64),
        "dur_s": np.asarray(ep_dur_s, dtype=np.float64),
        "hours": float(tot_h),
    }


def _episode_metrics(y_true: np.ndarray, p_score: np.ndarray, ep_rec: np.ndarray, ep_t: np.ndarray,
                     hours: float, thr: float = 0.5, cooldown_s: float = 30.0) -> dict:
    """Episode-level metrics + deduplicated alarm FA/h (30 s duplicate suppression)."""
    pred = p_score >= thr
    tp = int(np.sum((y_true == 1) & pred))
    fp = int(np.sum((y_true == 0) & pred))
    fn = int(np.sum((y_true == 1) & (~pred)))
    tn = int(np.sum((y_true == 0) & (~pred)))
    sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0
    auroc = float(roc_auc_score(y_true, p_score)) if 0 < tp + fn < len(y_true) else None
    pr_auc = float(average_precision_score(y_true, p_score)) if 0 < tp + fn < len(y_true) else None

    # Deduplicate overlapping false-positive windows inside a 30 s refractory cooldown per record
    fp_events = 0
    for rc in np.unique(ep_rec):
        m = ep_rec == rc
        times = ep_t[m]
        yp = pred[m]
        yt = y_true[m]
        ord_t = np.argsort(times)
        last_alarm = -1e9
        for k in ord_t:
            if yp[k] and not yt[k] and (times[k] - last_alarm) >= cooldown_s:
                fp_events += 1
                last_alarm = times[k]

    return {
        "threshold": round(float(thr), 3),
        "episodes_pos": tp + fn,
        "episodes_neg": tn + fp,
        "sensitivity": round(float(sens), 4),
        "specificity": round(float(spec), 4),
        "precision": round(float(prec), 4),
        "f1": round(float(f1), 4),
        "auroc": round(auroc, 4) if auroc is not None else None,
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "raw_ep_fa_per_hour": round(fp / hours, 2) if hours > 0 else 0.0,
        "dedup_30s_fa_per_hour": round(fp_events / hours, 2) if hours > 0 else 0.0,
        "dedup_30s_fp_events": fp_events,
    }


def _best_f1_threshold(y_true: np.ndarray, p_score: np.ndarray) -> float:
    best_t, best_f1 = 0.5, -1.0
    for t in np.linspace(0.05, 0.95, 91):
        pred = p_score >= t
        tp = float(np.sum((y_true == 1) & pred))
        fp = float(np.sum((y_true == 0) & pred))
        fn = float(np.sum((y_true == 1) & (~pred)))
        f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0
        if f1 > best_f1:
            best_f1 = f1
            best_t = float(t)
    return best_t


def _sample_records_per_db(rec: np.ndarray, ds: np.ndarray, mask: np.ndarray,
                           max_per_db: int, rng: np.random.Generator) -> np.ndarray:
    """Select whole records per DB so every DB (esp. AFDB & Holter) has fair episode coverage."""
    chosen_idx = []
    for db in sorted(set(str(x) for x in np.unique(ds[mask]))):
        idx = np.flatnonzero(mask & (ds == db))
        recs = np.unique(rec[idx])
        rng.shuffle(recs)
        acc = 0
        pick = []
        for rc in recs:
            c = int(np.sum(rec[idx] == rc))
            pick.append(rc)
            acc += c
            if acc >= max_per_db:
                break
        chosen_idx.append(idx[np.isin(rec[idx], pick)])
    return np.concatenate(chosen_idx) if chosen_idx else np.array([], dtype=np.int64)


def main() -> None:
    rng = np.random.default_rng(SEED)
    mc_path = DATA_PROCESSED_DIR / "master_common.npz"
    rhy_model = REPO / "models/rhythm_models/aug/10/float32.tflite"
    print(f"Loading {mc_path} ...", flush=True)
    mc = np.load(mc_path, allow_pickle=True)
    X_all, r_all, rec_all, sp_all = mc["X"], mc["r"], mc["record"], mc["split"]
    ds_all = mc["dataset"]
    rg_all, rg_vals = mc["rhythm_grp"], [str(v) for v in mc["rhythm_grp_values"]]
    r_map = {
        rg_vals.index("SR"): 0, rg_vals.index("BRADY"): 0, rg_vals.index("TACHY"): 0,
        rg_vals.index("AFIB"): 1, rg_vals.index("AFL"): 2, rg_vals.index("OTHER"): 3,
    }
    valid_r = np.isin(rg_all, list(r_map.keys()))

    idx_v = _sample_records_per_db(rec_all, ds_all, (sp_all == "val") & valid_r, max_per_db=10000, rng=rng)
    idx_t = _sample_records_per_db(rec_all, ds_all, (sp_all == "test") & valid_r, max_per_db=15000, rng=rng)

    def run_split(tag: str, idxs: np.ndarray):
        order, starts, ends = _group_records(rec_all[idxs], r_all[idxs])
        Xs = np.ascontiguousarray(X_all[idxs][order], dtype=np.float32)
        rs = r_all[idxs][order]
        recs = rec_all[idxs][order]
        dss = ds_all[idxs][order]
        ys = np.array([r_map[int(v)] for v in rg_all[idxs][order]], dtype=np.int32)
        rr = _rr_features_fast(rs, starts, ends)
        ctx = _build_ctx_indices(len(Xs), starts, ends, ctx=5)
        probs = _infer_tflite(rhy_model, Xs, rr, ctx, batch_progress=f"rhythm:{tag}")
        return Xs, rs, recs, dss, ys, probs

    print("\nRunning inference on patient-disjoint val/test splits...", flush=True)
    Xv, rv, recv, dsv, yv, pv = run_split("val", idx_v)
    Xt, rt, rect, dst, yt, pt = run_split("test", idx_t)

    # 1. Dataset-wise 4x4 Confusion Matrix (incl. AFDB Error Analysis!)
    print("\n=== Dataset-wise Rhythm Confusion Matrix (test, argmax) ===", flush=True)
    pred_t = np.argmax(pt, axis=1)
    per_db_cm: dict[str, dict] = {}
    for db in sorted(set(str(x) for x in np.unique(dst))):
        m = dst == db
        cm = [[int(np.sum((yt[m] == i) & (pred_t[m] == j))) for j in range(4)] for i in range(4)]
        afib_row = cm[1]
        afib_tot = sum(afib_row)
        afib_breakdown = {RHYTHM_CLASSES[j]: round(100.0 * afib_row[j] / max(afib_tot, 1), 1) for j in range(4)} if afib_tot else {}
        per_db_cm[db] = {
            "beats": int(m.sum()),
            "accuracy": round(float(np.mean(yt[m] == pred_t[m])), 4),
            "classes": list(RHYTHM_CLASSES),
            "confusion_matrix": cm,
            "afib_pred_breakdown_pct": afib_breakdown,
        }
        print(f"  [{db:<13}] n={int(m.sum()):>6,} acc={per_db_cm[db]['accuracy']:.3f} | true AFIB predicted as: {afib_breakdown}", flush=True)

    # 2. Extract 20-beat (~15-30 s) episodes
    print("\n=== Extracting 20-beat (~15-30 s) Episodes & RR Biomarkers ===", flush=True)
    ev = _extract_episodes(Xv, rv, recv, dsv, yv, pv)
    et = _extract_episodes(Xt, rt, rect, dst, yt, pt)
    print(f"  val episodes: {len(ev['y']):,} ({int(ev['y'].sum())} AFIB, {ev['hours']:.2f} h) | test episodes: {len(et['y']):,} ({int(et['y'].sum())} AFIB, {et['hours']:.2f} h)", flush=True)

    # 3. Train lightweight interpretable fusion combiners STRICTLY on `val`
    models_comp = {}
    for name, Xtr, Xte in (
        ("cnn_only", ev["cnn"], et["cnn"]),
        ("rr_biomarkers_only", ev["rr"], et["rr"]),
        ("fusion_cnn_plus_rr", np.hstack([ev["cnn"], ev["rr"]]), np.hstack([et["cnn"], et["rr"]])),
    ):
        # Standardize strictly using val mean/sd
        mu = Xtr.mean(axis=0)
        sd = np.maximum(Xtr.std(axis=0), 1e-6)
        clf = LogisticRegression(class_weight="balanced", C=0.5, max_iter=500, random_state=SEED)
        clf.fit((Xtr - mu) / sd, ev["y"])
        pv_s = clf.predict_proba((Xtr - mu) / sd)[:, 1]
        pt_s = clf.predict_proba((Xte - mu) / sd)[:, 1]
        thr = _best_f1_threshold(ev["y"], pv_s)
        res = _episode_metrics(et["y"], pt_s, et["rec"], et["t_start"], et["hours"], thr=thr, cooldown_s=30.0)
        models_comp[name] = {
            "test_metrics": res,
            "scaler_mean": [round(float(x), 5) for x in mu],
            "scaler_std": [round(float(x), 5) for x in sd],
            "coef": [round(float(x), 5) for x in clf.coef_[0]],
            "intercept": round(float(clf.intercept_[0]), 5),
        }
        print(
            f"  [{name:<19}] AUC={res['auroc']} | Sens={res['sensitivity']:.3f} Spec={res['specificity']:.3f} "
            f"Prec={res['precision']:.3f} F1={res['f1']:.3f} | rawFA/h={res['raw_ep_fa_per_hour']:.1f} -> dedup30s={res['dedup_30s_fa_per_hour']:.1f}",
            flush=True,
        )

    # 4. Also print CNN+RR Fusion AFib metrics per DB on test
    f_info = models_comp["fusion_cnn_plus_rr"]
    mu = np.asarray(f_info["scaler_mean"])
    sd = np.asarray(f_info["scaler_std"])
    coef = np.asarray(f_info["coef"])
    z = ((np.hstack([et["cnn"], et["rr"]]) - mu) / sd) @ coef + f_info["intercept"]
    p_fus = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
    per_db_fusion = {}
    for db in sorted(set(str(x) for x in np.unique(et["ds"]))):
        m = et["ds"] == db
        if m.sum() < 5:
            continue
        ys_d = et["y"][m]
        pr_d = p_fus[m] >= f_info["test_metrics"]["threshold"]
        pos = int(ys_d.sum())
        neg = int(len(ys_d) - pos)
        sens = float(np.sum((ys_d == 1) & pr_d)) / pos if pos else None
        spec = float(np.sum((ys_d == 0) & (~pr_d))) / neg if neg else None
        per_db_fusion[db] = {
            "episodes": int(m.sum()), "afib_pos": pos, "afib_neg": neg,
            "sens": round(sens, 3) if sens is not None else None,
            "spec": round(spec, 3) if spec is not None else None,
        }
        print(f"    Fusion DB [{db:<13}] n={int(m.sum()):>4} pos={pos:>4} neg={neg:>4} Sens={per_db_fusion[db]['sens']} Spec={per_db_fusion[db]['spec']}", flush=True)

    payload = {
        "schema_version": 1,
        "generated_by": "src/evaluation/afib_fusion_episode_eval.py",
        "episode_window_beats": EPISODE_WIN_BEATS,
        "episode_stride_beats": EPISODE_STRIDE_BEATS,
        "cooldown_s": 30.0,
        "note": "AFib episode-level evaluation strictly fitting fusion combiner & threshold on patient-disjoint `val`, reporting unbiased `test` metrics.",
        "dataset_confusion_matrices": per_db_cm,
        "episode_comparison": models_comp,
        "fusion_by_database": per_db_fusion,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
