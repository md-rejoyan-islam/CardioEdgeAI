"""MAX30003-mode (0.05 Hz HPF) pipeline for 1AVB (PR > 200 ms) & STTC on raw PTB-XL.

Reads raw 500 Hz wideband PTB-XL Lead II recordings directly from `data/raw/ptbxl/`,
resamples to 360 Hz, extracts PR-interval and ST-T features under BOTH:
  - 0.05-40 Hz (MAX30003 digital HPF mode — preserves ST segment & P-wave)
  - 0.50-40 Hz (AD8232 analog HPF baseline — differentiates slow ST deflections)

Uses patient-disjoint official PTB-XL `strat_fold` splits:
  - folds 1..8 -> fit
  - fold 9     -> val (threshold selection)
  - fold 10    -> test

Trains LightGBM + LogisticRegression binary screening models for:
  1) `1AVB` vs `NORM` (PR prolongation > 200 ms)
  2) `STTC` vs `NORM` (ST-T abnormality at 0.05 Hz vs 0.5 Hz ablation)

Usage:
    python -I src/models/train_1avb_sttc.py --max-per-class 900
"""
import argparse
import ast
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS, MODELS_DIR, SEED  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import bandpass as bandpass_05hz  # noqa: E402
from src.data.preprocess_005hz import (FEATURE_NAMES, bandpass_005hz,  # noqa: E402
                                     extract_pr_st_features)

OUT_DIR = MODELS_DIR / "pipeline_005hz"


def _record_path(root: Path, ecg_id: int) -> Path:
    return root / "records500" / f"{ecg_id // 1000 * 1000:05d}" / f"{ecg_id:05d}_hr"


def _extract_one(task: tuple[int, str]) -> tuple[int, np.ndarray, np.ndarray] | None:
    """Worker: extract 0.05 Hz and 0.5 Hz PR/ST feature vectors for one PTB-XL record."""
    ecg_id, path_str = task
    try:
        header = wfdb.rdheader(path_str)
        sig, _ = wfdb.rdsamp(path_str, channels=[common.find_lead(header.sig_name, "II")])
        sig_360, _ = common.to_model_rate(sig[:, 0].astype(np.float64), header.fs)
        if not np.isfinite(sig_360).all():
            return None
        f_005 = extract_pr_st_features(bandpass_005hz(sig_360))
        f_050 = extract_pr_st_features(bandpass_05hz(sig_360))
        return ecg_id, f_005, f_050
    except Exception:
        return None


def load_ptbxl_cohort(max_per_class: int = 900, workers: int = 4) -> dict:
    """Select balanced patient-disjoint PTB-XL cohort across 1AVB, STTC, and NORM."""
    root = DATASET_DIRS["ptbxl"]
    db = pd.read_csv(root / "ptbxl_database.csv", index_col="ecg_id",
                     usecols=["ecg_id", "patient_id", "strat_fold", "scp_codes"])
    st = pd.read_csv(root / "scp_statements.csv", index_col=0)
    sttc_codes = set(st.index[st["diagnostic_class"] == "STTC"])

    rng = np.random.default_rng(SEED)
    by_group: dict[tuple[str, str], list[int]] = {}
    labels_by_id: dict[int, tuple[int, int, int, str]] = {}

    for eid, row in db.iterrows():
        eid = int(eid)
        if not _record_path(root, eid).with_suffix(".hea").exists():
            continue
        codes = ast.literal_eval(str(row["scp_codes"]))
        is_1avb = int(codes.get("1AVB", 0) >= 50)
        is_sttc = int(any(codes.get(c, 0) >= 50 for c in sttc_codes))
        is_norm = int(codes.get("NORM", 0) == 100 and not is_1avb and not is_sttc)
        if not (is_1avb or is_sttc or is_norm):
            continue
        fold = int(row["strat_fold"])
        sp = "test" if fold == 10 else ("val" if fold == 9 else "fit")
        grp = "1AVB" if is_1avb else ("STTC" if is_sttc else "NORM")
        by_group.setdefault((grp, sp), []).append(eid)
        labels_by_id[eid] = (is_1avb, is_sttc, is_norm, sp)

    # Split proportional caps across fit/val/test (~80/10/10)
    split_fracs = {"fit": 0.8, "val": 0.1, "test": 0.1}
    chosen_ids: list[int] = []
    for grp in ("1AVB", "STTC", "NORM"):
        for sp, frac in split_fracs.items():
            pool = by_group.get((grp, sp), [])
            cap = len(pool) if max_per_class <= 0 else max(20, int(round(max_per_class * frac)))
            if len(pool) > cap:
                chosen_ids.extend(int(i) for i in rng.choice(pool, size=cap, replace=False))
            else:
                chosen_ids.extend(pool)
    chosen_ids = sorted(set(chosen_ids))

    tasks = [(eid, str(_record_path(root, eid))) for eid in chosen_ids]
    X_005, X_050, Y_meta = [], [], []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(_extract_one, tasks, chunksize=24):
            if res is None:
                continue
            eid, f005, f050 = res
            X_005.append(f005)
            X_050.append(f050)
            Y_meta.append(labels_by_id[eid])

    meta_arr = np.array(Y_meta, dtype=object)
    return {
        "X_005": np.vstack(X_005),
        "X_050": np.vstack(X_050),
        "y_1avb": meta_arr[:, 0].astype(np.int64),
        "y_sttc": meta_arr[:, 1].astype(np.int64),
        "y_norm": meta_arr[:, 2].astype(np.int64),
        "split": meta_arr[:, 3].astype(str),
    }


def fit_and_eval_binary(X: np.ndarray, y: np.ndarray, split: np.ndarray, target_name: str, hpf_label: str) -> tuple[dict, object]:
    """Train LightGBM & LogReg binary detectors on fit, tune threshold on val, score test."""
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    fit_m, val_m, test_m = split == "fit", split == "val", split == "test"
    models = {
        "logreg": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=500, random_state=SEED)),
        "lightgbm": lgb.LGBMClassifier(
            n_estimators=200, max_depth=4, learning_rate=0.05,
            class_weight="balanced", random_state=SEED, verbose=-1,
        ),
    }

    best_bundle = None
    best_val_auc = -1.0
    results = {}

    for mname, clf in models.items():
        clf.fit(X[fit_m], y[fit_m])
        vp = clf.predict_proba(X[val_m])[:, 1]
        tp = clf.predict_proba(X[test_m])[:, 1]

        best_t, best_f1 = 0.5, -1.0
        for t in np.linspace(0.2, 0.8, 25):
            f = f1_score(y[val_m], (vp >= t).astype(int), zero_division=0)
            if f > best_f1:
                best_f1, best_t = f, float(t)

        yp_test = (tp >= best_t).astype(int)
        metrics = {
            "threshold": round(best_t, 3),
            "val_auroc": round(float(roc_auc_score(y[val_m], vp)), 4),
            "test_auroc": round(float(roc_auc_score(y[test_m], tp)), 4),
            "test_accuracy": round(float(accuracy_score(y[test_m], yp_test)), 4),
            "test_macro_f1": round(float(f1_score(y[test_m], yp_test, average="macro", zero_division=0)), 4),
            "test_pos_f1": round(float(f1_score(y[test_m], yp_test, zero_division=0)), 4),
            "test_precision": round(float(precision_score(y[test_m], yp_test, zero_division=0)), 4),
            "test_recall": round(float(recall_score(y[test_m], yp_test, zero_division=0)), 4),
            "test_positives": int(y[test_m].sum()),
            "test_records": int(test_m.sum()),
        }
        results[mname] = metrics
        if metrics["val_auroc"] > best_val_auc:
            best_val_auc = metrics["val_auroc"]
            best_bundle = (mname, clf, metrics)

    print(
        f"  [{target_name} @ {hpf_label}] best={best_bundle[0]} "
        f"test AUROC={best_bundle[2]['test_auroc']:.4f} "
        f"pos-F1={best_bundle[2]['test_pos_f1']:.4f} macro-F1={best_bundle[2]['test_macro_f1']:.4f}"
    )
    return results, best_bundle[1]


def parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--max-per-class", type=int, default=900, help="Max records sampled per group (0=all, default: 900)")
    p.add_argument("--workers", type=int, default=4, help="Worker processes (default: 4)")
    p.add_argument("--out", default=str(OUT_DIR / "1avb_sttc_report.json"), help="JSON output report path")
    return p.parse_args()


def main() -> None:
    args = parse()
    cohort = load_ptbxl_cohort(max_per_class=args.max_per_class, workers=args.workers)
    sp = cohort["split"]
    y_1avb, y_sttc, y_norm = cohort["y_1avb"], cohort["y_sttc"], cohort["y_norm"]
    print(f"PTB-XL 0.05 Hz vs 0.50 Hz cohort: {len(sp):,} records "
          f"(fit={(sp=='fit').sum()}, val={(sp=='val').sum()}, test={(sp=='test').sum()})")

    # Subsets: binary target vs NORM (excluding ambiguous co-positive class)
    mask_1avb = (y_1avb == 1) | (y_norm == 1)
    mask_sttc = (y_sttc == 1) | (y_norm == 1)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    res_1avb_005, clf_1avb = fit_and_eval_binary(cohort["X_005"][mask_1avb], y_1avb[mask_1avb], sp[mask_1avb], "1AVB", "0.05 Hz (MAX30003)")
    res_1avb_050, _ = fit_and_eval_binary(cohort["X_050"][mask_1avb], y_1avb[mask_1avb], sp[mask_1avb], "1AVB", "0.50 Hz (AD8232)")
    res_sttc_005, clf_sttc = fit_and_eval_binary(cohort["X_005"][mask_sttc], y_sttc[mask_sttc], sp[mask_sttc], "STTC", "0.05 Hz (MAX30003)")
    res_sttc_050, _ = fit_and_eval_binary(cohort["X_050"][mask_sttc], y_sttc[mask_sttc], sp[mask_sttc], "STTC", "0.50 Hz (AD8232)")

    joblib.dump({"features": FEATURE_NAMES, "model": clf_1avb}, OUT_DIR / "1avb_005hz.joblib")
    joblib.dump({"features": FEATURE_NAMES, "model": clf_sttc}, OUT_DIR / "sttc_005hz.joblib")

    # Signal preservation telemetry: median |st80_mv| & PR_ms
    idx_pr = FEATURE_NAMES.index("pr_ms_median")
    idx_st80 = FEATURE_NAMES.index("st80_mv")
    telemetry = {
        "pr_ms_median_1avb_005hz": round(float(np.median(cohort["X_005"][y_1avb == 1, idx_pr])), 2),
        "pr_ms_median_norm_005hz": round(float(np.median(cohort["X_005"][y_norm == 1, idx_pr])), 2),
        "abs_st80_mv_sttc_005hz": round(float(np.median(np.abs(cohort["X_005"][y_sttc == 1, idx_st80]))), 4),
        "abs_st80_mv_sttc_050hz": round(float(np.median(np.abs(cohort["X_050"][y_sttc == 1, idx_st80]))), 4),
    }

    report = {
        "dataset": "ptbxl_raw_500hz",
        "records": int(len(sp)),
        "features": list(FEATURE_NAMES),
        "telemetry": telemetry,
        "1avb_005hz": res_1avb_005,
        "1avb_050hz": res_1avb_050,
        "sttc_005hz": res_sttc_005,
        "sttc_050hz": res_sttc_050,
    }
    out_path = Path(args.out)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Telemetry: PR(1AVB)={telemetry['pr_ms_median_1avb_005hz']} ms vs PR(NORM)={telemetry['pr_ms_median_norm_005hz']} ms | "
          f"|ST80|(STTC): 0.05Hz={telemetry['abs_st80_mv_sttc_005hz']} mV vs 0.50Hz={telemetry['abs_st80_mv_sttc_050hz']} mV")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
