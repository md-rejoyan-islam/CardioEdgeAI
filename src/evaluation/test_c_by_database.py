"""Test C split by database: SVDB (128 Hz) against INCART (257 Hz).

Both databases carry expert beat labels, and SVDB supplies most of the S
beats the models are trained on. Its beats are smoother than those of every
other database, so a model may learn "smooth = S" (COMMON_FORMAT.md, section
7.2). This shows, for every saved INT8 network, how it does on the SVDB test
beats and on the INCART test beats — accuracy, recall of S and V, and how
many normal beats it calls S — and, with --tag, the same for a training run
kept apart with that tag (one made with `--augment rate`):

    python -I src/evaluation/test_c_by_database.py
    python -I src/evaluation/test_c_by_database.py --tag aug

Only the networks: the classical models are measured inside their own script.
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")   # before TensorFlow is imported

import numpy as np  # noqa: E402

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.evaluation import common_bench as bench  # noqa: E402
from src.evaluation.noise_robustness import KEYS, RESULTS_DIR  # noqa: E402
from src.models import common_data  # noqa: E402
from src.models.train_common_nn import FILES, MODEL_DIR, inputs  # noqa: E402

DATABASES = ("svdb", "incartdb")


def by_database(key: str, blob: bytes, beats: dict) -> dict:
    """{database: metrics} of one INT8 model on its test beats of test C."""
    from src.models.train_common_nn import Data  # needs TensorFlow loaded

    data = Data(key, beats, tests_only=True)
    rows, dataset = data.rows["svdb_incart"], beats["dataset"][data.rows["svdb_incart"]]
    x = inputs(beats, rows, data.sequence, data.rr)
    prediction = bench.predict(blob, x)
    out = {}
    for name in DATABASES:
        own = np.flatnonzero(dataset == name)
        m = bench.metrics(data.y["svdb_incart"][own], prediction[own])
        normal = own[data.y["svdb_incart"][own] == common_data.CLASSES.index("N")]
        m["beats"] = int(len(own))
        m["N called S"] = float(np.mean(prediction[normal] == common_data.CLASSES.index("S")))
        out[name] = m
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tag", default="", help="the run kept apart with --tag by the training script")
    parser.add_argument("--models", default="",
                        help="models to measure, comma separated (default: every network whose result file "
                             "docs/common_results/<model>[_<tag>].json exists)")
    args = parser.parse_args()
    keys = [k.strip() for k in args.models.split(",") if k.strip()] if args.models else list(KEYS)
    runs = [("plain", "", MODEL_DIR)] + ([(args.tag, "_" + args.tag, MODEL_DIR / args.tag)] if args.tag else [])
    beats = common_data.load_beats()
    results = {}
    for run, suffix, directory in runs:
        for key in keys:
            # a network left as it was on an earlier build has no result file of this run
            path = directory / key / FILES["after"]
            if path.exists() and ((directory / key / f"{key}{suffix}.json").exists() or (RESULTS_DIR / f"{key}{suffix}.json").exists()):
                print(f"measuring {run} model {key}", flush=True)
                results[f"{key}{suffix}"] = by_database(key, path.read_bytes(), beats)
    columns = [("accuracy", "accuracy"), ("S recall", "recall S"), ("V recall", "recall V"), ("N called S", "N called S")]
    for name, short in (("svdb", "SVDB (128 Hz)"), ("incartdb", "INCART (257 Hz)")):
        print(f"\n{name} test beats — INT8 models")
        print("| Model | run | beats | " + " | ".join(title for title, _ in columns) + " |")
        print("|---|---|---:|" + "---|" * len(columns))
        for stored, result in results.items():
            m = result[name]
            cells = []
            for title, what in columns:
                if what.startswith("recall "):
                    cells.append(f"{m['per_class'][what.split()[1]]['recall']:.3f}")
                else:
                    cells.append(f"{m[what]:.3f}")
            key, _, run = stored.partition("_")
            print(f"| {key} | {run or 'plain'} | {m['beats']:,} | " + " | ".join(cells) + " |")
    target = RESULTS_DIR / f"test_c_by_database{'_' + args.tag if args.tag else ''}.json"
    target.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwritten {target}")


if __name__ == "__main__":
    main()
