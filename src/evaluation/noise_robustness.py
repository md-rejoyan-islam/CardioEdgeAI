"""Noise robustness of the trained networks.

For every network whose TFLite model is saved in models/trained_models/[<tag>/]<model>/:

  test A    with a piece of the NSTDB noise bank added at 24, 18, 12 and 6 dB,
            and with every beat reversed (the electrodes swapped);
  stress    the stressed beats of data/processed/nstdb_stress.npz — MIT-BIH
            records 118 and 119 with electrode-motion noise — by measured SNR.

    python -I src/evaluation/noise_robustness.py                    # the plain run, INT8 models
    python -I src/evaluation/noise_robustness.py --tag aug          # an augmented run
    python -I src/evaluation/noise_robustness.py --stage before     # the float32 TFLite models
    python -I src/evaluation/noise_robustness.py --models 6,10 --quick

Measures every network whose result file docs/common_results/<model>[_<tag>].json
exists, so that a model left as it was on an earlier build is not mixed in.
Writes docs/common_results/robustness[_<tag>].json and prints two tables.
The R peaks are not moved when noise is added: what is measured is how the
model stands up to a changed beat shape at the same positions, which is what
the augmentation of src/models/augment.py trains. The classical models are
not measured here — their ports are numpy arrays called in their own scripts.
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")   # before TensorFlow is imported

import numpy as np  # noqa: E402

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import MODELS_DIR  # noqa: E402
from src.data import convert_nstdb  # noqa: E402
from src.evaluation import common_bench as bench  # noqa: E402
from src.models import augment, candidates, common_data  # noqa: E402
from src.models.train_common_nn import Data, FILES, MODEL_DIR, STUDENT, inputs, needs_context  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parents[2] / "docs" / "common_results"
KEYS = list(candidates.MODELS) + [STUDENT]
SNRS = (24.0, 18.0, 12.0, 6.0)
BINS = (-np.inf, -6.0, 0.0, 6.0, 12.0, np.inf)     # measured SNR, dB
BIN_NAMES = ("under -6 dB", "-6 to 0 dB", "0 to 6 dB", "6 to 12 dB", "over 12 dB")
SEED = 42


def stress_beats() -> dict:
    """The stressed beats in the form `inputs` reads: windows, R peaks,
    classes, record, and the five-beat context of the sequence models."""
    with np.load(convert_nstdb.STRESS_PATH, allow_pickle=False) as data:
        record, r = data["record"], data["r"]
        n = len(r)
        starts = np.flatnonzero(np.r_[True, record[1:] != record[:-1]])
        position = np.arange(n) - np.repeat(starts, np.diff(np.r_[starts, n]))
        beats = {"X": data["X"], "r": r, "record": record,
                 "y": np.searchsorted(common_data.CLASSES, data["y"]),
                 "noisy": data["noisy"].astype(bool), "snr_db": data["snr_db"],
                 "has_context": position >= common_data.CONTEXT - 1,
                 "context": np.arange(n)[:, None] - np.arange(common_data.CONTEXT - 1, -1, -1)}
    from src.models.cnn import rr_feature_matrix  # noqa: E402 — needs TensorFlow
    beats["rr"] = rr_feature_matrix(r, record).astype(np.float32)
    return beats


def with_noise(x: dict, snr_db: float, bank: np.ndarray, seed: int) -> dict:
    """A copy of the input tensors with a piece of noise added to every
    window — each window input of a sequence model with noise of its own."""
    out = {name: value.copy() for name, value in x.items()}
    rows = len(next(iter(out.values())))
    chosen = augment.plan(rows, seed, {"noise": 1.0})
    for k, name in enumerate(out):
        if name != "rr":
            augment.apply(out[name], chosen, seed + k, snr_db=(snr_db, snr_db), bank=bank)
    return out


def reversed_(x: dict) -> dict:
    return {name: -value if name != "rr" else value for name, value in x.items()}


def take(x: dict, rows: np.ndarray) -> dict:
    return {name: value[rows] for name, value in x.items()}


def measure(key: str, blob: bytes, beats: dict, stress: dict, bank, quick: bool) -> dict:
    data = Data(key, beats, tests_only=True)            # its test A rows follow the model's context rule
    x, y = data.inputs("mitbih"), data.y["mitbih"]
    if quick:                                          # every twentieth beat
        rows = np.arange(0, len(y), 20)
        x, y = take(x, rows), y[rows]
    out = {"test_a": {"clean": bench.metrics(y, bench.predict(blob, x)),
                      "reversed": bench.metrics(y, bench.predict(blob, reversed_(x)))}}
    for snr in SNRS:
        out["test_a"][f"{snr:g} dB"] = bench.metrics(
            y, bench.predict(blob, with_noise(x, snr, bank, SEED)))

    rows = np.flatnonzero(stress["has_context"] if needs_context(key) else np.ones(len(stress["y"]), bool))
    sx, sy = inputs(stress, rows, data.sequence, data.rr), stress["y"][rows]
    noisy, snr = stress["noisy"][rows], stress["snr_db"][rows]
    out["stress"] = {"beats": int(len(sy))}
    if noisy.any():
        out["stress"]["clean parts of the same records"] = bench.metrics(sy[~noisy], bench.predict(blob, take(sx, np.flatnonzero(~noisy))))
        out["stress"]["all noisy beats"] = bench.metrics(sy[noisy], bench.predict(blob, take(sx, np.flatnonzero(noisy))))
        for name, low, high in zip(BIN_NAMES, BINS[:-1], BINS[1:]):
            inside = np.flatnonzero(noisy & (snr >= low) & (snr < high))
            out["stress"][name] = {"beats": int(len(inside))}
            if len(inside):
                out["stress"][name].update(bench.metrics(sy[inside], bench.predict(blob, take(sx, inside))))
    return out


def table(title: str, results: dict, part: str, columns: list, what: str) -> None:
    print(f"\n{title}\n")
    print("| # | Model | " + " | ".join(columns) + " |")
    print("|---|---|" + "---|" * len(columns))
    for key, result in results.items():
        cells = []
        for column in columns:
            block = result[part].get(column)
            cells.append("—" if not block or what not in block else f"{block[what]:.3f}")
        print(f"| {key} | {result['name']} | " + " | ".join(cells) + " |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default="",
                        help="models to measure, comma separated (default: every model whose result file "
                             "docs/common_results/<model>[_<tag>].json exists)")
    parser.add_argument("--stage", choices=("after", "before"), default="after",
                        help="the INT8 model (default) or the float32 TFLite model")
    parser.add_argument("--tag", default="", help="the run kept apart with --tag by the training script")
    parser.add_argument("--quick", action="store_true", help="every twentieth beat of test A")
    args = parser.parse_args()
    tag = f"_{args.tag}" if args.tag else ""
    directory = MODEL_DIR / args.tag if args.tag else MODEL_DIR
    keys = [k.strip() for k in args.models.split(",") if k.strip()] if args.models else [
        key for key in KEYS if (directory / key / f"{key}{tag}.json").exists() or (RESULTS_DIR / f"{key}{tag}.json").exists()]

    beats, stress = common_data.load_beats(), stress_beats()
    bank = convert_nstdb.load_noise_bank()[0]
    results = {}
    for key in keys:
        path = directory / key / FILES[args.stage]
        if not path.exists():
            print(f"model {key}: {path} not found — skipped")
            continue
        name = candidates.MODELS[key][0] if key in candidates.MODELS else candidates.STUDENT[1]
        print(f"measuring model {key}: {name} ({path.name})", flush=True)
        results[key] = {"key": key, "name": name, "stage": args.stage, **measure(
            key, path.read_bytes(), beats, stress, bank, args.quick)}
    if not results:
        raise SystemExit("no model to measure")
    columns = ["clean", "reversed"] + [f"{snr:g} dB" for snr in SNRS]
    table("Test A — accuracy, INT8 model" if args.stage == "after" else "Test A — accuracy, float32 model",
          results, "test_a", columns, "accuracy")
    table("Test A — macro-F1", results, "test_a", columns, "macro_f1")
    table("Stressed beats (NSTDB, records 118 / 119) — accuracy by measured SNR",
          results, "stress", ["clean parts of the same records", "all noisy beats"] + list(BIN_NAMES), "accuracy")
    target = RESULTS_DIR / f"robustness{tag}.json"
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwritten {target}")


if __name__ == "__main__":
    main()
