"""Chapman-Shaoxing 12-lead database -> common beat format (…/chapman/).

45,152 ten-second 12-lead ECGs, one record per patient, without beat
annotations, handled like PTB-XL:
  - lead II is taken by name and resampled 500 -> 360 Hz;
  - R peaks are found on the signal with the detector chosen against expert
    annotations in src/evaluation/peak_detector_eval.py (common.detect_peaks);
  - a record whose only diagnosis is Sinus Rhythm (SNOMED 426783006) is a
    confirmed-normal ECG — provided the beats found on its signal look like a
    normal rhythm (common.normal_beat_positions: intervals inside 0.33-2 s,
    below 120 bpm, confirmed by the check detector) — and each of its beats is
    labelled N (label_src = 'record'). Every other record keeps its SNOMED
    diagnosis codes in dx but gets no beat label (y = 'U').
The rhythm diagnoses among the codes (SR, SB, ST, AFIB, AF, ...) are copied
into the per-beat rhythm columns as a record-level rhythm label.

One shard per WFDBRecords/<group>/<folder> (about 100 records).

Usage: python src/data/convert_chapman.py [--workers N] [--limit N] [--force]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import wfdb
from scipy.io import loadmat

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import bandpass  # noqa: E402

LEAD = "II"
SINUS_RHYTHM = "426783006"        # SNOMED-CT: normal sinus rhythm
# Rhythm diagnoses of ConditionNames_SNOMED-CT.csv (acronyms as printed there)
RHYTHM_ACRONYMS = {"SR", "SB", "ST", "AFIB", "AF", "SA", "SVT", "AT",
                   "AVNRT", "AVRT", "SAAWR"}


def record_path(root: Path, shard: str, name: str) -> Path:
    """WFDBRecords/<group>/<folder>/<name> for a shard id like '01_010'."""
    return root / "WFDBRecords" / shard[:2] / shard[3:] / name


def load_context(root: Path) -> dict:
    """Folders to convert and the SNOMED-CT -> acronym table of the database."""
    shards = {}
    for folder in sorted((root / "WFDBRecords").glob("*/*")):
        if folder.is_dir():
            names = sorted(p.stem for p in folder.glob("*.hea"))
            if names:
                shards[f"{folder.parent.name}_{folder.name}"] = names
    table = pd.read_csv(root / "ConditionNames_SNOMED-CT.csv",
                        encoding="utf-8-sig", usecols=["Acronym Name", "Snomed_CT"])
    return {"root": root, "shards": shards,
            "acronym": {str(code): str(acr) for acr, code in
                        zip(table["Acronym Name"], table["Snomed_CT"])}}


def read_record(path: Path):
    """Lead II (mV), sampling rate, diagnosis codes of one record."""
    path = Path(path)
    try:
        rec = wfdb.rdrecord(str(path))
        return (rec.p_signal[:, common.find_lead(rec.sig_name, LEAD)],
                rec.fs, _dx_codes(rec.comments))
    except (ValueError, IndexError):
        return _read_corrupted_header(path)


def _dx_codes(comments) -> list:
    for line in comments:
        if line.startswith("Dx:"):
            return [code.strip() for code in line[3:].split(",") if code.strip()]
    return []


def _read_corrupted_header(path: Path):
    """Fallback for the two headers wfdb cannot read. In both the record line
    has run into the lead I line: JS01052.hea carries "500000/mV" where the
    date belongs, JS23074.hea reads "S23074 12 500 5000 JS23074.mat ...". The
    MATLAB file is read directly; its rows follow the signal lines, so the
    lead is found by name among them — the first line included, since in both
    files it is the damaged lead I line, and lead II is the second row.
    """
    lines = path.with_suffix(".hea").read_text(encoding="utf-8",
                                               errors="replace").splitlines()
    specs = [line.split() for line in lines if line.strip() and not line.startswith("#")]
    names = [spec[-1] for spec in specs]
    signal = loadmat(str(path) + ".mat")["val"]
    if len(specs) != signal.shape[0]:
        raise ValueError(f"{len(specs)} signal lines for {signal.shape[0]} rows in the .mat file")
    lead = common.find_lead(names, LEAD)
    gain = float(specs[lead][2].split("/")[0])    # e.g. "1000/mV"
    comments = [line[1:] for line in lines if line.startswith("#")]
    return (signal[lead].astype(np.float64) / gain, int(lines[0].split()[2]),
            _dx_codes(comments))


def convert_record(context: dict, shard: str, name: str) -> dict:
    signal, fs, codes = read_record(record_path(context["root"], shard, name))
    signal, _ = common.to_model_rate(signal, fs)
    if not np.isfinite(signal).all():
        raise ValueError("non-finite samples")
    filtered = bandpass(signal)
    peak_src, peaks, check_peaks = common.detect_peaks(filtered)
    X, r_kept, _ = common.cut_beats(common.zscore(filtered), peaks)
    if not len(X):
        raise ValueError("no complete beat window")

    acronyms = [context["acronym"].get(code, code) for code in codes]
    rhythms = sorted(a for a in acronyms if a in RHYTHM_ACRONYMS)
    confirmed = (codes == [SINUS_RHYTHM]
                 and common.normal_beat_positions(r_kept, len(filtered), check_peaks))
    return common.make_part(
        X, r_kept, "chapman", name, name,
        y="N" if confirmed else common.UNLABELLED,
        label_src=common.LABEL_RECORD if confirmed else common.LABEL_NONE,
        peak_src=peak_src, dx=",".join(codes),
        rhythm=",".join(rhythms), rhythm_grp=common.rhythm_group(*rhythms),
        rhythm_src=common.RHYTHM_RECORD if rhythms else "")


def convert_shard(shard: str) -> int:
    context = common.worker_context()
    parts = []
    for name in context["shards"][shard]:
        try:
            parts.append(convert_record(context, shard, name))
        except Exception as exc:  # noqa: BLE001 — keep the rest of the shard
            common.note(f"{name}: {type(exc).__name__}: {exc}")
    if not parts:
        raise ValueError("no record of the shard could be converted")
    common.save_part("chapman", shard, common.join_parts(parts))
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
    context = load_context(DATASET_DIRS["chapman"])
    print(f"chapman: {sum(map(len, context['shards'].values())):,} records, "
          f"{len(context['shards'])} shards")
    common.run_shards(convert_shard, "chapman", sorted(context["shards"]),
                      context, workers=args.workers, limit=args.limit,
                      force=args.force)


if __name__ == "__main__":
    main()
