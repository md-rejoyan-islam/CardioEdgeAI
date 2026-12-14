"""Score the R-peak detection that locates the beats of databases without beat
annotations (PTB-XL, Chapman).

The inference-time detector was chosen in src/evaluation/r_detector_eval.py
on full 30-minute MIT-BIH records. The unannotated databases hold 10-second
records, and detectors that adapt their thresholds behave differently on a
short signal, so every candidate is scored here on MIT-BIH cut into
non-overlapping 10-second pieces, each filtered on its own exactly like a
PTB-XL record (src/data/common.py). The last row is the rule the converters
use, src.data.common.combine_peaks, scored the same way.

Scoring: greedy one-to-one matching inside the ANSI/AAMI EC57 window of
150 ms, over every annotated beat that lies at least 150 ms from both cut
points; detections in the same zones are ignored too (a beat nearer to a cut
loses part of its QRS, and the converters drop such windows as well).
Sensitivity is also reported per heart rate, because that is where the
detectors separate.

Writes docs/peak_detector_eval.json.
"""
import argparse
import json
import multiprocessing
import sys
import time
from pathlib import Path

import neurokit2 as nk
import numpy as np
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_RAW_DIR, MITDB_RECORDS, SAMPLING_RATE_HZ  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402

SEGMENT_S = 10
TOLERANCE_S = 0.15                      # ANSI/AAMI EC57
STRICT_S = 0.05                         # tolerance of docs/r_detector_eval.json
RATE_BANDS = (("slow", 1.2, None), ("normal", 0.5, 1.2),
              ("fast", 0.36, 0.5), ("very_fast", None, 0.36))   # s before the beat
METHODS = ("neurokit", "khamis2016", "hamilton2002", "pantompkins1985",
           "kalidas2017", "rodrigues2021", "christov2004", "elgendi2010",
           "engzeemod2012")
RULE = "combine_peaks (used for PTB-XL / Chapman)"
OUT = Path(__file__).resolve().parents[2] / "docs" / "peak_detector_eval.json"


def segments(record_id: str) -> list:
    """(reference samples, RR before each, {method: peaks}, {method: seconds})
    of every complete 10-second piece of one MIT-BIH record."""
    record = wfdb.rdrecord(str(DATA_RAW_DIR / record_id))
    ann = wfdb.rdann(str(DATA_RAW_DIR / record_id), "atr")
    beats = np.array([s for s, y in zip(ann.sample, ann.symbol)
                      if y in SYMBOL_TO_GROUP], dtype=np.int64)
    before = np.concatenate([[np.nan], np.diff(beats)]) / SAMPLING_RATE_HZ
    size, edge = SEGMENT_S * SAMPLING_RATE_HZ, int(TOLERANCE_S * SAMPLING_RATE_HZ)
    raw = record.p_signal[:, 0].astype(np.float64)
    out = []
    for start in range(0, len(raw) - size + 1, size):
        piece = bandpass(raw[start:start + size])
        inside = (beats >= start + edge) & (beats < start + size - edge)
        found, seconds = {}, {}
        for method in METHODS:
            t0 = time.perf_counter()
            try:
                found[method] = nk.ecg_peaks(piece, sampling_rate=SAMPLING_RATE_HZ,
                                             method=method)[1]["ECG_R_Peaks"]
            except Exception:  # noqa: BLE001 — a detector that crashes found nothing
                found[method] = np.array([], dtype=np.int64)
            seconds[method] = time.perf_counter() - t0
        for method in METHODS:
            peaks = found[method]                 # nobody's beat: a QRS cut in half
            found[method] = peaks[(peaks >= edge) & (peaks < size - edge)]
        out.append((record_id, beats[inside] - start, before[inside], found, seconds))
    return out


def match(detected: np.ndarray, reference: np.ndarray, tolerance: int):
    """Greedy one-to-one matching by distance -> (hit per reference beat,
    position error of every hit in samples, detections without a reference)."""
    hit = np.zeros(len(reference), dtype=bool)
    errors = []
    if len(detected) and len(reference):
        distance = np.abs(detected[:, None].astype(np.int64) - reference[None, :])
        pairs = np.argwhere(distance <= tolerance)
        used = set()
        for i, j in pairs[np.argsort(distance[pairs[:, 0], pairs[:, 1]])]:
            if i not in used:            # nearest pairs first: one beat, one detection
                used.add(i)
                hit[j] = True
                errors.append(distance[i, j])
    return hit, np.asarray(errors, dtype=np.int64), len(detected) - len(errors)


def rules(found: dict):
    """Every candidate on its own, then the rule the converters use."""
    yield from ((method, found[method]) for method in METHODS)
    yield RULE, common.combine_peaks(found)


def main(records, output, workers) -> None:
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        pieces = [piece for record in pool.map(segments, records) for piece in record]
    references = [p[1] for p in pieces]      # annotated beats of every piece
    reference = np.concatenate(references)
    before = np.concatenate([p[2] for p in pieces])
    in_band = {name: (np.ones(len(before), bool) if low is None else before > low)
               & (np.ones(len(before), bool) if high is None else before <= high)
               for name, low, high in RATE_BANDS}
    wide, strict = (int(TOLERANCE_S * SAMPLING_RATE_HZ), int(STRICT_S * SAMPLING_RATE_HZ))

    results = {}
    empty = {m: np.array([], dtype=np.int64) for m in METHODS}
    for name, _ in rules(empty):
        detection = [dict(rules(found))[name] for _, _, _, found, _ in pieces]
        scored = [match(d, ref, wide) for d, ref in zip(detection, references)]
        hit = np.concatenate([s[0] for s in scored])
        errors = np.concatenate([s[1] for s in scored])
        tp, fp = int(hit.sum()), sum(s[2] for s in scored)
        detected = sum(len(d) for d in detection)
        se, pp = tp / len(reference), tp / (tp + fp)
        tp_strict = sum(int(match(d, ref, strict)[0].sum())
                        for d, ref in zip(detection, references))
        spent = (sum(p[4][name] for p in pieces) if name in METHODS else
                 sum(p[4][m] for p in pieces for m in common.PEAK_METHODS))
        results[name] = {
            "sensitivity": round(se, 4), "precision": round(pp, 4),
            "f1": round(2 * se * pp / (se + pp), 4), "tp": tp,
            "fn": len(reference) - tp, "fp": fp,
            "f1_within_50ms": round(2 * tp_strict / (len(reference) + detected), 4),
            "hits_by_rate": {band: {"beats": int(mask.sum()),
                                    "sensitivity": (round(float(hit[mask].mean()), 4)
                                                    if mask.any() else None)}
                             for band, mask in in_band.items()},
            "position_error_ms": {"median": round(float(np.median(errors)) / SAMPLING_RATE_HZ * 1000, 1),
                                  "p95": round(float(np.percentile(errors, 95)) / SAMPLING_RATE_HZ * 1000, 1)},
            "seconds": round(spent, 1),
        }
        print(f"{name:32s} Se={se:.4f}  +P={pp:.4f}  F1={results[name]['f1']:.4f}  "
              + "  ".join(f"{b}={results[name]['hits_by_rate'][b]['sensitivity']}"
                          for b, _, _ in RATE_BANDS))

    # where the errors of the device detector and of the chosen rule actually sit
    print("\nrecords with errors — FN / FP of neurokit, then of the chosen rule")
    for record in records:
        cells = []
        for rule in ("neurokit", RULE):
            fn = fp = 0
            for _, ref, _, found, _ in (p for p in pieces if p[0] == record):
                hit, _, extra = match(dict(rules(found))[rule], ref, wide)
                fn += len(ref) - int(hit.sum())
                fp += extra
            cells.append((fn, fp))
        if any(cells[0]) or any(cells[1]):
            print(f"  {record}: {cells[0][0]:>4,} / {cells[0][1]:>4,}   "
                  f"{cells[1][0]:>4,} / {cells[1][1]:>4,}")

    output.write_text(json.dumps({
        "protocol": ("MIT-BIH Arrhythmia, channel 0, cut into non-overlapping 10 s pieces "
                     "filtered on their own; greedy one-to-one matching within 150 ms "
                     "(ANSI/AAMI EC57); every annotated AAMI beat >= 150 ms from a cut"),
        "segments": len(pieces), "beats": int(len(reference)),
        "chosen_rule": {"name": RULE, "detectors": list(common.PEAK_METHODS),
                        "hole_factor": common.HOLE_FACTOR},
        "rate_bands_s": {name: [low, high] for name, low, high in RATE_BANDS},
        "detectors": results,
    }, indent=2), encoding="utf-8")
    print(f"\n{len(pieces)} pieces, {len(reference):,} beats -> {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=None, metavar="N",
                        help="score only the first N records (smoke test)")
    parser.add_argument("--output", type=Path, default=OUT,
                        help=f"where to write the JSON (default {OUT})")
    parser.add_argument("--workers", type=int, help="parallel processes (default: all cores)")
    args = parser.parse_args()
    main(sorted(MITDB_RECORDS)[:args.records], args.output, args.workers)
