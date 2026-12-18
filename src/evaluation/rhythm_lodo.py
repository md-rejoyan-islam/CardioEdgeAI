"""Leave-One-Database-Out (LODO) & per-database evaluation for --task rhythm.

Because `AFDB` dominates AFIB and `Chapman` dominates AFL, overall rhythm metrics
can hide database shortcuts. This script measures:
  1. Per-database breakdown of saved `models/rhythm_models/` models on held-out `test` rows.
  2. True Leave-One-Database-Out (`--lodo`) generalization: train on 7 databases, test on 1 unseen DB.

Usage:
    python -I src/evaluation/rhythm_lodo.py                  # score saved rhythm models per database
    python -I src/evaluation/rhythm_lodo.py --lodo           # run LODO folds (fast logistic/LGBM baseline)
    python -I src/evaluation/rhythm_lodo.py --lodo --model 3l
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import MODELS_DIR, SEED  # noqa: E402
from src.evaluation.common_bench import metrics  # noqa: E402
from src.features.classical import morphology_features  # noqa: E402
from src.models import common_data  # noqa: E402
from src.models.train_common_classical import rr_features_grouped  # noqa: E402


def _per_database_report(y_true: np.ndarray, y_pred: np.ndarray,
                         dataset: np.ndarray, classes: tuple[str, ...]) -> dict:
    out = {}
    for ds in sorted(set(str(x) for x in dataset)):
        m = dataset == ds
        if not np.any(m):
            continue
        present = sorted(int(c) for c in np.unique(y_true[m]))
        res = metrics(y_true[m], y_pred[m], classes=classes)
        out[ds] = {
            "beats": int(m.sum()),
            "present_classes": [classes[c] for c in present],
            "accuracy": res["accuracy"],
            "macro_f1": res["macro_f1"],
            "per_class": res["per_class"],
        }
    return out


def eval_saved_rhythm(tag: str = "") -> dict:
    """Evaluate every saved rhythm TFLite model broken down by source database on test split."""
    from src.evaluation import live_analyze as live

    beats = common_data.load_beats(rr=True, task="rhythm")
    classes = tuple(beats["classes"])
    test_mask = (beats["split"] == "test") & beats["has_context"]
    if not np.any(test_mask):
        raise SystemExit("no held-out test rows in master_rhythm.npz")

    models = live._discover_rhythm_models(stage="after")
    if tag:
        models = [m for m in models if m["tag"] == tag]
    if not models:
        print("no saved rhythm TFLite models found in models/rhythm_models/ (run Colab/local --task rhythm or --lodo)")
        return {}

    import tensorflow as tf
    rows = np.flatnonzero(test_mask)
    X_test = beats["X"]
    RR_test = beats["rr"]
    y_true = beats["y"][rows]
    ds_test = beats["dataset"][rows]

    summary = {}
    for m_info in models:
        interp = tf.lite.Interpreter(model_path=str(m_info["path"]), num_threads=2)
        interp.allocate_tensors()
        in_dets = interp.get_input_details()
        out_det = interp.get_output_details()[0]
        n_out = int(out_det["shape"][-1])
        if n_out != len(classes):
            print(f"skip {m_info['uid']} (outputs {n_out} classes != {len(classes)})")
            continue
        bound = live._prepare_model_inputs(in_dets, X_test, RR_test)
        preds = np.zeros(len(rows), dtype=np.int64)
        for j, r_idx in enumerate(rows):
            for det, arr in bound:
                interp.set_tensor(det["index"], live._quantize_for_tensor(det, arr[r_idx:r_idx + 1]))
            interp.invoke()
            probs = live._dequantize_output(out_det, interp.get_tensor(out_det["index"]))[0]
            preds[j] = int(np.argmax(probs))
        rep = _per_database_report(y_true, preds, ds_test, classes)
        summary[m_info["uid"]] = rep
        print(f"\n=== {m_info['name']} ({m_info['tag']}) — Test by Database ===")
        for ds, stats in rep.items():
            afib_f1 = stats["per_class"].get("AFIB", {}).get("f1", 0.0)
            afl_f1 = stats["per_class"].get("AFL", {}).get("f1", 0.0)
            print(f"  {ds:14s} n={stats['beats']:>6,}  acc={stats['accuracy']:.3f}  "
                  f"macroF1={stats['macro_f1']:.3f}  AFIB={afib_f1:.3f}  AFL={afl_f1:.3f}  "
                  f"classes={','.join(stats['present_classes'])}")
    return summary


def run_lodo(model_key: str = "1", smoke: bool = False) -> dict:
    """Run true Leave-One-Database-Out folds on master_rhythm.npz (`1` Logistic or `3l` LightGBM)."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    beats = common_data.load_beats(rr=False, task="rhythm")
    classes = tuple(beats["classes"])
    has_ctx = beats["has_context"]
    record = beats["record"]
    new_block = np.r_[True, ~has_ctx[1:] & has_ctx[:-1]]
    piece = np.cumsum(np.r_[True, (record[1:] != record[:-1]) | new_block[1:]])
    rr_all = rr_features_grouped(beats["r"], piece)

    usable = has_ctx.copy()
    if smoke:
        # Take balanced per-database rows so every held-out database has samples in smoke mode
        rng = np.random.default_rng(SEED)
        parts = []
        for ds in sorted(set(str(x) for x in beats["dataset"])):
            ds_idx = np.flatnonzero(usable & (beats["dataset"] == ds))
            if len(ds_idx):
                parts.append(rng.choice(ds_idx, size=min(800, len(ds_idx)), replace=False))
        u_rows = np.sort(np.concatenate(parts)) if parts else np.array([], dtype=np.int64)
    else:
        u_rows = np.flatnonzero(usable)

    feats = np.column_stack([rr_all[u_rows], morphology_features(np.asarray(beats["X"][u_rows]))])
    y_u = beats["y"][u_rows]
    ds_u = beats["dataset"][u_rows]
    sp_u = beats["split"][u_rows]

    dbs = sorted(set(str(x) for x in ds_u))
    folds = {}
    print(f"Running Leave-One-Database-Out rhythm evaluation ({model_key}) across {len(dbs)} databases...")
    for held_db in dbs:
        tr_mask = (ds_u != held_db) & (sp_u == "fit")
        te_mask = ds_u == held_db
        if not np.any(tr_mask) or not np.any(te_mask):
            continue
        X_tr, y_tr = feats[tr_mask], y_u[tr_mask]
        X_te, y_te = feats[te_mask], y_u[te_mask]

        if model_key == "3l":
            import lightgbm as lgb
            clf = lgb.LGBMClassifier(
                n_estimators=120 if not smoke else 30,
                learning_rate=0.08,
                num_leaves=31,
                class_weight="balanced",
                random_state=SEED,
                n_jobs=2,
                verbose=-1,
            )
            clf.fit(X_tr, y_tr)
            y_pred = np.asarray(clf.predict(X_te), dtype=np.int64)
        else:
            scaler = StandardScaler()
            X_trs = scaler.fit_transform(X_tr)
            X_tes = scaler.transform(X_te)
            clf = LogisticRegression(max_iter=300, class_weight="balanced", random_state=SEED)
            clf.fit(X_trs, y_tr)
            y_pred = np.asarray(clf.predict(X_tes), dtype=np.int64)

        present = sorted(int(c) for c in np.unique(y_te))
        res = metrics(y_te, y_pred, classes=classes)
        present_f1 = float(np.mean([res["per_class"][classes[c]]["f1"] for c in present]))
        folds[held_db] = {
            "held_out_beats": int(te_mask.sum()),
            "present_classes": [classes[c] for c in present],
            "accuracy": res["accuracy"],
            "present_macro_f1": present_f1,
            "per_class": res["per_class"],
        }
        print(f"  LODO holdout={held_db:14s} n={int(te_mask.sum()):>6,}  "
              f"acc={res['accuracy']:.3f}  presentF1={present_f1:.3f}  "
              f"classes={','.join(classes[c] for c in present)}")
    return {"model": model_key, "classes": list(classes), "folds": folds}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lodo", action="store_true", help="run Leave-One-Database-Out fold training & eval")
    parser.add_argument("--model", choices=("1", "3l"), default="1", help="LODO baseline model (1=Logistic, 3l=LightGBM)")
    parser.add_argument("--tag", default="", help="filter saved rhythm models by tag (e.g. aug)")
    parser.add_argument("--smoke", action="store_true", help="subsampled smoke test for --lodo")
    parser.add_argument("--out", type=Path, default=MODELS_DIR / "rhythm_models" / "rhythm_lodo.json")
    args = parser.parse_args()

    payload = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "classes": list(common_data.RHYTHM_CLASSES),
        "saved_per_database": eval_saved_rhythm(tag=args.tag),
    }
    if args.lodo:
        payload["lodo"] = run_lodo(model_key=args.model, smoke=args.smoke)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved rhythm per-DB / LODO report -> {args.out}")


if __name__ == "__main__":
    main()
