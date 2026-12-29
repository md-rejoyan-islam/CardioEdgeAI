#!/usr/bin/env python3
"""AFib CNN + RR-biomarker + P-wave absence fusion, 20-beat episode evaluation & AFDB analysis.

Addresses Audit Issues #1, #2, #4, and the MIT-BIH AFib recall gap:
  - Uses 5 CNN rhythm summary features + 4 RR biomarkers (cv, pnn50, entropy, tpr)
    + 3 P-wave absence features (R-peak is at sample 144 -> P/PR window [65:125]):
      * p_energy_mean   : mean energy in P-wave region
      * p_peak_abs      : mean peak |x| in P-wave region
      * p_template_corr : mean Pearson r vs episode median P-wave template
        (high in organized SR/AFL, low/chaotic in AFib fibrillatory f-waves!)
  - Applies per-database equal sample weighting when fitting strictly on `val`
    so AFDB/CPSC2018 do not drown out MIT-BIH rate-controlled AFib episodes.
  - Reports BOTH `balanced` (max-F1) and `screening` (high-sensitivity) thresholds
    on unbiased patient-disjoint `test` episodes with 30 s duplicate suppression.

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
P_LO, P_HI = 65, 125  # 0.22 s .. 0.05 s before R-peak (sample 144 @ 360 Hz)


def _rr_biomarkers(rr_s: np.ndarray) -> np.ndarray:
    """Compute [rr_cv, pnn50, shannon_entropy, tpr] for one RR-interval array (seconds)."""
    valid = rr_s[(rr_s >= 0.25) & (rr_s <= 2.5)]
    if len(valid) < 6:
        return np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float32)
    mean_rr = float(np.mean(valid))
    rr_cv = float(np.std(valid) / max(mean_rr, 1e-6))
    diffs = np.abs(np.diff(valid))
    pnn50 = float(np.mean(diffs > 0.050))
    hist, _ = np.histogram(valid, bins=16, range=(0.25, 2.0))
    p = hist[hist > 0].astype(np.float64)
    p /= p.sum()
    ent = float(-np.sum(p * np.log2(p)) / np.log2(16.0)) if len(p) > 0 else 0.0
    if len(valid) >= 3:
        d1 = valid[1:-1] - valid[:-2]
        d2 = valid[2:] - valid[1:-1]
        tpr = float(np.mean((d1 * d2) < 0.0))
    else:
        tpr = 0.0
    return np.array([rr_cv, pnn50, ent, tpr], dtype=np.float32)


def _pwave_features(wins: np.ndarray) -> np.ndarray:
    """Compute [p_energy_mean, p_peak_abs, p_template_corr] from (n, 360) beat windows."""
    pw = wins[:, P_LO:P_HI].astype(np.float64)
    p_energy = float(np.mean(pw * pw))
    p_peak = float(np.mean(np.max(np.abs(pw), axis=1)))
    tmpl = np.median(pw, axis=0)
    tm_c = tmpl - tmpl.mean()
    tm_n = float(np.linalg.norm(tm_c))
    if tm_n < 1e-6:
        p_corr = 0.0
    else:
        pw_c = pw - pw.mean(axis=1, keepdims=True)
        norms = np.linalg.norm(pw_c, axis=1)
        valid = norms > 1e-6
        corrs = np.zeros(len(pw), dtype=np.float64)
        corrs[valid] = (pw_c[valid] @ tm_c) / (norms[valid] * tm_n)
        p_corr = float(np.mean(corrs))
    return np.array([p_energy, p_peak, p_corr], dtype=np.float32)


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
    order, starts, ends = _group_records(rec, r)
    X_s = X[order]
    r_s = r[order]
    ds_s = ds[order]
    y_s = y_r[order]
    p_s = probs[order]

    feats_cnn, feats_rr, feats_pw = [], [], []
    labels_afib, ep_ds, ep_rec, ep_t_start = [], [], [], []

    for s, e in zip(starts, ends):
        if (e - s) < win_beats:
            continue
        db_name = str(ds_s[s])
        for p0 in range(s, e - win_beats + 1, stride):
            p1 = p0 + win_beats
            rr_s = np.diff(r_s[p0:p1]).astype(np.float64) / float(SAMPLING_RATE_HZ)
            wp = p_s[p0:p1]
            feats_cnn.append(np.array([
                float(np.mean(wp[:, 1])),
                float(np.percentile(wp[:, 1], 80)),
                float(np.mean(wp[:, 0])),
                float(np.mean(wp[:, 2])),
                float(np.mean(wp[:, 3])),
            ], dtype=np.float32))
            feats_rr.append(_rr_biomarkers(rr_s))
            feats_pw.append(_pwave_features(X_s[p0:p1]))
            labels_afib.append(int(np.mean(y_s[p0:p1] == 1) >= 0.5))
            ep_ds.append(db_name)
            ep_rec.append(int(rec[order[s]]))
            ep_t_start.append(float(r_s[p0]) / float(SAMPLING_RATE_HZ))

    tot_h = 0.0
    for s, e in zip(starts, ends):
        if (e - s) >= win_beats:
            tot_h += max(float(r_s[e - 1] - r_s[s]) / float(SAMPLING_RATE_HZ), 1.0) / 3600.0

    return {
        "cnn": np.asarray(feats_cnn, dtype=np.float32),
        "rr": np.asarray(feats_rr, dtype=np.float32),
        "pw": np.asarray(feats_pw, dtype=np.float32),
        "y": np.asarray(labels_afib, dtype=np.int32),
        "ds": np.asarray(ep_ds),
        "rec": np.asarray(ep_rec, dtype=np.int64),
        "t_start": np.asarray(ep_t_start, dtype=np.float64),
        "hours": float(tot_h),
    }


def _episode_metrics(y_true: np.ndarray, p_score: np.ndarray, ep_rec: np.ndarray, ep_t: np.ndarray,
                     hours: float, thr: float = 0.5, cooldown_s: float = 30.0) -> dict:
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

    fp_events = 0
    for rc in np.unique(ep_rec):
        m = ep_rec == rc
        times, yp, yt = ep_t[m], pred[m], y_true[m]
        last_alarm = -1e9
        for k in np.argsort(times):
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


def _db_balanced_weights(ds: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Equalize total weight per database (and balance pos/neg inside each DB)."""
    w = np.ones(len(y), dtype=np.float64)
    dbs = np.unique(ds)
    for db in dbs:
        m = ds == db
        cnt = float(m.sum())
        if cnt > 0:
            w[m] = (len(y) / (len(dbs) * cnt))
    # Cap extreme weights so tiny DBs (e.g. 10 episodes) don't dominate
    return np.clip(w, 0.25, 4.0)


def _select_thresholds(y_true: np.ndarray, p_score: np.ndarray) -> tuple[float, float]:
    best_t, best_f1 = 0.5, -1.0
    scr_t, best_spec = 0.3, -1.0
    for t in np.linspace(0.05, 0.95, 91):
        pred = p_score >= t
        tp = float(np.sum((y_true == 1) & pred))
        fp = float(np.sum((y_true == 0) & pred))
        fn = float(np.sum((y_true == 1) & (~pred)))
        tn = float(np.sum((y_true == 0) & (~pred)))
        f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0
        sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        if f1 > best_f1:
            best_f1 = f1
            best_t = float(t)
        if sens >= 0.85 and spec > best_spec:
            best_spec = spec
            scr_t = float(t)
    return best_t, scr_t


def _sample_records_per_db(rec: np.ndarray, ds: np.ndarray, mask: np.ndarray,
                           max_per_db: int, rng: np.random.Generator) -> np.ndarray:
    chosen_idx = []
    for db in sorted(set(str(x) for x in np.unique(ds[mask]))):
        idx = np.flatnonzero(mask & (ds == db))
        recs = np.unique(rec[idx])
        rng.shuffle(recs)
        acc, pick = 0, []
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
    rhy_model = REPO / "models/rhythm_models/phase2/9/float32.tflite"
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

    # 1. Dataset-wise 4x4 Confusion Matrix (incl. AFDB Error Analysis)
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
        print(f"  [{db:<13}] n={int(m.sum()):>6,} acc={per_db_cm[db]['accuracy']:.3f} | true AFIB -> {afib_breakdown}", flush=True)

    # 2. Extract 20-beat episodes with CNN + RR + P-wave absence features
    print("\n=== Extracting 20-beat Episodes (CNN + RR + P-wave) ===", flush=True)
    ev = _extract_episodes(Xv, rv, recv, dsv, yv, pv)
    et = _extract_episodes(Xt, rt, rect, dst, yt, pt)
    sw_v = _db_balanced_weights(ev["ds"], ev["y"])
    print(f"  val: {len(ev['y']):,} ({int(ev['y'].sum())} AFIB, {ev['hours']:.2f} h) | test: {len(et['y']):,} ({int(et['y'].sum())} AFIB, {et['hours']:.2f} h)", flush=True)

    configs = (
        ("cnn_only", ev["cnn"], et["cnn"], None),
        ("rr_biomarkers_only", ev["rr"], et["rr"], None),
        ("fusion_cnn_plus_rr", np.hstack([ev["cnn"], ev["rr"]]), np.hstack([et["cnn"], et["rr"]]), sw_v),
        ("fusion_cnn_rr_pwave", np.hstack([ev["cnn"], ev["rr"], ev["pw"]]), np.hstack([et["cnn"], et["rr"], et["pw"]]), sw_v),
    )
    models_comp: dict[str, dict] = {}
    for name, Xtr, Xte, sw in configs:
        mu = Xtr.mean(axis=0)
        sd = np.maximum(Xtr.std(axis=0), 1e-6)
        clf = LogisticRegression(class_weight="balanced", C=0.5, max_iter=500, random_state=SEED)
        clf.fit((Xtr - mu) / sd, ev["y"], sample_weight=sw)
        pv_s = clf.predict_proba((Xtr - mu) / sd)[:, 1]
        pt_s = clf.predict_proba((Xte - mu) / sd)[:, 1]
        thr_bal, thr_scr = _select_thresholds(ev["y"], pv_s)
        res_bal = _episode_metrics(et["y"], pt_s, et["rec"], et["t_start"], et["hours"], thr=thr_bal, cooldown_s=30.0)
        res_scr = _episode_metrics(et["y"], pt_s, et["rec"], et["t_start"], et["hours"], thr=thr_scr, cooldown_s=30.0)
        models_comp[name] = {
            "test_metrics": res_bal,
            "test_screening": res_scr,
            "screening_threshold": round(thr_scr, 3),
            "db_balanced": sw is not None,
            "n_features": int(Xtr.shape[1]),
            "scaler_mean": [round(float(x), 5) for x in mu],
            "scaler_std": [round(float(x), 5) for x in sd],
            "coef": [round(float(x), 5) for x in clf.coef_[0]],
            "intercept": round(float(clf.intercept_[0]), 5),
        }
        print(
            f"  [{name:<20}] AUC={res_bal['auroc']} | "
            f"bal({res_bal['threshold']:.2f}): Sens={res_bal['sensitivity']:.3f} Spec={res_bal['specificity']:.3f} F1={res_bal['f1']:.3f} dedup={res_bal['dedup_30s_fa_per_hour']:.1f} | "
            f"scr({res_scr['threshold']:.2f}): Sens={res_scr['sensitivity']:.3f} Spec={res_scr['specificity']:.3f} dedup={res_scr['dedup_30s_fa_per_hour']:.1f}",
            flush=True,
        )

    # 3. Per-database breakdown of the best fusion model (`fusion_cnn_rr_pwave`)
    f_info = models_comp["fusion_cnn_rr_pwave"]
    mu = np.asarray(f_info["scaler_mean"])
    sd = np.asarray(f_info["scaler_std"])
    coef = np.asarray(f_info["coef"])
    z = ((np.hstack([et["cnn"], et["rr"], et["pw"]]) - mu) / sd) @ coef + f_info["intercept"]
    p_fus = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
    per_db_fusion: dict[str, dict] = {}
    print("\n  Per-DB AFib (fusion_cnn_rr_pwave — bal vs screening):", flush=True)
    for db in sorted(set(str(x) for x in np.unique(et["ds"]))):
        m = et["ds"] == db
        if m.sum() < 5:
            continue
        ys_d = et["y"][m]
        pr_bal = p_fus[m] >= f_info["test_metrics"]["threshold"]
        pr_scr = p_fus[m] >= f_info["screening_threshold"]
        pos, neg = int(ys_d.sum()), int(len(ys_d) - ys_d.sum())
        row = {
            "episodes": int(m.sum()), "afib_pos": pos, "afib_neg": neg,
            "sens_bal": round(float(np.sum((ys_d == 1) & pr_bal)) / pos, 3) if pos else None,
            "spec_bal": round(float(np.sum((ys_d == 0) & (~pr_bal))) / neg, 3) if neg else None,
            "sens_scr": round(float(np.sum((ys_d == 1) & pr_scr)) / pos, 3) if pos else None,
            "spec_scr": round(float(np.sum((ys_d == 0) & (~pr_scr))) / neg, 3) if neg else None,
        }
        per_db_fusion[db] = row
        print(f"    [{db:<13}] n={row['episodes']:>4} pos={pos:>3} | bal: Sens={row['sens_bal']} Spec={row['spec_bal']} | scr: Sens={row['sens_scr']} Spec={row['spec_scr']}", flush=True)

    payload = {
        "schema_version": 2,
        "generated_by": "src/evaluation/afib_fusion_episode_eval.py",
        "episode_window_beats": EPISODE_WIN_BEATS,
        "episode_stride_beats": EPISODE_STRIDE_BEATS,
        "pwave_window_samples": [P_LO, P_HI],
        "cooldown_s": 30.0,
        "note": "Upgraded AFib episode fusion (5 CNN + 4 RR + 3 P-wave absence features, per-DB balanced sample weights strictly on `val`).",
        "dataset_confusion_matrices": per_db_cm,
        "episode_comparison": models_comp,
        "fusion_by_database": per_db_fusion,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
