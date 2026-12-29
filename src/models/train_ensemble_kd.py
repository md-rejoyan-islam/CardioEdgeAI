"""Multi-Architecture Teacher Ensemble -> Compact ESP32-Ready `10kd` Student Distillation.

Combines multiple diverse trained beat teachers (default: 7=Depthwise CNN, 8=Tiny ResNet,
11=Dilated TCN) using val_macro_f1-weighted soft probabilities, then distills into a single
~23 KB INT8 two-branch CNN student with exact `(360,1) + (4,)` ESP32-S3 input shapes.

    py -3.14 -I src/models/train_ensemble_kd.py --teachers 7,8,11 --src-tag phase3 --out-tag phase3
    py -3.14 -I src/models/train_ensemble_kd.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import warnings
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
warnings.filterwarnings("ignore")

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.config import MODELS_DIR, SEED  # noqa: E402
from src.evaluation import common_bench as bench  # noqa: E402
from src.models import augment, candidates, common_data, train_common_nn as tcn  # noqa: E402


def _load_teacher(teacher_dir: Path, key: str, n_classes: int):
    return tcn.load_keras_or_weights(teacher_dir, key, n_classes)


def _predict_teacher(model, x_dict: dict, batch_size: int = 1024) -> np.ndarray:
    return model.predict(x_dict, batch_size=batch_size, verbose=0).astype(np.float32)


def _val_macro_f1(y_true: np.ndarray, probs: np.ndarray, n_cls: int) -> float:
    pred = np.argmax(probs, axis=1)
    f1s = []
    for c in range(n_cls):
        tp = float(np.sum((y_true == c) & (pred == c)))
        fp = float(np.sum((y_true != c) & (pred == c)))
        fn = float(np.sum((y_true == c) & (pred != c)))
        denom = 2 * tp + fp + fn
        f1s.append((2 * tp / denom) if denom > 0 else 0.0)
    return float(np.mean(f1s))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--teachers", default="7,8,11", help="Comma-separated non-sequence teacher keys")
    ap.add_argument("--src-tag", default="phase2", help="Tag folder holding trained teachers")
    ap.add_argument("--out-tag", default="phase3", help="Output tag for distilled 10kd student")
    ap.add_argument("--alpha", type=float, default=0.45, help="Hard-label CE weight (rest is KL)")
    ap.add_argument("--tau", type=float, default=4.0, help="Distillation temperature")
    ap.add_argument("--epochs", type=int, default=40, help="Distillation epochs")
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--oversample-rare", type=float, default=2.0)
    ap.add_argument("--augment", default="all,shift")
    ap.add_argument("--dry-run", action="store_true", help="Verify teachers, shapes & data paths only")
    args = ap.parse_args()

    keys = [k.strip() for k in args.teachers.split(",") if k.strip()]
    src_root = MODELS_DIR / "trained_models" / args.src_tag
    for k in keys:
        d = src_root / k
        has_w = (d / "model.weights.h5").is_file() or (d / "model.keras").is_file()
        if not has_w:
            raise SystemExit(f"Teacher {k} weights missing at {d}")
    print(f"Verified teachers ({args.src_tag}): {keys}", flush=True)

    if args.dry_run:
        student, ins = candidates.build_model("10kd", n_classes=3)
        print(f"DRY-RUN OK | student 10kd params={student.count_params():,} | "
              f"inputs={[(t.name, t.shape) for t in ins]} | "
              f"teachers={keys} -> models/trained_models/{args.out_tag}/10kd/")
        return

    import tensorflow as tf
    from tensorflow import keras

    tf.keras.utils.set_random_seed(SEED)
    beats = common_data.load_beats(task="beat")
    classes = tuple(beats["classes"])
    n_cls = len(classes)
    masks = common_data.masks(beats, extra=True, deploy=True, task="beat")
    rows_fit = np.flatnonzero(masks["fit"])
    if args.oversample_rare > 1.0:
        rows_fit = common_data.rare_oversample_rows(beats, rows_fit, factor=args.oversample_rare, seed=SEED)
    rows_val = np.flatnonzero(masks["val"])

    x_fit = {"window": beats["X"][rows_fit][:, :, None].copy(), "rr": beats["rr"][rows_fit].copy()}
    y_fit = beats["y"][rows_fit]
    x_val = {"window": beats["X"][rows_val][:, :, None], "rr": beats["rr"][rows_val]}
    y_val = beats["y"][rows_val]

    aug_map = {kind: 0.5 for kind in augment.kinds(args.augment)}
    if aug_map:
        from src.data import convert_nstdb
        chosen = augment.plan(len(y_fit), SEED, aug_map)
        bank = convert_nstdb.load_noise_bank()[0] if "noise" in chosen else None
        augment.apply(x_fit["window"], chosen, SEED, snr_db=augment.DEFAULT_SNR_DB, bank=bank)
        print(f"Applied augmentation {list(aug_map.keys())} on {len(y_fit):,} fit beats", flush=True)

    # Load teachers and compute val-F1-weighted soft probabilities on fit
    teacher_probs_fit = []
    teacher_weights = []
    for k in keys:
        t_model = _load_teacher(src_root / k, k, n_cls)
        pv = _predict_teacher(t_model, x_val)
        vf1 = _val_macro_f1(y_val, pv, n_cls)
        print(f"  Teacher {k}: val_macro_f1 = {vf1:.4f}", flush=True)
        teacher_probs_fit.append(_predict_teacher(t_model, x_fit))
        teacher_weights.append(max(0.01, vf1))
        del t_model

    w_arr = np.array(teacher_weights, dtype=np.float32)
    w_arr /= w_arr.sum()
    ens_fit = sum(w * p for w, p in zip(w_arr, teacher_probs_fit))
    # Convert softmax probs to pseudo-logits for KL temperature scaling inside distillation_loss
    ens_logits = np.log(np.clip(ens_fit, 1e-7, 1.0)).astype(np.float32)
    print(f"  Ensemble weights: {dict(zip(keys, [round(float(w), 4) for w in w_arr]))}", flush=True)

    cw = common_data.class_weights(y_fit, task="beat", mode="smoothed")
    cw_vec = np.array([cw[c] for c in range(n_cls)], dtype=np.float32)
    eye = np.eye(n_cls, dtype=np.float32)
    y_fit_kd = np.column_stack([y_fit.astype(np.float32), ens_logits])
    y_val_kd = np.column_stack([y_val.astype(np.float32), eye[y_val]])

    student = candidates.build_model("10kd", n_classes=n_cls)[0]
    student.compile(
        optimizer=keras.optimizers.AdamW(1e-3, weight_decay=1e-4),
        loss=tcn.distillation_loss(args.alpha, args.tau, cw_vec),
        metrics=[tcn.label_accuracy(), tcn.macro_f1(n_cls)],
    )
    print(f"\nTraining Ensemble-KD student 10kd ({student.count_params():,} params, {args.epochs} epochs)...", flush=True)
    t0 = time.perf_counter()
    cbs = tcn.callbacks(True, lr_schedule="cosine", total_epochs=args.epochs, base_lr=1e-3)
    hist = student.fit(
        x_fit, y_fit_kd, validation_data=(x_val, y_val_kd),
        epochs=args.epochs, batch_size=args.batch, callbacks=cbs, verbose=2,
    )
    elapsed = round(time.perf_counter() - t0, 1)

    out_dir = MODELS_DIR / "trained_models" / args.out_tag / "10kd"
    out_dir.mkdir(parents=True, exist_ok=True)
    saved_net = tcn.uncompiled(lambda: candidates.build_model("10kd", n_classes=n_cls), student)
    saved_net.save(out_dir / "model.keras")
    saved_net.save_weights(out_dir / "model.weights.h5")

    deploy_net = candidates.with_softmax(saved_net)
    f32 = bench.convert(deploy_net, int8=False)
    (out_dir / "float32.tflite").write_bytes(f32)

    cal_rows = tcn.calibration_rows(y_fit, n_cls)
    cal_x = {"window": beats["X"][rows_fit[cal_rows]][:, :, None], "rr": beats["rr"][rows_fit[cal_rows]]}
    feed = lambda: ([cal_x["window"][i:i + 1], cal_x["rr"][i:i + 1]] for i in range(len(cal_rows)))  # noqa: E731
    i8 = bench.convert(deploy_net, feed=feed, int8=True)
    (out_dir / "int8.tflite").write_bytes(i8)

    result = {
        "key": "10kd",
        "name": f"Ensemble-KD Student ({'+'.join(keys)} -> two-branch CNN + RR)",
        "task": "beat",
        "classes": list(classes),
        "teachers": keys,
        "teacher_weights": {k: round(float(w), 4) for k, w in zip(keys, w_arr)},
        "parameters": int(student.count_params()),
        "seconds": elapsed,
        "best_epoch": int(np.argmax(hist.history["val_macro_f1"])) + 1,
        "before": {"label": "TFLite float32", "size_bytes": len(f32), "accuracy": {}},
        "after": {"label": "TFLite INT8", "size_bytes": len(i8), "accuracy": {}},
    }
    for s in common_data.TESTS:
        idx = np.flatnonzero(masks[s])
        if not len(idx):
            continue
        xd = {"window": beats["X"][idx][:, :, None], "rr": beats["rr"][idx]}
        ys = beats["y"][idx]
        result["before"]["accuracy"][s] = bench.metrics(ys, bench.predict(f32, xd), classes=classes)
        result["after"]["accuracy"][s] = bench.metrics(ys, bench.predict(i8, xd), classes=classes)
        print(f"  {s:14s} | F32 Acc={result['before']['accuracy'][s]['accuracy']:.4f} F1={result['before']['accuracy'][s]['macro_f1']:.4f} "
              f"| INT8 Acc={result['after']['accuracy'][s]['accuracy']:.4f} F1={result['after']['accuracy'][s]['macro_f1']:.4f}", flush=True)

    json_path = out_dir / f"10kd_{args.out_tag}.json"
    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Saved -> {json_path} (F32={len(f32)/1024:.1f} KB, INT8={len(i8)/1024:.1f} KB)", flush=True)


if __name__ == "__main__":
    main()
