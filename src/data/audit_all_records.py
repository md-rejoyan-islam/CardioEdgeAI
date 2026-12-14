"""Every window of the master, rebuilt from its raw record.

audit_master.py rebuilds a sample of records of every database (up to 40 of
their windows each). This one rebuilds all of them: every record of the eight
databases, every one of its windows, read again from the raw file and taken
through the signal path of the plan with the code of audit_master.py — which
uses none of the converters — and compared sample by sample with the window
stored in the .npz. A window that survives this was cut, at the stored R
position, from the lead the rule names, of a record resampled, band-passed and
normalised the way the common format says.

It also measures, record by record, what the procedure asks of a record:

  * rate and lead — the sampling rate read from the header is the one the
    database is known by, and the lead read is the one the rule names;
  * bounds — every window lies inside its record;
  * signal — the lead is not flat, and no single artifact squashes the beats
    (raw and filtered RMS in mV, largest z of the record, median height of
    its beats);
  * centring — the largest deflection within ±100 ms of the window centre
    lies within ±22 ms of it: the stored R positions sit on the QRS;
  * the heart rate the stored R peaks imply is physiologic.

Run after build_master.py:
    python -I src/data/audit_all_records.py [--workers 6] [--only mitdb afdb]

Prints a summary per database and lists the records that stand out; exits 1 if
a stored window differs from its rebuild, lies outside its record, or was read
at another rate or from another lead than the rule says. The per-record
measures are written to data/.cache/common/audit_all_records.json.
"""
import argparse
import json
import multiprocessing
import sys
import time
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_CACHE_DIR, MASTER_DATASET_PATH  # noqa: E402
from src.data import audit_master as audit  # noqa: E402 — the independent signal path
from src.data import common  # noqa: E402

BEFORE, AFTER = audit.BEFORE, audit.AFTER
FS_EXPECTED = {"mitdb": 360, "ptbxl": 500, "chapman": 500, "afdb": 250, "svdb": 128,
               "incartdb": 257, "cpsc2018": 500, "challenge2017": 300}
NEAR, TIGHT = 36, 8            # the QRS is looked for within ±100 ms of the window centre …
                               # … and should lie within ±22 ms of it
FLAT_MV = 0.01                 # raw RMS under which a lead counts as flat
TALL_Z = 30.0                  # largest |z| above which one artifact dominates a record
LOW_BEAT = 0.15                # median beat height below which the beats are squashed
FAST_BPM, SLOW_BPM = 180, 25   # heart rate a record's beats may imply
GAP_MAX = 1e-4                 # float32 windows rebuilt in float64 agree to far less
BATCH_ROWS, BATCH_RECORDS = 40_000, 400
LONG_BATCH = 3                 # ten-hour records rebuilt at a time
OUT = DATA_CACHE_DIR / "audit_all_records.json"


def one(item: dict) -> dict:
    """Rebuild every window of one record and measure the record. A record
    that cannot be read is reported, not fatal to the run."""
    dataset, name, r, stored = item["dataset"], item["name"], item["r"], item["stored"]
    try:
        return measure(dataset, name, r, stored)
    except Exception as exc:  # noqa: BLE001
        return {"record": f"{dataset}:{name}", "dataset": dataset, "beats": int(len(r)),
                "gap": float("inf"), "fs": 0.0, "lead": "", "signals": 0, "seconds": 0.0,
                "inside": False, "rms_raw_mv": 0.0, "rms_filtered_mv": 0.0, "tallest_z": 0.0,
                "beat_height": 0.0, "centred": 0.0, "median_offset": 0.0,
                "bpm": float("nan"), "rr_min_s": float("nan"), "rr_max_s": float("nan"),
                "error": f"{type(exc).__name__}: {exc}"}


def measure(dataset, name, r, stored) -> dict:
    signal, fs, names = audit.read_lead(dataset, name, audit._HEADERS)
    lead = ("MLII" if "MLII" in names else names[0]) if dataset == "mitdb" \
        else audit.LEAD_NAME.get(dataset, "II")
    norm, _, _, filtered = audit.rebuild(signal, fs)

    gap = 0.0
    for i in range(0, len(r), 20_000):              # long records: a slice at a time
        at = r[i:i + 20_000]
        built = np.stack([norm[x - BEFORE:x + AFTER] for x in at])
        gap = max(gap, float(np.abs(built - stored[i:i + 20_000]).max()))

    # the largest deflection around the window centre of every stored window
    segment = stored[:, BEFORE - NEAR:BEFORE + NEAR + 1].astype(np.float64)
    middle = np.median(segment, axis=1, keepdims=True)
    deflection = np.abs(segment - middle).argmax(axis=1) - NEAR
    bpm = rr_min = rr_max = float("nan")
    if len(r) >= 2:
        rr = np.diff(r) / audit.FS
        bpm = (len(r) - 1) / (r[-1] - r[0]) * 60 * audit.FS
        rr_min, rr_max = float(rr.min()), float(rr.max())
    return {
        "record": f"{dataset}:{name}", "dataset": dataset, "beats": int(len(r)),
        "gap": gap, "fs": float(fs), "lead": lead, "signals": len(names),
        "seconds": len(norm) / audit.FS,
        "inside": bool(r[0] - BEFORE >= 0 and r[-1] + AFTER <= len(norm)),
        "rms_raw_mv": float(np.sqrt(np.mean(np.square(signal)))),
        "rms_filtered_mv": float(np.sqrt(np.mean(np.square(filtered)))),
        "tallest_z": float(np.abs(stored).max()),
        "beat_height": float(np.median(np.abs(segment - middle).max(axis=1))),
        "centred": float(np.mean(np.abs(deflection) <= TIGHT)),
        "median_offset": float(np.median(deflection)),
        "bpm": bpm, "rr_min_s": rr_min, "rr_max_s": rr_max,
    }


def record_jobs(records, rows_of, r_all, stream, limit=None):
    """One job per record, in row order, each with its stored windows taken
    from the stream."""
    held, at = [], 0                              # chunks not consumed yet; global row of held[0]
    for rec in records[:limit]:
        start, stop = rows_of[rec]
        while at + sum(len(chunk) for chunk in held) < stop:
            held.append(next(stream))
        chunk = np.concatenate(held) if len(held) > 1 else held[0]
        yield {"dataset": rec.split(":", 1)[0], "name": rec.split(":", 1)[1],
               "r": r_all[start:stop], "stored": chunk[start - at:stop - at].copy()}
        while held and at + len(held[0]) <= stop:
            at += len(held.pop(0))


def run(datasets, rows_of, r_all, workers, limit=None) -> list:
    """The measures of every record of `datasets`, rebuilt in parallel."""
    stream = audit.stored_windows()
    next(stream)                                 # the (shape, dtype) of X
    order = [rec for rec in rows_of if rec.split(":", 1)[0] in datasets]     # in row order
    jobs = record_jobs(order, rows_of, r_all, stream, limit)
    results, batch, rows, done = [], [], 0, 0
    audit._HEADERS = audit.chapman_headers()     # inherited by the workers
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        for job in jobs:
            batch.append(job)
            rows += len(job["r"])
            long_run = job["dataset"] == "afdb"
            if (long_run and len(batch) >= LONG_BATCH) or (
                    not long_run and (rows >= BATCH_ROWS or len(batch) >= BATCH_RECORDS)):
                results.extend(pool.map(one, batch))
                done += len(batch)
                print(f"  {done:>6,} records", end="\r", flush=True)
                batch, rows = [], 0
        if batch:
            results.extend(pool.map(one, batch))
            done += len(batch)
    print()
    return results


def flagged(results, title, test, show=("record", "beats", "bpm"), limit=12) -> list:
    """The records of `results` for which `test` holds, printed and returned."""
    rows = [row for row in results if test(row)]
    print(f"    {title}: {len(rows)} record(s)")
    for row in rows[:limit]:
        print("      " + "  ".join(f"{key}={row[key]:.4g}" if isinstance(row[key], float)
                                  else f"{key}={row[key]}" for key in show))
    if len(rows) > limit:
        print(f"      … and {len(rows) - limit} more")
    return rows


def summarise(results: list) -> bool:
    """Print the summary of every database; False when a hard check failed."""
    ok = True
    print(f"\n  {'database':13s} {'records':>8s} {'windows':>10s} {'largest gap':>12s} "
          f"{'rate':>5s} {'lead':>12s} {'QRS ±22 ms':>10s} {'rate ok':>8s}")
    for ds in common.DATASETS:
        own = [row for row in results if row["dataset"] == ds]
        if not own:
            continue
        # MIT-BIH: MLII wherever the record has it, so only 102 and 104 may give V5
        wrong_lead = (lambda row: row["lead"] == "V5" and row["record"] not in ("mitdb:102", "mitdb:104"))
        if ds != "mitdb":
            expected = audit.LEAD_NAME.get(ds, "II")
            wrong_lead = lambda row, expected=expected: row["lead"] != expected  # noqa: E731
        bad_fs = [row for row in own if row["fs"] != FS_EXPECTED[ds]]
        bad_lead = [row for row in own if wrong_lead(row)]
        differing = [row for row in own if row["gap"] > GAP_MAX]
        unreadable = [row for row in own if "error" in row]
        outside = [row for row in own if not row["inside"]]
        leads = "/".join(f"{lead} {sum(r['lead'] == lead for r in own)}"
                         for lead in sorted({row["lead"] for row in own}))
        centred = np.array([row["centred"] for row in own])
        bpm = np.array([row["bpm"] for row in own])
        print(f"  {ds:13s} {len(own):>8,} {sum(r['beats'] for r in own):>10,} "
              f"{max(r['gap'] for r in own):>12.2e} {FS_EXPECTED[ds]:>5d} "
              f"{leads:>12s} {np.median(centred):>10.1%} "
              f"{np.mean((bpm <= FAST_BPM) & (bpm >= SLOW_BPM)):>8.1%}")
        hard = (("records that could not be read", unreadable,
                 lambda row: f"{row['record']} ({row['error'][:70]})"),
                ("read at another rate than the rule says", bad_fs,
                 lambda row: f"{row['record']} ({row['fs']:.0f} Hz)"),
                ("read from another lead than the rule names", bad_lead,
                 lambda row: f"{row['record']} ({row['lead']})"),
                ("windows that differ from their rebuild", differing,
                 lambda row: f"{row['record']} (gap {row['gap']:.2g})"),
                ("windows outside the record", outside, lambda row: row["record"]))
        for name, rows, show in hard:
            if rows:
                ok = False
                print(f"    FAIL {name}: {len(rows)} — " + ", ".join(show(row) for row in rows[:8]))
        flagged(own, "flat leads (raw RMS under 0.01 mV)",
                lambda row: row["rms_raw_mv"] < FLAT_MV, ("record", "rms_raw_mv", "beats"))
        flagged(own, "records where one artifact towers (largest |z| over 30)",
                lambda row: row["tallest_z"] > TALL_Z, ("record", "tallest_z", "beat_height"))
        flagged(own, "records whose beats are squashed (median beat height under 0.15)",
                lambda row: row["beat_height"] < LOW_BEAT, ("record", "beat_height", "tallest_z"))
        flagged(own, "poorly centred records (QRS found within ±22 ms of under 90 % of the beats)",
                lambda row: row["centred"] < 0.9, ("record", "centred", "median_offset", "beats"))
        flagged(own, "implausible heart rate (over 180 or under 25 bpm, or fewer than 2 beats)",
                lambda row: row["bpm"] != row["bpm"] or row["bpm"] > FAST_BPM or row["bpm"] < SLOW_BPM)
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--only", nargs="+", choices=common.DATASETS, default=list(common.DATASETS))
    parser.add_argument("--limit", type=int, default=None,
                        help="only the first N records of every database (smoke test)")
    args = parser.parse_args()
    t0 = time.time()

    with np.load(MASTER_DATASET_PATH, allow_pickle=False) as data:
        record, r_all = data["record"], data["r"]
        names_of = {code: str(name) for code, name in enumerate(data["record_values"])}
    starts = np.flatnonzero(np.r_[True, record[1:] != record[:-1]])
    ends = np.r_[starts[1:], len(record)]
    rows_of = {names_of[int(record[s])]: (int(s), int(e)) for s, e in zip(starts, ends)}
    print(f"master_common.npz: {len(r_all):,} windows in {len(rows_of):,} records; "
          f"rebuilding every one of: {', '.join(args.only)}", flush=True)

    results = run(args.only, rows_of, r_all, args.workers, args.limit)
    print(f"  rebuilt {len(results):,} records, {sum(row['beats'] for row in results):,} windows "
          f"in {time.time() - t0:.0f} s")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results), encoding="utf-8")
    print(f"  per-record measures written to {OUT}")
    print("\nsummary")
    ok = summarise(results)
    print("\nALL WINDOWS REBUILT — every stored window equals its rebuild, every record read "
          "at the right rate and from the right lead" if ok else "\nDIFFERENCES FOUND")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
