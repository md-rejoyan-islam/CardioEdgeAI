"""Run the optimized models through TFLite Micro — on this computer.

common_bench estimates RAM from the flatbuffer: the activations that are
alive at the busiest op. Here the real runtime allocates them.
tools/tflm_arena.cc loads each model into a MicroInterpreter with exactly
the operators the CardioEdgeAI models use, and reports what AllocateTensors()
needed — the number arena_used_bytes() gives on an ESP32 — and whether every
operator of the model is one TFLite Micro has.

    python src/evaluation/tflm_arena.py --binary <path to arena> --version <TFLite Micro commit>

Writes docs/common_results/tflm.json for every model that has a .tflite file,
models/trained_models/<model>/ and — kept apart by --tag — models/trained_models/<tag>/<model>/.
The invoke time it also records is this computer's, not a board's.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import MODELS_DIR  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parents[2] / "models" / "optimized_models" / "reports"
FILES = {"int8": "int8.tflite", "float32": "float32.tflite"}
INVOKES = 2000


ARENA_SIZES = (64 * 1024, 1024 * 1024, 16 * 1024 * 1024)   # tried in turn, one process each


def measure(binary: str, path: Path) -> dict:
    """One model under TFLite Micro: a dict of what the tool printed. The
    arena is offered in turn at growing sizes, because the tool makes a
    single attempt per run."""
    for size in ARENA_SIZES:
        run = subprocess.run([binary, str(path), str(INVOKES), str(size)], capture_output=True,
                             text=True, check=False)
        record = parse(run)
        if record.get("runs") == 1 or record.get("exit") == 3:     # it ran, or an op is missing
            break
    return record


def parse(run) -> dict:
    record = {"ops": {}, "unsupported": []}
    for line in run.stdout.splitlines():
        kind, *rest = line.split(" ", 1)
        if kind == "op":
            name, count = rest[0].rsplit(" x", 1)
            record["ops"][name] = int(count)
        elif kind == "unsupported":
            record["unsupported"].append(rest[0])
        elif kind == "ms":
            record["ms"] = dict(zip(rest[0].split()[::2], map(float, rest[0].split()[1::2])))
        elif kind in ("arena", "file_bytes", "runs"):
            record[kind] = int(rest[0])
        elif kind == "inputs":
            record["inputs"] = rest[0].split(" ")
    record["exit"] = run.returncode
    record["stderr"] = run.stderr.strip()[-300:]
    return record


def models() -> list:
    """[(name, directory)] of every network saved: models/trained_models/<model>/ and,
    under a tag a training run was kept apart with, models/trained_models/<tag>/<model>/
    — named <model>_<tag>, as its result file is."""
    root = MODELS_DIR / "trained_models"
    out = [(path.name, path) for path in sorted(root.glob("*")) if path.is_dir()
           and any((path / name).exists() for name in FILES.values())]
    out += [(f"{path.parent.name}_{path.name}", path) for path in sorted(root.glob("*/*"))
            if path.is_dir() and path.parent.name != "smoke"
            and any((path / name).exists() for name in FILES.values())]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", required=True, help="the arena tool built from tools/tflm_arena.cc")
    parser.add_argument("--version", default="?", help="the TFLite Micro commit the tool was built from")
    args = parser.parse_args()

    results = {"tflite_micro": args.version, "models": {}}
    for name, path in models():
        results["models"][name] = {}
        for kind, filename in FILES.items():
            if (path / filename).exists():
                record = measure(args.binary, path / filename)
                results["models"][name][kind] = record
                print(f"model {name:12s} {kind:7s} "
                      + (f"arena {record['arena']:>7,} B   median {record['ms']['median']:.3f} ms   ops "
                         f"{sum(record['ops'].values())}   unsupported {record['unsupported']}"
                         if record.get("runs") else f"FAILED: {record['stderr'][:120] or record}"))
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "tflm.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
