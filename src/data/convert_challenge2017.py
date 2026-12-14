"""PhysioNet / Computing in Cardiology Challenge 2017 -> common beat format.

8,528 single-lead recordings of 9 to 61 s made with a handheld device at
300 Hz, with one label per record — REFERENCE-v3.csv, the final version of the
labels (training2017/REFERENCE.csv is an earlier one):
  - lead ECG, the only lead of the recorder. It is not lead II: the recorder
    was held between the hands, so the signal is closer to lead I;
  - 300 -> 360 Hz (6/5), then the 0.5-40 Hz band-pass;
  - R peaks are found on the signal with the three-detector rule of
    common.combine_peaks. The detectors were chosen on hospital ECGs, so they
    were tried on this database first (src/evaluation/mixing_checks.py): the
    check detector confirms a median 100 % of the leader's peaks on the normal
    records, 98.6 % on the AF records and 85 % on the noisy ones;
  - beats: N where the record is labelled N and its beats look like a normal
    rhythm (common.normal_beat_positions; label_src 'record'); U everywhere
    else. The other labels say what the whole recording is, not what a single
    beat is;
  - rhythm: the reference label as a record-level rhythm — N -> N (group SR),
    A (atrial fibrillation) -> AFIB, O (other rhythm) -> O and ~ (noisy) -> ~
    (both group OTHER). dx holds the reference label itself;
  - quality: the share of the leader's peaks that the check detector confirms
    (common.confirmation), one number per record; build_master.py keeps them
    in the meta as record_quality. Noisy records are converted like the
    others and marked, not dropped, so that poor records can be left out on a
    measured ground before training.
The duration of every record is kept as well (meta: record_seconds).
One patient per record without a patient id: one record is one patient, split
stratified by the reference label in build_master.py.

Records are sharded 100 at a time in record order.

Usage: python -I src/data/convert_challenge2017.py [--workers N] [--limit N] [--force]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import bandpass  # noqa: E402

LEAD = "ECG"
SHARD_RECORDS = 100
NORMAL = "N"                                 # reference label: normal rhythm
RHYTHM = {"N": "N", "A": "AFIB", "O": "O", "~": "~"}   # reference label -> rhythm code


def load_context(root: Path) -> dict:
    """Records to convert and the reference label of each."""
    names = sorted(path.stem for path in (root / "training2017").glob("*.hea"))
    with open(root / "REFERENCE-v3.csv", encoding="utf-8") as fh:
        reference = dict(line.strip().split(",") for line in fh if line.strip())
    unknown = sorted(set(reference.values()) - set(RHYTHM))
    if unknown:
        raise SystemExit(f"reference label(s) without a rule: {unknown}")
    return {"root": root, "labels": reference,
            "shards": {names[i]: names[i:i + SHARD_RECORDS]
                       for i in range(0, len(names), SHARD_RECORDS)}}


def convert_record(context: dict, name: str) -> dict:
    path = context["root"] / "training2017" / name
    header = wfdb.rdheader(str(path))
    signal, _ = wfdb.rdsamp(str(path), channels=[common.find_lead(header.sig_name, LEAD)])
    signal, _ = common.to_model_rate(signal[:, 0].astype(np.float64), header.fs)
    if not np.isfinite(signal).all():
        raise ValueError("non-finite samples")
    filtered = bandpass(signal)
    found = common.run_detectors(filtered)
    peaks, check_peaks = common.combine_peaks(found), found[common.PEAK_CHECK]
    X, r_kept, _ = common.cut_beats(common.zscore(filtered), peaks)
    if not len(X):
        raise ValueError("no complete beat window")

    label = context["labels"][name]
    rhythm = RHYTHM[label]
    confirmed = (label == NORMAL
                 and common.normal_beat_positions(r_kept, len(filtered), check_peaks))
    part = common.make_part(
        X, r_kept, "challenge2017", name, name,
        y="N" if confirmed else common.UNLABELLED,
        label_src=common.LABEL_RECORD if confirmed else common.LABEL_NONE,
        peak_src=common.PEAK_DETECTED, dx=label, dx_raw=label,
        rhythm=rhythm, rhythm_grp=common.rhythm_group(rhythm),
        rhythm_src=common.RHYTHM_RECORD)
    part["quality"] = np.full(len(X), common.confirmation(found[common.PEAK_PRIMARY], check_peaks),
                              dtype=np.float32)
    part["seconds"] = np.full(len(X), len(filtered) / common.SAMPLING_RATE_HZ, dtype=np.float32)
    return part


def convert_shard(shard: str) -> int:
    context = common.worker_context()
    parts = []
    for name in context["shards"][shard]:
        if name not in context["labels"]:
            common.note(f"{name}: no reference label")
            continue
        try:
            parts.append(convert_record(context, name))
        except Exception as exc:  # noqa: BLE001 — keep the rest of the shard
            common.note(f"{name}: {type(exc).__name__}: {exc}")
    if not parts:
        raise ValueError("no record of the shard could be converted")
    common.save_part("challenge2017", shard, common.join_parts(parts))
    return sum(len(part["y"]) for part in parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=common.default_workers(),
                        help=f"parallel shards (default {common.default_workers()})")
    parser.add_argument("--limit", type=int, default=None,
                        help="convert only the first N shards (smoke test)")
    parser.add_argument("--force", action="store_true",
                        help="reconvert shards that already have a part")
    args = parser.parse_args()
    context = load_context(DATASET_DIRS["challenge2017"])
    print(f"challenge2017: {sum(map(len, context['shards'].values())):,} records, "
          f"{len(context['shards'])} shards")
    common.run_shards(convert_shard, "challenge2017", sorted(context["shards"]),
                      context, workers=args.workers, limit=args.limit,
                      force=args.force)


if __name__ == "__main__":
    main()
