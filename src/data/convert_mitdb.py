"""MIT-BIH Arrhythmia Database -> common beat format (data/.cache/common/mitdb).

One shard per record. Beats are cut on the expert annotation R peaks exactly
as src/data/preprocess.py does, so the N/S/V rows reproduce mitbih_nsv.npz
beat for beat — with one deliberate difference in the lead: this converter
takes MLII (lead II) wherever the record has it, which record 114 has on its
second channel; v1 always took the first channel (V5 there). Records 102 and
104 have no MLII and keep their first channel. Unlike v1, fusion (F) and
paced / unclassifiable (Q) beats are kept as well: `y` holds all five AAMI
classes and a training script selects the ones it models. The rhythm
annotations of the same .atr file give every beat its beat-resolved rhythm
context. Records 201 and 202 are two halves of one patient and share a
patient_id.

Usage: python src/data/convert_mitdb.py [--workers N] [--limit N] [--force]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_RAW_DIR, MITDB_RECORDS  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402

SAME_PATIENT = {"202": "201"}   # records 201 and 202: two halves, one patient


def record_signal(record_id: str) -> np.ndarray:
    """Band-passed lead II (MLII) of a record; its first channel when it has none.

    MLII is the first channel of 45 records and the second one of record 114;
    records 102 and 104 have no MLII, so their first channel (V5) is used.
    """
    rec = wfdb.rdrecord(str(DATA_RAW_DIR / record_id))
    lead = rec.sig_name.index("MLII") if "MLII" in rec.sig_name else 0
    return bandpass(rec.p_signal[:, lead].astype(np.float64))


def convert_shard(record_id: str) -> int:
    signal = record_signal(record_id)                    # band-passed lead II
    ann = wfdb.rdann(str(DATA_RAW_DIR / record_id), "atr")
    samples, symbols = ann.sample, ann.symbol
    mark_samples, mark_codes = common.rhythm_markers(ann)

    group = np.array([SYMBOL_TO_GROUP.get(sym, "") for sym in symbols])
    is_beat = group != ""      # noise, rhythm and comment annotations are out
    r_idx = np.asarray(samples, dtype=np.int64)[is_beat]
    X, r_kept, kept = common.cut_beats(common.zscore(signal), r_idx)
    if not len(X):
        raise ValueError("no complete beat window")

    rhythm = common.beat_rhythm(mark_samples, mark_codes, r_kept)
    common.save_part("mitdb", record_id, common.make_part(
        X, r_kept, "mitdb", record_id, SAME_PATIENT.get(record_id, record_id),
        y=group[is_beat][kept], beat_sym=np.asarray(symbols)[is_beat][kept],
        label_src=common.LABEL_BEAT, peak_src=common.PEAK_ANNOT,
        rhythm=rhythm, rhythm_grp=[common.rhythm_group(c) for c in rhythm],
        rhythm_src=common.RHYTHM_SEGMENT))
    return len(X)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=1,
                        help="parallel records (default 1)")
    parser.add_argument("--limit", type=int, default=None,
                        help="convert only the first N records (smoke test)")
    parser.add_argument("--force", action="store_true",
                        help="reconvert records that already have a part")
    args = parser.parse_args()
    common.run_shards(convert_shard, "mitdb", MITDB_RECORDS, context=None,
                      workers=args.workers, limit=args.limit, force=args.force)


if __name__ == "__main__":
    main()
