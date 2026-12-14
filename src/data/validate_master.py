"""Sanity checks for data/processed/master_common.npz.

Run after build_master.py:  python src/data/validate_master.py

Checks the schema, that every window is finite, that the label provenance is
self-consistent, that no patient sits in two splits, that the recordings a
database ships twice are one patient in one split, that every source record
made it in, that R peaks are plausible, and that the MIT-BIH rows reproduce
the v1 dataset (docs/RESULTS.md was measured on it). Prints the dataset x
label and dataset x split tables. Exits non-zero when a check fails.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import (DATA_CACHE_DIR, DATASET_DIRS, DATA_PROCESSED_DIR,  # noqa: E402
                        MITDB_RECORDS, SAMPLING_RATE_HZ)
from src.data import common, duplicates  # noqa: E402

V1_CLASSES = ("N", "S", "V")   # beat classes of the v1 model
RR_RANGE_S = (0.24, 2.0)      # 30 ... 250 bpm
CHUNK = 200_000
CHECKS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append(bool(ok))
    print(f"  [{"PASS" if ok else "FAIL"}] {name}" + (f" — {detail}" if detail else ""))


def table(title: str, master: dict, values: np.ndarray) -> None:
    """Rows = dataset, columns = distinct values of a short per-beat column."""
    uniq = sorted(set(values))
    print(f"\n{title}")
    print("  " + " " * 12 + "".join(f"{u[:9]:>10s}" for u in uniq) + f"{'total':>11s}")
    for ds in common.DATASETS + ("all",):
        rows = np.ones(len(values), bool) if ds == "all" else master["dataset"] == ds
        print(f"  {ds:12s}" + "".join(f"{int((values[rows] == u).sum()):>10,}"
                                      for u in uniq) + f"{int(rows.sum()):>11,}")


def main() -> None:
    master = common.load_master(mmap_x=True)
    n = len(master["y"])
    print(f"master_common.npz: {n:,} beats | X {master['X'].shape} "
          f"{master['X'].dtype} | built {common.meta(master)['created_utc']}")

    # --- schema ---------------------------------------------------------
    columns = [c for c in common.PART_FIELDS if c not in ("X", "r")]
    check("every schema column and its vocabulary is present",
          all(c in master and f"{c}_values" in master for c in columns)
          and all(k in master for k in ("X", "r", "y", "dataset", "split",
                                        "train_mask", "val_mask", "test_mask")))
    check("X is (rows, 360) float32",
          master["X"].shape == (n, common.WINDOW)
          and master["X"].dtype == np.float32)
    check("all columns have one entry per beat",
          all(len(master[k]) == n for k in columns + ["r", "y", "dataset", "split",
                                                       "train_mask", "val_mask",
                                                       "test_mask"]))

    # --- windows (one chunk at a time: the whole matrix is ~3 GB) --------
    finite, offsets = True, []
    for i in range(0, n, CHUNK):
        chunk = np.asarray(master["X"][i:i + CHUNK])
        finite &= bool(np.isfinite(chunk).all())
        offsets.append(np.abs(chunk).argmax(axis=1) - 144)
    offset = np.concatenate(offsets)
    check("every window is finite", finite)

    # --- label provenance -----------------------------------------------
    y = master["y_values"][master["y"]]
    src = master["label_src_values"][master["label_src"]]
    sym = master["beat_sym_values"][master["beat_sym"]]
    grp = master["rhythm_grp_values"][master["rhythm_grp"]]
    rhythm = master["rhythm_values"][master["rhythm"]]
    split = master["split"]
    check("y only holds N/S/V/F/Q/U", set(y) <= set("NSVFQU"))
    check("y == 'U' exactly when there is no beat-level label",
          np.array_equal(y == "U", src == "none"))
    check("expert-labelled beats keep their annotation symbol and a class",
          np.all(sym[src == "beat"] != "") and np.all(y[src == "beat"] != "U"))
    check("record-level labels are all N", np.all(y[src == "record"] == "N"))
    check("a rhythm group implies a rhythm and vice versa",
          np.array_equal(grp == "", rhythm == ""))
    check("split only holds fit/val/test", set(split) <= set(common.SPLITS))
    check("masks agree with split",
          np.array_equal(master["train_mask"], split != "test")
          and np.array_equal(master["val_mask"], split == "val")
          and np.array_equal(master["test_mask"], split == "test"))

    # --- patient-wise split ---------------------------------------------
    record = master["record_values"][master["record"]]
    patient = master["patient_id_values"][master["patient_id"]]
    overlap = common.patient_overlap(patient, split)
    for who, parts in sorted(overlap.items()):
        records = sorted(np.unique(record[patient == who]))
        print(f"    {who} is in {parts}: records {', '.join(records)} — "
              + common.KNOWN_PATIENT_OVERLAPS.get(who, "NOT DOCUMENTED"))
    check("no patient is in two splits, apart from the documented overlap of the "
          "standard DS1/DS2 split",
          set(overlap) == set(common.KNOWN_PATIENT_OVERLAPS)
          and common.meta(master)["patient_overlap"] == overlap,
          f"{len(overlap)} patient(s) in two splits")

    # --- recordings the databases ship twice: one patient, one split ---------
    names, first = np.unique(record, return_index=True)
    split_of = dict(zip(names, split[first]))
    patient_of = dict(zip(names, patient[first]))
    per_dataset, straddling, apart = {}, [], []
    for ds in common.DATASETS:
        for group in duplicates.duplicate_groups(ds):
            copies = [f"{ds}:{name}" for name in group if f"{ds}:{name}" in split_of]
            if len(copies) < 2:
                continue
            per_dataset[ds] = per_dataset.get(ds, 0) + 1
            if len({split_of[c] for c in copies}) > 1:
                straddling.append(copies)
            if len({patient_of[c] for c in copies}) > 1:
                apart.append(copies)
    check("recordings the databases ship twice are one patient in one split",
          not straddling and not apart,
          ", ".join(f"{ds} {n}" for ds, n in sorted(per_dataset.items()))
          + f"; in more than one split: {len(straddling)}; with more than one patient id: {len(apart)}"
          + "".join(f" ({' ~ '.join(c)})" for c in (straddling + apart)[:3]))

    # --- every source record made it in ----------------------------------
    expected = {
        "mitdb": len(MITDB_RECORDS),
        "ptbxl": len(list((DATASET_DIRS["ptbxl"] / "records500").glob("*/*.hea"))),
        "chapman": len(list((DATASET_DIRS["chapman"] / "WFDBRecords").glob("*/*/*.hea"))),
        "afdb": len(list(DATASET_DIRS["afdb"].glob("*.dat"))),
        # the SVDB folder also holds "*.hea-" files of the database itself; they are no records
        "svdb": len(list(DATASET_DIRS["svdb"].glob("*.hea"))),
        "incartdb": len(list(DATASET_DIRS["incartdb"].glob("I*.hea"))),
        "cpsc2018": len(list((DATASET_DIRS["cpsc2018"] / "Training_WFDB").glob("*.hea"))),
        "challenge2017": len(list((DATASET_DIRS["challenge2017"] / "training2017").glob("*.hea"))),
    }
    got = {ds: len(np.unique(record[master["dataset"] == ds]))
           for ds in common.DATASETS}

    def without_beats(dataset: str) -> int:
        """Records the converter reported as having no complete beat window."""
        log = DATA_CACHE_DIR / dataset / "failures.jsonl"
        if not log.exists():
            return 0
        return sum(1 for line in log.read_text(encoding="utf-8").splitlines()
                   if "record_error" in line)

    check("every source record is represented, or reported as having no complete beat",
          all(got[ds] + without_beats(ds) == expected[ds] for ds in common.DATASETS),
          ", ".join(f"{ds} {got[ds]:,}/{expected[ds]:,}"
                    + (f" (+{without_beats(ds)} without a complete beat)" if without_beats(ds) else "")
                    for ds in common.DATASETS))

    # --- where the R peaks come from ------------------------------------
    peak_src = master["peak_src_values"][master["peak_src"]]
    source = {"mitdb": "annot", "svdb": "annot", "incartdb": "annot", "afdb": "auto",
              "ptbxl": "detected", "chapman": "detected", "cpsc2018": "detected",
              "challenge2017": "detected"}
    check("every dataset draws its R peaks from one known source",
          all(set(peak_src[master["dataset"] == ds]) == {src} for ds, src in source.items()),
          "; ".join(f"{ds} {src}" for ds, src in source.items()))
    for ds in ("ptbxl", "chapman", "cpsc2018", "challenge2017"):
        print(f"    {ds}: {common.meta(master)['r_peaks'][ds]}")

    # the quality measure of every Challenge 2017 record (share of the leader's
    # peaks the check detector confirmed) is in the meta, and only there
    quality = common.meta(master)["record_quality"]
    challenge = np.unique(record[master["dataset"] == "challenge2017"])
    values = np.array([quality.get(str(rec), np.nan) for rec in challenge])
    check("every Challenge 2017 record carries one quality measure between 0 and 1 in the meta",
          bool(len(challenge)) and np.isfinite(values).all() and values.min() >= 0
          and values.max() <= 1 and len(quality) - 1 == len(challenge),
          f"{len(challenge):,} records; median {np.median(values):.3f}, "
          f"below 0.9 in {np.mean(values < 0.9):.1%}, below 0.5 in {np.mean(values < 0.5):.1%}")

    # --- R peaks ----------------------------------------------------------
    r = master["r"]
    same_record = record[1:] == record[:-1]
    rr = np.diff(r)[same_record] / SAMPLING_RATE_HZ
    check("R peaks increase inside every record and sit inside their window",
          int(r.min()) >= 144 and np.all(np.diff(r)[same_record] > 0),
          f"smallest R index {int(r.min())}")
    plausible = np.mean((rr >= RR_RANGE_S[0]) & (rr <= RR_RANGE_S[1]))
    check("RR intervals are physiologic", plausible > 0.97,
          f"{plausible:.2%} within {RR_RANGE_S[0]}-{RR_RANGE_S[1]} s")

    # --- MIT-BIH reproduces the v1 dataset --------------------------------
    # in every record but 114, whose lead differs on purpose: v1 took its first
    # channel (V5), the common format takes MLII (see convert_mitdb.py)
    v1 = np.load(DATA_PROCESSED_DIR / "mitbih_nsv.npz", allow_pickle=True)
    mine = (master["dataset"] == "mitdb") & np.isin(y, V1_CLASSES)
    same_n = int(mine.sum()) == len(v1["y"])
    same_lead = mine & (record != "mitdb:114")
    same_x = (same_n and np.allclose(np.asarray(master["X"][same_lead]),
                                     v1["X"][same_lead[mine]], atol=1e-6))
    same_y = same_n and np.array_equal(y[mine], v1["y"])
    same_r = same_n and np.array_equal(r[mine], v1["r"])
    same_split = same_n and np.array_equal(master["test_mask"][mine],
                                           v1["test_mask"])
    check("MIT-BIH N/S/V rows reproduce the v1 dataset (labels, R peaks, DS1/DS2 "
          "split everywhere; windows in every record but 114, whose lead is "
          "MLII here and was V5 in v1)",
          same_n and same_x and same_y and same_r and same_split,
          f"{int(mine.sum()):,} rows vs {len(v1['y']):,} in mitbih_nsv.npz")

    # --- record-level labels only on a normal-looking rhythm ---------------
    # the rate of a record needs its duration: as stored in the meta, or 10 s
    # for the databases whose every record is 10 s long. Where neither is
    # known, the shortest record that could hold these beats is taken — a
    # lower bound on the rate, so the test can only pass too easily there;
    # audit_master.py evaluates the rule on the raw signal of every record.
    stored_seconds = common.meta(master)["record_seconds"]
    short = {"ptbxl": 10.0, "chapman": 10.0}
    normal_rhythm, bounded = True, 0
    for rec in np.unique(record[src == "record"]):
        beats = r[record == rec]
        intervals = np.diff(beats) / SAMPLING_RATE_HZ
        length = stored_seconds.get(str(rec), short.get(str(rec).split(":")[0]))
        if length is None:
            length = (beats[-1] - beats[0] + common.WINDOW) / SAMPLING_RATE_HZ
            bounded += 1
        if len(intervals):
            normal_rhythm &= (intervals.min() >= common.NORMAL_RR_S[0]
                              and intervals.max() <= common.NORMAL_RR_S[1]
                              and len(intervals) + 1 < (common.NORMAL_MAX_BPM / 60) * length)
    check("every record labelled N as a whole has intervals inside "
          f"{common.NORMAL_RR_S[0]}-{common.NORMAL_RR_S[1]} s and stays below "
          f"{common.NORMAL_MAX_BPM} bpm", bool(normal_rhythm),
          f"{len(np.unique(record[src == 'record'])):,} confirmed-normal records"
          + (f"; rate only bounded from below in {bounded}" if bounded else ""))

    # --- report -----------------------------------------------------------
    table("Beats per dataset and beat class", master, y)
    table("Beats per dataset and split", master, split)
    table("Beats per dataset and rhythm group", master, grp)
    table("Beats per dataset and label source", master, src)

    print("\nPatients per dataset and split")
    print(f"  {'dataset':12s}" + "".join(f"{s:>10s}" for s in common.SPLITS))
    for ds in common.DATASETS:
        rows = master["dataset"] == ds
        print(f"  {ds:12s}" + "".join(
            f"{len(np.unique(patient[rows & (split == s)])):>10,}"
            for s in common.SPLITS))

    print("\nR-peak centring (largest deflection of the window) and RR intervals")
    print(f"  {'dataset':12s} {'within ±2':>10s} {'within ±15':>11s} "
          f"{'RR p1 s':>9s} {'RR median':>9s} {'RR p99 s':>9s} {'RR < 0.3 s':>11s}")
    # RR interval j joins rows j and j+1, so it belongs to the dataset of row j
    pair_dataset = master["dataset"][:-1][same_record]
    for ds in common.DATASETS:
        rows = master["dataset"] == ds
        rr_ds = rr[pair_dataset == ds]
        q = np.percentile(rr_ds, [1, 50, 99])
        print(f"  {ds:12s} {np.mean(np.abs(offset[rows]) <= 2):>10.1%} "
              f"{np.mean(np.abs(offset[rows]) <= 15):>11.1%} "
              f"{q[0]:>9.3f} {q[1]:>9.3f} {q[2]:>9.3f} {np.mean(rr_ds < 0.3):>11.2%}")

    failed = CHECKS.count(False)
    print("\n" + ("ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
