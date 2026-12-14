"""Assemble every converted database into data/processed/master_common.npz.

Reads the parts written by src/data/convert_*.py into
data/.cache/common/<dataset>/ and writes ONE file holding every heartbeat in
the schema of src/data/common.py. Text columns are stored as int32 codes plus
a sorted vocabulary array named <column>_values, so the label columns of two
million beats take kilobytes instead of gigabytes:

    rhythm = master["rhythm_values"][master["rhythm"]]
    subset = common.select(master, datasets=("mitdb",), classes=("N", "S", "V"))

Split — patient-wise, no patient is ever in two splits:
    mitdb    exactly the v1 masks of src/data/preprocess.py: DS1 -> fit, except
             the early-stopping records -> val; everything outside DS1 -> test.
             That includes the four records that belong to neither DS1 nor DS2
             (102, 104, 107, 217), so DS2 numbers stay comparable with v1
    ptbxl    the database's recommended strat_fold: 1-7 fit, 8 val, 9-10 test
    chapman  no official split: stratified by rhythm (by diagnosis where the
             record has none), 70 / 10 / 20 %
    afdb     no official split: stratified by the rhythm groups a record
             contains, 70 / 10 / 20 %
    svdb     no patient ids and no split: stratified by the beat classes a
             record holds (S-only records are rare and must not all land in
             one split), 70 / 10 / 20 %
    incartdb the 32 patients of the header comment 'patient N': the draw is
             made per patient, by the beat classes of the patient's records,
             and every record follows its patient
    cpsc2018 one patient per record: stratified like Chapman
    challenge2017  one patient per record: stratified by the reference label
             (N / A / O / ~)

Three of the databases ship some recordings twice under two record names
with byte-identical signal files (src/data/duplicates.py: Chapman 87
recordings, CPSC 2018 250, Challenge 2017 2). The copies of one recording
are one patient: they share the patient id of the first copy, and every copy
takes the split of the first, so a beat is never in the training set and in
the test set at once. No other split changes, and nothing is dropped.

The windows pass through a memory-mapped buffer, so the build never holds
them all in RAM. The buffer, data/.cache/common/master_X.npy, is kept after
the build: with it, common.load_master(mmap_x=True) reads the master without
loading several GB into memory. Every other file in the cache is deletable.

Where the R peaks come from (column peak_src): expert annotations in mitdb,
svdb and incartdb; the database's own automated markers in afdb; and on the
signal in ptbxl, chapman, cpsc2018 and challenge2017 with the rule of
common.combine_peaks, chosen against the expert MIT-BIH annotations on
10-second pieces (src/evaluation/peak_detector_eval.py).

Two things a part may carry besides the beat columns are written to the meta:
`seconds`, the duration of each record of a database whose records are not
all of one length (record_seconds), and `quality`, the share of the leader's
peaks the check detector confirmed on a record (record_quality).

Usage: python src/data/build_master.py
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import (DATA_CACHE_DIR, DATASET_DIRS, FILTER_HIGH_HZ,  # noqa: E402
                        FILTER_LOW_HZ, FILTER_ORDER, MASTER_DATASET_PATH,
                        MITDB_DS1, MITDB_VAL_RECORDS, REPO_ROOT, SAMPLING_RATE_HZ,
                        SEED)
from src.data import common, duplicates  # noqa: E402
from src.data.preprocess import AFTER, BEFORE, SYMBOL_TO_GROUP  # noqa: E402

TEXT_COLUMNS = tuple(c for c in common.PART_FIELDS if c not in ("X", "r"))
SHARE = (0.7, 0.1, 0.2)       # fit / val / test where a database has no split

SCHEMA = {
    "X": f"({common.WINDOW},) float32 — band-passed, z-scored beat window; "
         f"R peak at sample {BEFORE}",
    "r": "int64 — R-peak sample index inside the 360 Hz record",
    "y": "N / S / V / F / Q AAMI beat class; U = no trustworthy beat label",
    "dataset": " / ".join(common.DATASETS),
    "split": "fit / val / test (patient-wise)",
    "train_mask": "split != 'test' (val_mask lies inside it, for early stopping)",
    "val_mask": "split == 'val'",
    "test_mask": "split == 'test'",
    "classes": "the beat classes present with a beat-level label",
    "peak_src": "annot = expert annotation; auto = the database's automated beat "
                "markers; detected = found on the signal (meta['r_peaks'])",
    "_coded_text": "every other column holds int32 codes into the sorted array "
                   "<column>_values:  values = master[col + '_values'][master[col]]",
}


def encode(values: list):
    """Replace a text column by int32 codes and its sorted vocabulary."""
    vocabulary, codes = np.unique(np.concatenate(values), return_inverse=True)
    return codes.astype(np.int32), vocabulary


def merge_coded(per_dataset: dict):
    """One vocabulary for a text column over all datasets, codes remapped."""
    vocabulary = np.unique(np.concatenate([v for _, v in per_dataset.values()]))
    lookups = {ds: np.searchsorted(vocabulary, v) for ds, (_, v) in per_dataset.items()}
    codes = np.concatenate([lookups[ds][c] for ds, (c, _) in per_dataset.items()])
    return codes.astype(np.int32), vocabulary


def counts(values) -> dict:
    """{value: count} with plain-Python keys, largest first."""
    uniq, n = np.unique(values, return_counts=True)
    return {str(k): int(v) for k, v in sorted(zip(uniq, n), key=lambda kv: -kv[1])}


def first_per_record(values: np.ndarray, record: np.ndarray) -> dict:
    """{record: value} of a column that holds one value for every beat of a
    record, read at the record's first beat."""
    return {str(rec): float(values[i]) for rec, i in zip(*np.unique(record, return_index=True))}


def stratified(strata: np.ndarray) -> np.ndarray:
    """Deterministic fit / val / test labels, one per record, keeping the
    overall proportions inside every stratum."""
    rng = np.random.default_rng(SEED)
    out = np.empty(len(strata), dtype="<U4")
    for stratum in np.unique(strata):
        idx = np.flatnonzero(strata == stratum)
        rng.shuffle(idx)
        n_fit = int(round(SHARE[0] * len(idx)))
        n_val = int(round(SHARE[1] * len(idx)))
        out[idx[:n_fit]] = "fit"
        out[idx[n_fit:n_fit + n_val]] = "val"
        out[idx[n_fit + n_val:]] = "test"
    return out


def class_sets(record: np.ndarray, classes, n_records: int) -> np.ndarray:
    """'N,S,V' — the beat classes each record holds, one string per record."""
    codes, names = classes
    pairs = np.unique(np.stack([record, codes]), axis=1)
    found = {}
    for rec, cls in pairs.T:
        found.setdefault(int(rec), set()).add(str(names[cls]))
    return np.array([",".join(sorted(found.get(i, set()))) for i in range(n_records)])


def per_patient(patients: np.ndarray, strata: np.ndarray) -> np.ndarray:
    """fit / val / test per record, drawn once per patient. A patient's stratum
    is the union of its records' strata; every record follows its patient, so
    no patient is ever in two splits. `patients` and `strata` hold one entry
    per record, in the same order."""
    union = {}
    for patient, stratum in zip(patients, strata):
        union.setdefault(int(patient), set()).update(filter(None, stratum.split(",")))
    order = sorted(union)
    drawn = dict(zip(order, stratified(np.array([",".join(sorted(union[p])) for p in order]))))
    return np.array([drawn[int(p)] for p in patients])


def record_splits(dataset: str, record: np.ndarray, vocabulary: np.ndarray,
                  columns: dict, followed: list = None) -> np.ndarray:
    """fit / val / test for each record of a dataset (see module docstring).
    `followed`, when given, receives the records that were moved so that the
    copies of a repeated recording share one split."""
    first = np.unique(record, return_index=True)[1]        # first row of every record
    if dataset == "mitdb":       # the v1 masks: train = DS1, test = everything else
        name = np.char.replace(vocabulary, "mitdb:", "")
        return np.where(np.isin(name, MITDB_DS1),
                        np.where(np.isin(name, MITDB_VAL_RECORDS), "val", "fit"), "test")
    if dataset == "ptbxl":       # the database's own folds; it ships no recording twice
        table = pd.read_csv(DATASET_DIRS["ptbxl"] / "ptbxl_database.csv",
                            index_col="ecg_id", usecols=["ecg_id", "strat_fold"])
        fold = {int(i): int(f) for i, f in zip(table.index, table["strat_fold"])}
        return np.array([("fit", "val")[f >= 8] if f <= 8 else "test"
                         for f in (fold[int(r.split(":")[1])] for r in vocabulary)])
    out = own_rule(dataset, record, vocabulary, columns, first)
    out, moved = duplicates.follow(out, vocabulary, dataset, duplicates.duplicate_groups(dataset))
    if followed is not None:
        followed.extend(moved)
    return out


def own_rule(dataset: str, record: np.ndarray, vocabulary: np.ndarray,
             columns: dict, first: np.ndarray) -> np.ndarray:
    """The split rule of a database that has no official split, record by
    record, before the copies of a repeated recording are put together."""
    if dataset in ("chapman", "cpsc2018"):   # one patient per record: by rhythm, else by diagnosis
        rhythm_codes, rhythm_names = columns["rhythm"]
        dx_codes, dx_names = columns["dx"]
        rhythm = rhythm_names[rhythm_codes[first]]
        return stratified(np.where(rhythm != "", rhythm, "dx " + dx_names[dx_codes[first]]))
    if dataset == "afdb":        # one patient per record: stratify by rhythm groups
        group_codes, group_names = columns["rhythm_grp"]
        pairs = np.unique(np.stack([record, group_codes]), axis=1)
        groups = {}
        for rec, group in pairs.T:
            groups.setdefault(int(rec), []).append(group_names[group])
        return stratified(np.array([",".join(sorted(groups.get(i, [])))
                                    for i in range(len(vocabulary))]))
    if dataset == "svdb":        # no patient ids: one record is one patient
        return stratified(class_sets(record, columns["y"], len(vocabulary)))
    if dataset == "incartdb":    # the draw is made per patient
        return per_patient(columns["patient_id"][0][first],
                           class_sets(record, columns["y"], len(vocabulary)))
    if dataset == "challenge2017":         # one patient per record: by reference label
        dx_codes, dx_names = columns["dx"]
        return stratified(dx_names[dx_codes[first]])
    raise ValueError(f"unknown dataset {dataset!r}")


def repeated_recordings(dataset: str, columns: dict, groups: list, copies: dict,
                        shared: int, moved: list) -> dict:
    """What the meta says of the recordings a database ships twice: how many,
    which records follow another one, and where the copies of one recording
    carry different diagnoses (the database contradicts itself there)."""
    if not groups:
        return {}
    codes, names = columns["dx"]
    record_codes, record_names = columns["record"]
    first = np.unique(record_codes, return_index=True)[1]
    diagnosis = dict(zip(record_names[record_codes[first]], names[codes[first]]))
    disagreed = [group for group in groups
                 if len({diagnosis[f"{dataset}:{name}"] for name in group}) > 1]
    return {"groups": len(groups), "records": int(sum(map(len, groups))),
            "copies": len(copies), "patients_shared": int(shared),
            "records_moved_to_the_split_of_the_first_copy": len(moved),
            "moved": moved, "different_diagnoses": disagreed}


def _text(value) -> str:
    """A CSV cell as text ('' when empty)."""
    return "" if pd.isna(value) else str(value).strip()


def legends() -> dict:
    """Code tables of the sources, read from the databases' own CSV files."""
    statements = pd.read_csv(DATASET_DIRS["ptbxl"] / "scp_statements.csv", index_col=0)
    conditions = pd.read_csv(DATASET_DIRS["chapman"] / "ConditionNames_SNOMED-CT.csv",
                             encoding="utf-8-sig")
    return {
        "mitdb_beat_symbol_to_aami_class": dict(SYMBOL_TO_GROUP),
        "ptbxl_statement": {
            str(code): {"description": _text(row["description"]),
                        "diagnostic_class": _text(row["diagnostic_class"])}
            for code, row in statements.iterrows()},
        "chapman_snomed_ct": {str(code): {"acronym": str(acr), "name": str(name)}
                              for acr, name, code in zip(
                                  conditions["Acronym Name"], conditions["Full Name"],
                                  conditions["Snomed_CT"])},
        # CPSC 2018 codes its diagnoses with the same SNOMED-CT table as
        # Chapman above (one of its codes, 164884008, is not in that table)
        "challenge2017_reference": {"N": "normal rhythm", "A": "atrial fibrillation",
                                    "O": "other rhythm", "~": "noisy recording"},
    }


def git_head() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def build() -> dict:
    paths = {ds: sorted((DATA_CACHE_DIR / ds).glob("*.npz")) for ds in common.DATASETS}
    missing = [ds for ds, files in paths.items() if not files]
    if missing:
        raise SystemExit(f"no converted parts for: {', '.join(missing)} "
                         f"— run src/data/convert_<dataset>.py first")
    sizes = {}
    for ds, files in paths.items():
        sizes[ds] = []
        for path in files:
            with np.load(path, allow_pickle=False) as data:
                sizes[ds].append(int(len(data["y"])))
    total = sum(sum(n) for n in sizes.values())
    print(f"assembling {total:,} beats from {sum(map(len, paths.values()))} parts", flush=True)

    DATA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    buffer = DATA_CACHE_DIR / "master_X.npy"
    windows = np.lib.format.open_memmap(buffer, mode="w+", dtype=np.float32,
                                        shape=(total, common.WINDOW))

    row, text, r_values, dataset_col, split_col, amp_mv = 0, {}, [], [], [], {}
    seconds, quality = {}, {}
    width = max(len(ds) for ds in common.DATASETS)
    for ds in common.DATASETS:
        start = row
        texts = {c: [] for c in TEXT_COLUMNS}
        for path, n in zip(paths[ds], sizes[ds]):
            part = common.load_part(path)
            if not np.isfinite(part["X"]).all():
                raise SystemExit(f"non-finite window in {path}")
            windows[row:row + n] = part["X"]
            r_values.append(part.pop("r"))
            for column, store in (("amp_mv", amp_mv), ("seconds", seconds), ("quality", quality)):
                if column in part:                # one value per record, kept in the meta
                    store.update(first_per_record(part.pop(column), part["record"]))
            for c in TEXT_COLUMNS:
                texts[c].append(part.pop(c))
            row += n
        groups = duplicates.duplicate_groups(ds)      # recordings the database ships twice
        copies = duplicates.first_copies(groups)
        shared = 0
        if copies:                # the copies of one recording are one patient
            record_text, patient_text, shared = duplicates.share_patient_ids(
                texts["record"], texts["patient_id"], ds, copies)
            texts["record"], texts["patient_id"] = [record_text], [patient_text]
        columns = {c: encode(texts.pop(c)) for c in TEXT_COLUMNS}
        moved = []
        per_record = record_splits(ds, *columns["record"], columns, moved)
        split_col.append(per_record[columns["record"][0]])
        dataset_col.append(np.full(row - start, ds, dtype=f"<U{width}"))

        records = len(columns["record"][1])
        info = {"rows": int(row - start), "records": int(records),
                "patients": int(len(columns["patient_id"][1])), "parts": len(paths[ds])}
        print(f"  {ds:12s} {info['rows']:>9,} beats | {info['records']:>6,} records | "
              f"{info['patients']:>6,} patients | split "
              f"{counts(split_col[-1])}", flush=True)
        for c, (codes, vocabulary) in columns.items():
            if c != "r":
                text.setdefault(c, {})[ds] = (codes, vocabulary)
                if c in ("y", "label_src", "peak_src", "rhythm_grp"):
                    info[c] = counts(vocabulary[codes])
        info["split_patients"] = {
            s: int(len(np.unique(columns["patient_id"][0][split_col[-1] == s])))
            for s in common.SPLITS}
        info["repeated_recordings"] = repeated_recordings(ds, columns, groups, copies, shared, moved)
        text.setdefault("_info", {})[ds] = info

    split = np.concatenate(split_col)
    out = {"X": windows, "r": np.concatenate(r_values),
           "dataset": np.concatenate(dataset_col), "split": split,
           "train_mask": split != "test", "val_mask": split == "val",
           "test_mask": split == "test"}
    for c in TEXT_COLUMNS:
        out[c], out[f"{c}_values"] = merge_coded(text[c])
    y = out["y_values"][out["y"]]
    out["classes"] = np.unique(y[y != common.UNLABELLED])
    overlap = common.patient_overlap(out["patient_id_values"][out["patient_id"]], split)

    out["meta"] = np.array(json.dumps({
        "name": "CardioEdgeAI common beat-level dataset",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "code_version": git_head(),
        "rows": int(total),
        "schema": SCHEMA,
        "signal": {"sampling_rate_hz": SAMPLING_RATE_HZ,
                   "window": f"{BEFORE} samples before / {AFTER} after the R peak",
                   "filter": f"{FILTER_ORDER}-band-pass Butterworth zero-phase"
                             f" {FILTER_LOW_HZ}-{FILTER_HIGH_HZ} Hz",
                   "normalisation": "per-record z-score of the filtered signal",
                   "leads": common.LEADS},
        "record_level_labels": common.RECORD_LABEL_RULE,
        "r_peaks": {"mitdb": "expert beat annotations (.atr)",
                    "svdb": "expert beat annotations (.atr)",
                    "incartdb": "expert beat annotations (.atr)",
                    "afdb": "automated beat markers of the database "
                            "(.qrs; .qrsc where provided) — not labels",
                    "ptbxl": common.PEAK_RULE, "chapman": common.PEAK_RULE,
                    "cpsc2018": common.PEAK_RULE, "challenge2017": common.PEAK_RULE},
        "datasets": text["_info"],
        "patient_overlap": overlap,
        "known_patient_overlaps": common.KNOWN_PATIENT_OVERLAPS,
        "afdb_record_amplitude_mv": amp_mv,
        "record_seconds": {
            "what": "duration in seconds of every record of the databases whose "
                    "records are not all of one length",
            **seconds},
        "record_quality": {
            "what": "challenge2017 — share of the leader's peaks that the check "
                    "detector confirmed on the record (common.confirmation)",
            **quality},
        "rhythm_groups": common.RHYTHM_GROUPS,
        "legends": legends(),
    }, ensure_ascii=False))

    partial = MASTER_DATASET_PATH.with_name(MASTER_DATASET_PATH.name + ".part")
    with open(partial, "wb") as fh:
        np.savez_compressed(fh, **out)
    partial.replace(MASTER_DATASET_PATH)
    mb = MASTER_DATASET_PATH.stat().st_size / 1024 ** 2
    print(f"wrote {MASTER_DATASET_PATH} ({mb:,.0f} MB); "
          f"overall split {counts(split)}")
    return text["_info"]


if __name__ == "__main__":
    build()
