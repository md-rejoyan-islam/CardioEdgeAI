"""CPSC 2018 (Training_WFDB) -> common beat format (data/.cache/common/cpsc2018).

6,877 twelve-lead ECGs of 6 to 144 s at 500 Hz, without beat annotations,
handled like Chapman (convert_chapman.py):
  - lead II is taken by name and resampled 500 -> 360 Hz (18/25);
  - R peaks are found on the signal with the three-detector rule of
    common.combine_peaks (common.detect_peaks);
  - a record whose only diagnosis (header line '#Dx:') is Normal Sinus Rhythm,
    SNOMED-CT 426783006, is a confirmed-normal ECG — provided the beats found
    on its signal look like a normal rhythm (common.normal_beat_positions:
    intervals inside 0.33-2 s, below 120 bpm, confirmed by the check detector)
    — and each of its beats is labelled N (label_src 'record'). Every other
    record keeps its SNOMED-CT codes in dx but gets no beat label (y = 'U'): a
    diagnosis of, say, RBBB or premature beats does not say which beats are
    which.
The rhythm diagnoses among the codes (SR, AFIB) are copied into the per-beat
rhythm columns as a record-level rhythm label, named with Chapman's
ConditionNames_SNOMED-CT.csv — the table of this hospital group's codes. Of
the nine codes this database uses, only 164884008 is not in that table; it is
kept as a code and is not a rhythm.
One patient per record without a patient id: one record is one patient, split
stratified by rhythm (by diagnosis where a record has none) in
build_master.py. The duration of every record is kept (build_master.py writes
it to the meta as record_seconds): the records are not all of one length.

Records are sharded 100 at a time in record order.

Usage: python -I src/data/convert_cpsc2018.py [--workers N] [--limit N] [--force]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS  # noqa: E402
from src.data import common  # noqa: E402
from src.data.convert_chapman import RHYTHM_ACRONYMS  # noqa: E402
from src.data.preprocess import bandpass  # noqa: E402

LEAD = "II"
SHARD_RECORDS = 100
SINUS_RHYTHM = "426783006"        # SNOMED-CT: normal sinus rhythm


def load_context(root: Path) -> dict:
    """Records to convert and the SNOMED-CT -> acronym table (Chapman's)."""
    names = sorted(path.stem for path in (root / "Training_WFDB").glob("*.hea"))
    table = pd.read_csv(DATASET_DIRS["chapman"] / "ConditionNames_SNOMED-CT.csv",
                        encoding="utf-8-sig", usecols=["Acronym Name", "Snomed_CT"])
    return {"root": root,
            "shards": {names[i]: names[i:i + SHARD_RECORDS]
                       for i in range(0, len(names), SHARD_RECORDS)},
            "acronym": {str(code): str(acr) for acr, code in
                        zip(table["Acronym Name"], table["Snomed_CT"])}}


def dx_codes(header) -> list:
    """Diagnosis codes of the header line '#Dx: ...'."""
    line = next((c for c in header.comments if c.startswith("Dx:")), "")
    return [code.strip() for code in line[3:].split(",") if code.strip()]


def convert_record(context: dict, name: str) -> dict:
    path = context["root"] / "Training_WFDB" / name
    header = wfdb.rdheader(str(path))
    signal, _ = wfdb.rdsamp(str(path), channels=[common.find_lead(header.sig_name, LEAD)])
    signal, _ = common.to_model_rate(signal[:, 0].astype(np.float64), header.fs)
    if not np.isfinite(signal).all():
        raise ValueError("non-finite samples")
    filtered = bandpass(signal)
    peak_src, peaks, check_peaks = common.detect_peaks(filtered)
    X, r_kept, _ = common.cut_beats(common.zscore(filtered), peaks)
    if not len(X):
        raise ValueError("no complete beat window")

    codes = dx_codes(header)
    confirmed = (codes == [SINUS_RHYTHM]
                 and common.normal_beat_positions(r_kept, len(filtered), check_peaks))
    acronyms = [context["acronym"].get(code, code) for code in codes]
    rhythms = sorted(a for a in acronyms if a in RHYTHM_ACRONYMS)
    part = common.make_part(
        X, r_kept, "cpsc2018", name, name,
        y="N" if confirmed else common.UNLABELLED,
        label_src=common.LABEL_RECORD if confirmed else common.LABEL_NONE,
        peak_src=peak_src, dx=",".join(codes),
        rhythm=",".join(rhythms), rhythm_grp=common.rhythm_group(*rhythms),
        rhythm_src=common.RHYTHM_RECORD if rhythms else "")
    part["seconds"] = np.full(len(X), len(filtered) / common.SAMPLING_RATE_HZ, dtype=np.float32)
    return part


def convert_shard(shard: str) -> int:
    context = common.worker_context()
    parts = []
    for name in context["shards"][shard]:
        try:
            parts.append(convert_record(context, name))
        except Exception as exc:  # noqa: BLE001 — keep the rest of the shard
            common.note(f"{name}: {type(exc).__name__}: {exc}")
    if not parts:
        raise ValueError("no record of the shard could be converted")
    common.save_part("cpsc2018", shard, common.join_parts(parts))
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
    context = load_context(DATASET_DIRS["cpsc2018"])
    print(f"cpsc2018: {sum(map(len, context['shards'].values())):,} records, "
          f"{len(context['shards'])} shards")
    common.run_shards(convert_shard, "cpsc2018", sorted(context["shards"]),
                      context, workers=args.workers, limit=args.limit,
                      force=args.force)


if __name__ == "__main__":
    main()
