#!/usr/bin/env python3
"""Recover & summarize offline microSD ECG sessions created by `sd_logger.h`.

Converts `session_XXXX_ecg.csv` into a clean 2-column `(time_s, raw_mv)` CSV ready
to drag-and-drop straight into CardioEdgeAI's live website analyzer, and prints
a session integrity summary (duration, measured Fs, lead-off gaps, beat counts).

Usage:
    py -3.14 tools/recover_sd_session.py path/to/session_0001_ecg.csv
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def recover(ecg_csv: Path, out_dir: Path | None = None) -> dict:
    if not ecg_csv.is_file():
        raise FileNotFoundError(f"Not found: {ecg_csv}")
    beats_csv = ecg_csv.with_name(ecg_csv.name.replace("_ecg.csv", "_beats.csv"))
    out_dir = out_dir or ecg_csv.parent
    out_csv = out_dir / ecg_csv.name.replace("_ecg.csv", "_upload_ready.csv")

    t_vals: list[float] = []
    lead_off_rows = 0
    rows_written = 0
    with ecg_csv.open("r", encoding="utf-8-sig", errors="replace") as fin, out_csv.open(
        "w", encoding="utf-8", newline=""
    ) as fout:
        reader = csv.DictReader(fin)
        writer = csv.writer(fout)
        writer.writerow(["time_s", "mv"])
        for row in reader:
            try:
                t_s = float(row["t_ms"]) * 0.001
                mv = float(row["raw_mv"]) * 0.001
                lo = int(row.get("lead_off", "0"))
            except (KeyError, ValueError):
                continue
            t_vals.append(t_s)
            if lo:
                lead_off_rows += 1
            writer.writerow([f"{t_s:.5f}", f"{mv:.5f}"])
            rows_written += 1

    dur_s = (t_vals[-1] - t_vals[0]) if len(t_vals) >= 2 else 0.0
    est_fs = ((len(t_vals) - 1) / dur_s) if dur_s > 0 else 0.0
    beat_counts: dict[str, int] = {}
    if beats_csv.is_file():
        with beats_csv.open("r", encoding="utf-8-sig", errors="replace") as fb:
            beat_counts = dict(Counter(r.get("beat_cls", "?") for r in csv.DictReader(fb)))

    return {
        "source_ecg": str(ecg_csv),
        "upload_ready_csv": str(out_csv),
        "samples": rows_written,
        "duration_s": round(dur_s, 2),
        "estimated_fs_hz": round(est_fs, 2),
        "lead_off_samples": lead_off_rows,
        "beat_counts": beat_counts,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ecg_csv", type=Path, help="Path to session_XXXX_ecg.csv from microSD")
    p.add_argument("--out-dir", type=Path, default=None)
    args = p.parse_args()
    summary = recover(args.ecg_csv, args.out_dir)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
