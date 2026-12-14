"""PTB-XL (records500) -> common beat format (data/.cache/common/ptbxl).

Records are 10-second 12-lead ECGs without beat annotations, so:
  - lead II is taken by name and resampled 500 -> 360 Hz (18/25);
  - R peaks are found on the signal with the detector chosen against expert
    annotations in src/evaluation/peak_detector_eval.py (common.detect_peaks);
  - a record is a confirmed-normal ECG — every beat labelled N (label_src =
    'record') — only when all of the following hold: its only statements are
    NORM = 100 % and, at most, SR; no extra beat is noted (the database notes
    extra systoles such as "SVES" / "1ES" as free text even when no PVC / PAC
    statement exists); no pacemaker; a human validated the statements; and the
    beats found on its signal look like a normal rhythm (common.normal_beat_
    positions: intervals inside 0.33-2 s, below 120 bpm, confirmed by the
    check detector). A record diagnosed normal on which the detector finds a
    beat every 0.3 s is a detector doubling a T wave or an ectopy the
    diagnosis missed; either way its beats are not normal beats.
    Every other record keeps its diagnosis in dx / dx_raw / dx_super and the
    notes in extra_beats / validated_by_human, but gets no beat label
    (y = 'U'): a record-level "PVC" does not say which beats are ectopic, and
    guessing would inject label noise.
Records are sharded 100 at a time in ecg_id order. The database's own
strat_fold (one fold per patient) drives the fit / val / test split in
build_master.py.

Usage: python src/data/convert_ptbxl.py [--workers N] [--limit N] [--force]
"""
import argparse
import ast
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import bandpass  # noqa: E402

LEAD = "II"
SHARD_RECORDS = 100
NORMAL = "NORM"   # SCP-ECG statement: normal ECG
SINUS = "SR"      # SCP-ECG statement: sinus rhythm (a rhythm, not a diagnosis)
DATABASE_COLUMNS = ["ecg_id", "patient_id", "strat_fold", "scp_codes",
                    "extra_beats", "validated_by_human", "pacemaker"]


def record_path(root: Path, ecg_id: int) -> Path:
    """records500/<id // 1000 * 1000>/<ecg_id>_hr — the 500 Hz record of one ECG
    (PTB-XL keeps every thousand ids in a folder named 00000, 01000, ...)."""
    return (root / "records500" / f"{ecg_id // 1000 * 1000:05d}"
            / f"{ecg_id:05d}_hr")


def load_context(root: Path) -> dict:
    """Everything the workers need, read once from the two CSV files."""
    database = pd.read_csv(root / "ptbxl_database.csv", index_col="ecg_id",
                           usecols=DATABASE_COLUMNS)
    statements = pd.read_csv(root / "scp_statements.csv", index_col=0)
    ids = sorted(int(i) for i in database.index
                 if record_path(root, int(i)).with_suffix(".hea").exists())
    return {
        "root": root,
        "records": {i: (int(database.at[i, "patient_id"]),
                        str(database.at[i, "scp_codes"]),
                        _text(database.at[i, "extra_beats"]),
                        _text(database.at[i, "validated_by_human"]),
                        _text(database.at[i, "pacemaker"])) for i in ids},
        "shards": {f"p{ids[i]:05d}": ids[i:i + SHARD_RECORDS]
                   for i in range(0, len(ids), SHARD_RECORDS)},
        "rhythm_codes": set(statements.index[statements["rhythm"] == 1]),
        "diagnostic_class": {
            code: cls for code, cls in statements["diagnostic_class"].items()
            if isinstance(cls, str)},
    }


def _text(value) -> str:
    """Free text of a database cell ('' for a missing one)."""
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    return value.strip() if isinstance(value, str) else ""


def convert_record(context: dict, ecg_id: int) -> dict:
    patient_id, scp_raw, extra_beats, validated, pacemaker = context["records"][ecg_id]
    path = record_path(context["root"], ecg_id)
    header = wfdb.rdheader(str(path))
    lead = common.find_lead(header.sig_name, LEAD)
    signal, _ = wfdb.rdsamp(str(path), channels=[lead])
    signal, _ = common.to_model_rate(signal[:, 0].astype(np.float64), header.fs)
    if not np.isfinite(signal).all():
        raise ValueError("non-finite samples")
    filtered = bandpass(signal)
    peak_src, peaks, check_peaks = common.detect_peaks(filtered)
    X, r_kept, _ = common.cut_beats(common.zscore(filtered), peaks)
    if not len(X):
        raise ValueError("no complete beat window")

    codes = ast.literal_eval(scp_raw)                # {statement: likelihood}
    confirmed = (codes.get(NORMAL) == 100.0 and set(codes) <= {NORMAL, SINUS}
                 and not extra_beats and not pacemaker and validated == "True"
                 and common.normal_beat_positions(r_kept, len(filtered), check_peaks))
    rhythms = sorted(code for code in codes if code in context["rhythm_codes"])
    classes = sorted({context["diagnostic_class"][code] for code in codes
                      if code in context["diagnostic_class"]})
    return common.make_part(
        X, r_kept, "ptbxl", f"{ecg_id:05d}", patient_id,
        y="N" if confirmed else common.UNLABELLED,
        label_src=common.LABEL_RECORD if confirmed else common.LABEL_NONE,
        peak_src=peak_src,
        dx=",".join(sorted(codes)), dx_raw=scp_raw, dx_super=",".join(classes),
        rhythm=",".join(rhythms), rhythm_grp=common.rhythm_group(*rhythms),
        rhythm_src=common.RHYTHM_RECORD if rhythms else "",
        extra_beats=extra_beats, validated_by_human=validated)


def convert_shard(shard: str) -> int:
    context = common.worker_context()
    parts = []
    for ecg_id in context["shards"][shard]:
        try:
            parts.append(convert_record(context, ecg_id))
        except Exception as exc:  # noqa: BLE001 — keep the rest of the shard
            common.note(f"{ecg_id:05d}: {type(exc).__name__}: {exc}")
    if not parts:
        raise ValueError("no record of the shard could be converted")
    common.save_part("ptbxl", shard, common.join_parts(parts))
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
    context = load_context(DATASET_DIRS["ptbxl"])
    print(f"ptbxl: {len(context['records']):,} records, "
          f"{len(context['shards'])} shards")
    common.run_shards(convert_shard, "ptbxl", sorted(context["shards"]),
                      context, workers=args.workers, limit=args.limit,
                      force=args.force)


if __name__ == "__main__":
    main()
