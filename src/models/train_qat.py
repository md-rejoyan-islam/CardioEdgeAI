#!/usr/bin/env python3
"""Optional Quantization-Aware Training (QAT) helper for PTQ-sensitive models.

Why this exists:
  Post-training INT8 quantization (PTQ) collapses sequence/distilled rhythm models:
    - rhythm_10kd: 0.591 -> 0.222 (AFIB F1: 0.619 -> 0.029)
    - rhythm_5   : 0.491 -> 0.167
    - rhythm_7   : 0.485 -> 0.166

Use in a Python 3.11 / 3.12 environment with `tensorflow-model-optimization`
installed (e.g., Google Colab or dedicated conda/venv):
    pip install tensorflow==2.15.* tensorflow-model-optimization
    python src/models/train_qat.py --task rhythm --model 10kd --epochs 8

After QAT finishes, evaluate the resulting INT8 `.tflite` on the EXACT same
patient-disjoint test set with `src/evaluation/threshold_calibration.py`
comparing PTQ vs QAT Macro-F1, per-class Sensitivity/Specificity, latency, and SRAM.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task", choices=("beat", "beat7", "rhythm"), default="rhythm")
    p.add_argument("--model", default="10kd", help="Model key (e.g., 6, 7, 10, 10kd, 11)")
    p.add_argument("--keras-in", type=Path, default=None, help="Optional pretrained .keras checkpoint to fine-tune with QAT")
    p.add_argument("--epochs", type=int, default=8)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()

    try:
        import tensorflow_model_optimization as tfmot  # type: ignore
    except ImportError:
        print(
            "NOTE: `tensorflow-model-optimization` is not installed in this Python "
            f"({sys.version.split()[0]}) environment.\n"
            "To run QAT fine-tuning, use Python 3.11/3.12 or Google Colab:\n"
            "  pip install 'tensorflow==2.15.*' tensorflow-model-optimization\n"
            f"  python src/models/train_qat.py --task {args.task} --model {args.model} --epochs {args.epochs}"
        )
        sys.exit(0)

    import tensorflow as tf
    from src.models import candidates

    n_classes = 4 if args.task == "rhythm" else (7 if args.task == "beat7" else 3)
    if args.keras_in and args.keras_in.is_file():
        base_model = tf.keras.models.load_model(args.keras_in, compile=False)
    else:
        base_model, _ = candidates.build_model(args.model, n_classes=n_classes)

    print(f"Applying tfmot.quantization.keras.quantize_model to {args.task}:{args.model} ({base_model.count_params():,} params)...")
    qat_model = tfmot.quantization.keras.quantize_model(base_model)
    qat_model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=args.lr),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    print(
        "QAT model compiled! Next: load patient-disjoint fit/val splits, call "
        "`qat_model.fit(...)`, convert with `TFLiteConverter.from_keras_model(qat_model)` "
        "(DEFAULT optimizations, no post-hoc PTQ rescaling needed), and benchmark against PTQ "
        "via `src/evaluation/threshold_calibration.py`."
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        qat_model.save(args.out)
        print(f"Saved QAT scaffold -> {args.out}")


if __name__ == "__main__":
    main()
