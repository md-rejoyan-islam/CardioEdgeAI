"""MIT-BIH Atrial Fibrillation Database -> common beat format (…/afdb/).

SUPPLEMENTARY SUBSET NOTE: the local data/raw/afdb/ copy holds 25 recordings
(23 with signals) — a small subset of the official 234-recording PhysioNet
database (https://physionet.org/content/afdb/1.0.0/), selected for long AF/AFL
episodes. Treat AFDB numbers from this repo as coming from the subset, not the
full database. To upgrade to the complete database:
    wget -r -N -c -np https://physionet.org/files/afdb/1.0.0/
    # then move the *.dat/*.atr/*.qrs(*c) files into data/raw/afdb/ and re-run
    # slim_master.py / validate_master.py to rebuild the rhythm master.

One shard per record (about 10 hours), converted one at a time: a record is
resampled (250 -> 360 Hz) and zero-phase filtered as a whole, exactly like the
30-minute MIT-BIH records.

Only the rhythm annotations (.atr) were prepared manually. The beat
annotations (.qrs; manually corrected .qrsc for records 05091 and 07859) come
from an automated detector that labels every beat as if normal, so they locate
the R peaks but are not beat labels: every AFDB beat keeps y = 'U' (peak_src =
'auto') and carries its rhythm context (AFIB / AFL / J / N) instead. Records
00735 and 03665 ship without signal files and cannot be converted.

The lead is ECG1 (channel 0). PhysioNet does not document which lead ECG1 and
ECG2 are, and the beat templates show the electrodes were not hooked up the
same way in every record, so AFDB is primarily a source of rhythm labels and
RR intervals (which do not depend on the lead). Each part also stores the
band-passed amplitude of its record (99th - 1st percentile, mV) as a quality
indicator.

Usage: python src/data/convert_afdb.py [--limit N] [--force]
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

LEAD = "ECG1"


def rhythm_markers(path: Path):
    """(sample at the record's rate, code) of every rhythm annotation."""
    ann = wfdb.rdann(str(path), "atr")
    samples, codes = [], []
    for sample, note in zip(ann.sample, ann.aux_note):
        if note.startswith("("):
            samples.append(sample)
            codes.append(note[1:].strip("\x00"))
    return np.asarray(samples, dtype=np.float64), codes


def convert_shard(record_id: str) -> int:
    path = DATASET_DIRS["afdb"] / record_id
    header = wfdb.rdheader(str(path))
    lead = common.find_lead(header.sig_name, LEAD)
    signal, _ = wfdb.rdsamp(str(path), channels=[lead])
    signal, scale = common.to_model_rate(signal[:, 0].astype(np.float64),
                                         header.fs)
    filtered = bandpass(signal)
    del signal

    # corrected beat annotations when the database provides them
    ann = wfdb.rdann(str(path),
                     "qrsc" if path.with_suffix(".qrsc").exists() else "qrs")
    order = np.argsort(ann.sample, kind="stable")
    r_idx = np.round(np.asarray(ann.sample, dtype=np.float64)[order] * scale
                     ).astype(np.int64)
    beat_sym = np.asarray(ann.symbol)[order]

    norm = common.zscore(filtered)
    amp_mv = float(np.percentile(filtered, 99) - np.percentile(filtered, 1))
    del filtered
    X, r_kept, kept = common.cut_beats(norm, r_idx)
    del norm

    mark_samples, mark_codes = rhythm_markers(path)
    segment = np.searchsorted(np.round(mark_samples * scale).astype(np.int64),
                              r_kept, side="right") - 1
    rhythm = np.array([mark_codes[i] if i >= 0 else "" for i in segment])
    part = common.make_part(
        X, r_kept, "afdb", record_id, record_id,
        y=common.UNLABELLED, beat_sym=beat_sym[kept],
        label_src=common.LABEL_NONE, peak_src=common.PEAK_AUTO,
        rhythm=rhythm, rhythm_grp=[common.rhythm_group(c) for c in rhythm],
        rhythm_src=common.RHYTHM_SEGMENT)
    part["amp_mv"] = np.array([amp_mv], dtype=np.float32)
    common.save_part("afdb", record_id, part)
    return len(X)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None,
                        help="convert only the first N records (smoke test)")
    parser.add_argument("--force", action="store_true",
                        help="reconvert records that already have a part")
    args = parser.parse_args()
    root = DATASET_DIRS["afdb"]
    records = sorted(p.stem for p in root.glob("*.dat"))
    print(f"afdb: {len(records)} records with signal files")
    common.run_shards(convert_shard, "afdb", records, context=None,
                      limit=args.limit, force=args.force)


if __name__ == "__main__":
    main()
