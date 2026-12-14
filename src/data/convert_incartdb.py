"""MIT-BIH Malignant Ventricular Ectopy Database (INCART) -> common beat format.

75 half-hour 12-lead records at 257 Hz with expert beat annotations, converted
like MIT-BIH (convert_mitdb.py):
  - lead II, by name (sig_name "II");
  - 257 -> 360 Hz (360/257), then the 0.5-40 Hz band-pass;
  - R peaks from the expert annotations, scaled to the resampled record, and
    the AAMI class and the symbol of every beat (label_src 'beat', peak_src
    'annot');
  - the rhythm notes of the .atr file — 12 in the whole database: '(AFIB',
    '(PREX' (pre-excitation) and '(WPWAF' (WPW with atrial fibrillation) —
    resolved per beat as in MIT-BIH. AFIB is a rhythm group of the master;
    PREX and WPWAF are kept as they are and grouped as OTHER.
The database was collected for ventricular ectopy: its 20,013 'V' beats make
it the largest source of the V class in the master, and its 3,174 'R' beats
are right bundle branch block beats like those of MIT-BIH. Symbols with no
AAMI class are left out: 'n' (supraventricular escape, 32 beats), 'B' (1) and
the '+' rhythm-change markers.
The 32 patients are those of the header comment 'patient N' — the grouping of
files-patients-diagnoses.txt — so the records of one patient share a
patient_id and never fall in two splits (build_master.py).
The header's other comments (age, sex, '<diagnoses> ...', a note such as
'PVCs, noise') are kept as free text in dx_raw; the database has no diagnosis
codes.

Usage: python -I src/data/convert_incartdb.py [--workers N] [--limit N] [--force]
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

LEAD = "II"


def record_ids() -> list:
    return sorted(path.stem for path in DATASET_DIRS["incartdb"].glob("I*.hea"))


def patient_of(rec) -> str:
    """The patient of the header comment 'patient N'."""
    return next(c.split()[1] for c in rec.comments if c.startswith("patient "))


def diagnosis(rec) -> str:
    """What the header says about the patient: the diseases named after
    '<diagnoses>' in the first comment, and the third comment (a note on the
    rhythm found, e.g. 'PVCs, noise')."""
    diseases = rec.comments[0].split("<diagnoses>")[-1].strip() \
        if "<diagnoses>" in rec.comments[0] else ""
    note = rec.comments[2].strip() if len(rec.comments) > 2 else ""
    return "; ".join(text for text in (diseases, note) if text)


def convert_shard(record_id: str) -> int:
    rec = wfdb.rdrecord(str(DATASET_DIRS["incartdb"] / record_id))
    lead = common.find_lead(rec.sig_name, LEAD)
    signal, scale = common.to_model_rate(rec.p_signal[:, lead].astype(np.float64), rec.fs)
    if not np.isfinite(signal).all():
        raise ValueError("non-finite samples")
    filtered = bandpass(signal)
    ann = wfdb.rdann(str(DATASET_DIRS["incartdb"] / record_id), "atr")
    samples, symbols = np.asarray(ann.sample), np.asarray(ann.symbol)
    mark_samples, mark_codes = common.rhythm_markers(ann)

    group = np.array([SYMBOL_TO_GROUP.get(sym, "") for sym in symbols])
    is_beat = group != ""      # n, B and + are not beats of a class
    r_idx = np.round(samples[is_beat].astype(np.float64) * scale).astype(np.int64)
    X, r_kept, kept = common.cut_beats(common.zscore(filtered), r_idx)
    if not len(X):
        raise ValueError("no complete beat window")

    rhythm = common.beat_rhythm(np.round(mark_samples * scale).astype(np.int64),
                                mark_codes, r_kept)
    common.save_part("incartdb", record_id, common.make_part(
        X, r_kept, "incartdb", record_id, f"P{patient_of(rec)}",
        y=group[is_beat][kept], beat_sym=symbols[is_beat][kept],
        label_src=common.LABEL_BEAT, peak_src=common.PEAK_ANNOT,
        dx_raw=diagnosis(rec),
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
    print(f"incartdb: {len(records)} records, "
          f"{len({patient_of(wfdb.rdheader(str(DATASET_DIRS['incartdb'] / r))) for r in records})} patients")
    common.run_shards(convert_shard, "incartdb", records, context=None,
                      workers=args.workers, limit=args.limit, force=args.force)


if __name__ == "__main__":
    main()
