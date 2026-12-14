"""MIT-BIH Supraventricular Arrhythmia Database -> common beat format (…/svdb).

78 half-hour two-channel records (ECG1 / ECG2) at 128 Hz with expert beat
annotations, converted like MIT-BIH (convert_mitdb.py):
  - lead ECG1, the first channel. Of the two channels it is the one that looks
    like the leads of the other databases: the normal beats of 58 records point
    up on ECG1, those of 25 records on ECG2
    (src/evaluation/mixing_checks.py, check_lead);
  - 128 -> 360 Hz (45/16), then the 0.5-40 Hz band-pass;
  - R peaks from the expert annotations, their sample numbers scaled to the
    resampled record; every beat carries the AAMI class of its symbol (N / S /
    V / F / Q) and the symbol itself (label_src 'beat', peak_src 'annot').
The database was collected for supraventricular arrhythmias: its 12,196
S-class beats are most of the S class of the master. Symbols with no AAMI class —
'|' (isolated QRS-like artifact), '~' (change of signal quality), '+' (rhythm
change) and 'B' — are not beats of any class and are left out. The database
holds one rhythm note in all, so the rhythm columns are empty almost
everywhere.
SVDB's patient ids are unpublished. No SVDB record could be matched to a
MIT-BIH record by the shape of its normal beats (mixing_checks.py,
check_overlap), so in build_master.py one record is one patient.

Usage: python -I src/data/convert_svdb.py [--workers N] [--limit N] [--force]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402

LEAD = "ECG1"


def record_ids() -> list:
    return sorted(path.stem for path in DATASET_DIRS["svdb"].glob("*.hea"))


def convert_shard(record_id: str) -> int:
    rec = wfdb.rdrecord(str(DATASET_DIRS["svdb"] / record_id))
    lead = common.find_lead(rec.sig_name, LEAD)
    signal, scale = common.to_model_rate(rec.p_signal[:, lead].astype(np.float64), rec.fs)
    if not np.isfinite(signal).all():
        raise ValueError("non-finite samples")
    filtered = bandpass(signal)
    ann = wfdb.rdann(str(DATASET_DIRS["svdb"] / record_id), "atr")
    samples, symbols = np.asarray(ann.sample), np.asarray(ann.symbol)
    mark_samples, mark_codes = common.rhythm_markers(ann)

    group = np.array([SYMBOL_TO_GROUP.get(sym, "") for sym in symbols])
    is_beat = group != ""      # |, ~, + and B are not beats of a class
    r_idx = np.round(samples[is_beat].astype(np.float64) * scale).astype(np.int64)
    X, r_kept, kept = common.cut_beats(common.zscore(filtered), r_idx)
    if not len(X):
        raise ValueError("no complete beat window")

    rhythm = common.beat_rhythm(np.round(mark_samples * scale).astype(np.int64),
                                mark_codes, r_kept)
    common.save_part("svdb", record_id, common.make_part(
        X, r_kept, "svdb", record_id, record_id,
        y=group[is_beat][kept], beat_sym=symbols[is_beat][kept],
        label_src=common.LABEL_BEAT, peak_src=common.PEAK_ANNOT,
        rhythm=rhythm, rhythm_grp=[common.rhythm_group(c) for c in rhythm],
        rhythm_src=common.RHYTHM_SEGMENT if len(mark_codes) else ""))
    return len(X)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4,
                        help="parallel records (default 4)")
    parser.add_argument("--limit", type=int, default=None,
                        help="convert only the first N records (smoke test)")
    parser.add_argument("--force", action="store_true",
                        help="reconvert records that already have a part")
    args = parser.parse_args()
    records = record_ids()
    print(f"svdb: {len(records)} records")
    common.run_shards(convert_shard, "svdb", records, context=None,
                      workers=args.workers, limit=args.limit, force=args.force)


if __name__ == "__main__":
    main()
