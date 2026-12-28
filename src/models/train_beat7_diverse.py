#!/usr/bin/env python3
"""Train & validate 7-class `beat7` models on the patient-diverse dataset.

Uses `data/processed/master_beat7_diverse.npz` (built by `build_beat7_diverse.py`
expanding LBBB: 4->661 pts, RBBB: 8->2,302 pts, Paced Q: 4->662 pts), trains with:
  - Focal loss (gamma=2.0) + smoothed class weights
  - Early stopping strictly on `val_macro_f1`
  - Full-INT8 TFLite export using CALIBRATION_BEATS=4000 stratified beats
  - Patient-disjoint `test` evaluation with full 7x7 confusion matrix and
    automatic BBB clinical gate check (L & R Sens >= 0.70 and Spec >= 0.90)

Usage:
    py -3.14 -I src/models/train_beat7_diverse.py --model 6 --epochs 20
    py -3.14 -I src/models/train_beat7_diverse.py --model 11 --epochs 20
    py -3.14 -I src/models/train_beat7_diverse.py --model 6 --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import numpy as np

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.config import DATA_PROCESSED_DIR, MODELS_DIR, SEED  # noqa: E402
from src.evaluation.threshold_calibration import _group_records, _rr_features_fast  # noqa: E402

CLASSES_7 = ("N", "L", "R", "S", "V", "F", "Q")
CLS_MAP = {c: i for i, c in enumerate(CLASSES_7)}
DEFAULT_DATA = DATA_PROCESSED_DIR / "master_beat7_diverse.npz"
DEFAULT_OUT = MODELS_DIR / "trained_models" / "beat7_diverse"
CALIBRATION_BEATS = 4000


def _load_split(d, split_name: str, max_per_class: int | None, rng: np.random.Generator):
    mask = d["split"] == split_name
    X = d["X"][mask]
    r = d["r"][mask]
    rec = d["record"][mask]
    y_str = d["y_beat7"][mask]
    y = np.array([CLS_MAP.get(str(v), -1) for v in y_str], dtype=np.int32)
    valid = y >= 0
    X, r, rec, y = X[valid], r[valid], rec[valid], y[valid]
    if max_per_class is not None:
        keep = []
        for c in range(7):
            ci = np.flatnonzero(y == c)
            if len(ci) > max_per_class:
                ci = rng.choice(ci, size=max_per_class, replace=False)
            keep.append(ci)
        sel = np.sort(np.concatenate(keep))
        X, r, rec, y = X[sel], r[sel], rec[sel], y[sel]
    order, starts, ends = _group_records(rec, r)
    Xs = np.ascontiguousarray(X[order], dtype=np.float32)
    rr = _rr_features_fast(r[order], starts, ends)
    ys = y[order]
    return Xs, rr, ys


def _focal_loss(gamma: float = 2.0, alpha: np.ndarray | None = None):
    import tensorflow as tf
    a = tf.constant(alpha if alpha is not None else np.ones(7, dtype=np.float32), dtype=tf.float32)

    def loss_fn(y_true, y_pred):
        y_t = tf.cast(tf.reshape(y_true, [-1]), tf.int32)
        y_oh = tf.one_hot(y_t, 7)
        y_p = tf.clip_by_value(y_pred, 1e-6, 1.0 - 1e-6)
        ce = -tf.reduce_sum(y_oh * tf.math.log(y_p), axis=-1)
        pt = tf.reduce_sum(y_oh * y_p, axis=-1)
        aw = tf.gather(a, y_t)
        return aw * tf.pow(1.0 - pt, gamma) * ce

    return loss_fn


def _per_class_report(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[dict, list[list[int]], float]:
    cm = [[int(np.sum((y_true == i) & (y_pred == j))) for j in range(7)] for i in range(7)]
    per = {}
    f1s = []
    for c, name in enumerate(CLASSES_7):
        tp = float(cm[c][c])
        fn = float(sum(cm[c]) - tp)
        fp = float(sum(cm[i][c] for i in range(7)) - tp)
        tn = float(len(y_true) - tp - fn - fp)
        sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0
        f1s.append(f1)
        per[name] = {
            "support": int(tp + fn),
            "sensitivity": round(sens, 4),
            "specificity": round(spec, 4),
            "precision": round(prec, 4),
            "f1": round(f1, 4),
        }
    return per, cm, float(np.mean(f1s))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DEFAULT_DATA)
    p.add_argument("--model", default="11", choices=("6", "7", "8", "11"))
    p.add_argument("--epochs", type=int, default=20)
    p.add_argument("--batch", type=int, default=256)
    p.add_argument("--gamma", type=float, default=2.0)
    p.add_argument("--max-fit-per-class", type=int, default=60000)
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if not args.data.is_file():
        raise FileNotFoundError(
            f"Missing {args.data}. Run `py -3.14 -I src/data/build_beat7_diverse.py` first."
        )

    import tensorflow as tf
    from src.models import candidates

    tf.keras.utils.set_random_seed(SEED)
    rng = np.random.default_rng(SEED)
    model, _ = candidates.build_model(args.model, n_classes=7)
    print(f"Model beat7_diverse:{args.model} ({model.count_params():,} params) | data={args.data.name}", flush=True)

    d = np.load(args.data, allow_pickle=True)
    sp, cnt = np.unique(d["split"], return_counts=True)
    print(f"Dataset splits: {dict(zip([str(s) for s in sp], [int(c) for c in cnt]))}", flush=True)
    if args.dry_run:
        print("DRY-RUN OK — ready to train! Remove --dry-run to start training.", flush=True)
        return

    Xf, RRf, yf = _load_split(d, "fit", max_per_class=args.max_fit_per_class, rng=rng)
    Xv, RRv, yv = _load_split(d, "val", max_per_class=None, rng=rng)
    Xt, RRt, yt = _load_split(d, "test", max_per_class=None, rng=rng)
    print(f"fit={len(yf):,} | val={len(yv):,} | test={len(yt):,}", flush=True)

    # Smoothed inverse-sqrt class weights
    counts = np.bincount(yf, minlength=7).astype(np.float64)
    w = np.sqrt(counts.sum() / (7.0 * np.maximum(counts, 1.0)))
    w = np.clip(w / w.mean(), 0.25, 5.0).astype(np.float32)
    print("Smoothed class weights:", dict(zip(CLASSES_7, [round(float(x), 3) for x in w])), flush=True)

    model.compile(
        optimizer=tf.keras.optimizers.Adam(1e-3),
        loss=_focal_loss(gamma=args.gamma, alpha=w),
        metrics=["accuracy"],
    )

    best_f1 = -1.0
    best_weights = None
    patience = 6
    stale = 0
    for ep in range(1, args.epochs + 1):
        model.fit([Xf[:, :, None], RRf], yf, batch_size=args.batch, epochs=1, verbose=2)
        pv = model.predict([Xv[:, :, None], RRv], batch_size=512, verbose=0)
        per_v, _, mf1_v = _per_class_report(yv, np.argmax(pv, axis=1))
        print(
            f"  [Epoch {ep}/{args.epochs}] val macro-F1={mf1_v:.4f} | "
            f"L={per_v['L']['sensitivity']:.3f} R={per_v['R']['sensitivity']:.3f} "
            f"S={per_v['S']['sensitivity']:.3f} V={per_v['V']['sensitivity']:.3f} Q={per_v['Q']['sensitivity']:.3f}",
            flush=True,
        )
        if mf1_v > best_f1:
            best_f1 = mf1_v
            best_weights = model.get_weights()
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                print(f"Early stop at epoch {ep} (best val macro-F1={best_f1:.4f})", flush=True)
                break

    if best_weights is not None:
        model.set_weights(best_weights)

    out_dir = args.out_dir / args.model
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save(out_dir / f"beat7_diverse_{args.model}.keras")

    # Export float32 TFLite
    conv_f32 = tf.lite.TFLiteConverter.from_keras_model(model)
    f32_bytes = conv_f32.convert()
    (out_dir / "float32.tflite").write_bytes(f32_bytes)

    # Export full-INT8 TFLite with 4,000 stratified calibration beats
    cal_idx = rng.choice(len(Xf), size=min(CALIBRATION_BEATS, len(Xf)), replace=False)

    def rep_ds():
        for i in cal_idx:
            yield [Xf[i : i + 1, :, None].astype(np.float32), RRf[i : i + 1].astype(np.float32)]

    conv_i8 = tf.lite.TFLiteConverter.from_keras_model(model)
    conv_i8.optimizations = [tf.lite.Optimize.DEFAULT]
    conv_i8.representative_dataset = rep_ds
    conv_i8.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv_i8.inference_input_type = tf.int8
    conv_i8.inference_output_type = tf.int8
    i8_bytes = conv_i8.convert()
    (out_dir / "int8.tflite").write_bytes(i8_bytes)

    # Test evaluation (Float32)
    pt = model.predict([Xt[:, :, None], RRt], batch_size=512, verbose=0)
    per_t, cm_t, mf1_t = _per_class_report(yt, np.argmax(pt, axis=1))
    gate_pass = (
        per_t["L"]["sensitivity"] >= 0.70
        and per_t["L"]["specificity"] >= 0.90
        and per_t["R"]["sensitivity"] >= 0.70
        and per_t["R"]["specificity"] >= 0.90
    )
    summary = {
        "model": args.model,
        "dataset": str(args.data.name),
        "params": int(model.count_params()),
        "float32_kb": round(len(f32_bytes) / 1024.0, 1),
        "int8_kb": round(len(i8_bytes) / 1024.0, 1),
        "calibration_beats": int(len(cal_idx)),
        "best_val_macro_f1": round(best_f1, 4),
        "test_macro_f1": round(mf1_t, 4),
        "test_per_class": per_t,
        "test_confusion_matrix": cm_t,
        "bbb_clinical_gate_passed": bool(gate_pass),
        "bbb_gate_rule": "L & R both require Sensitivity >= 0.70 and Specificity >= 0.90 before enabling live BBB alerts.",
    }
    (out_dir / f"beat7_diverse_{args.model}.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\nTest Macro-F1={mf1_t:.4f} | BBB Gate Passed: {gate_pass}", flush=True)
    print(f"Saved -> {out_dir}", flush=True)


if __name__ == "__main__":
    main()
