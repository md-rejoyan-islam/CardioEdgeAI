"""What the annotation offset of SVDB does to trained models.

The beat annotations of SVDB are not on the R peak: the largest QRS
deflection lies a median 17 ms after the annotated sample, by record anywhere
from -42 to +67 ms (src/evaluation/mixing_checks.py, check centring). The
common format cuts every window at the annotation, as it does for MIT-BIH,
where the annotation is the peak. This script measures what that choice is
worth. The expert-labelled N / S / V beats of every SVDB record are cut twice
— at the annotated sample, as the master has them, and at the largest
deflection within ±40 ms of it — and the INT8 models read both. The models
were trained on the four-database master, whose windows are centred on real
peaks and which holds no SVDB beat, so they show how much a mis-centred window
costs a model that has never seen one.

A difference of a point or two either way, with no consistent gain, is the
reason the windows are left where the database puts them.

Usage: python -I src/evaluation/annotation_centring.py [--models 5 6 8 10kd]
"""
import argparse
import collections
import sys
from pathlib import Path

import numpy as np
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS, MODELS_DIR  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402
from src.evaluation import common_bench as bench  # noqa: E402
from src.models.cnn import rr_feature_matrix  # noqa: E402

SEARCH = 14                                  # ±40 ms at 360 Hz
CLASSES = ("N", "S", "V")
WITH_RR = {"6", "8", "9", "10", "10kd"}      # the models that read the RR features


def two_cuts() -> dict:
    """Windows of every expert-labelled N / S / V beat of SVDB, cut at the
    annotated sample and at the largest deflection near it."""
    out = {key: [] for key in ("annotated", "deflection", "r_annotated", "r_deflection",
                               "y", "record")}
    for path in sorted(DATASET_DIRS["svdb"].glob("*.atr")):
        rec = wfdb.rdrecord(str(path.with_suffix("")))
        signal, scale = common.to_model_rate(rec.p_signal[:, 0].astype(np.float64), rec.fs)
        filtered = bandpass(signal)
        norm = common.zscore(filtered)
        ann = wfdb.rdann(str(path.with_suffix("")), "atr")
        group = np.array([SYMBOL_TO_GROUP.get(s, "") for s in ann.symbol])
        is_beat = np.isin(group, CLASSES)
        r = np.round(np.asarray(ann.sample)[is_beat].astype(np.float64) * scale).astype(np.int64)
        inside = (r - common.BEFORE - SEARCH >= 0) & (r + common.AFTER + SEARCH <= len(norm))
        r, y = r[inside], group[is_beat][inside]
        near = filtered[r[:, None] + np.arange(-SEARCH, SEARCH + 1)[None, :]]
        middle = np.median(filtered[r[:, None] + np.arange(-36, 37)[None, :]], axis=1, keepdims=True)
        r_peak = r + np.abs(near - middle).argmax(axis=1) - SEARCH

        def windows(at):
            return norm[at[:, None] + np.arange(-common.BEFORE, common.AFTER)[None, :]].astype(np.float32)

        out["annotated"].append(windows(r))
        out["deflection"].append(windows(r_peak))
        out["r_annotated"].append(r)
        out["r_deflection"].append(r_peak)
        out["y"].append(y)
        out["record"].append(np.array([path.stem] * len(r)))
    return {key: np.concatenate(value) for key, value in out.items()}


def score(y: np.ndarray, prediction: np.ndarray) -> str:
    m = bench.metrics(y, prediction)
    recall = " ".join(f"{cls} {m['per_class'][cls]['recall']:.3f}" for cls in CLASSES)
    return f"accuracy {m['accuracy']:.4f}  macro-F1 {m['macro_f1']:.3f}  recall {recall}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="+", default=["5", "6", "8", "10kd"],
                        help="INT8 models of models/trained_models/ to read the beats (default 5 6 8 10kd)")
    args = parser.parse_args()

    beats = two_cuts()
    y = np.searchsorted(CLASSES, beats["y"])
    shift = (beats["r_deflection"] - beats["r_annotated"]) * 1000 / 360
    print(f"{len(y):,} SVDB beats {dict(collections.Counter(beats['y'].tolist()))}; shift to the "
          f"largest deflection: median {np.median(shift):.0f} ms, p5 {np.percentile(shift, 5):.0f}, "
          f"p95 {np.percentile(shift, 95):.0f} | unchanged {np.mean(shift == 0):.1%}")
    for key in args.models:
        blob = (MODELS_DIR / "trained_models" / key / "int8.tflite").read_bytes()
        for label, column in (("annotated sample", "annotated"), ("largest deflection", "deflection")):
            arrays = {"window": beats[column][..., None]}
            if key in WITH_RR:
                arrays["rr"] = rr_feature_matrix(beats[f"r_{column}"], beats["record"])
            print(f"model {key:>4s} INT8, cut at the {label:18s}: "
                  f"{score(y, bench.predict(blob, arrays))}")


if __name__ == "__main__":
    main()
