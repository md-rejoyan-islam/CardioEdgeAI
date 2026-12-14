"""Recordings a database ships more than once.

Chapman, CPSC 2018 and Challenge 2017 each carry some recordings twice: two
record names, one signal — the signal files are identical byte for byte, and
for Chapman the publisher's own SHA256SUMS.txt lists one hash under both
names. Split record by record, the two copies of such a recording land in
two splits, and a beat of the test set is then also a beat of the training
set. build_master.py therefore treats the copies of one recording as one
patient: they share a patient id, and every copy takes the split of the
first. Nothing is dropped.

The copies are found on the raw files, by the checksum of the signal file:
the publisher's SHA256SUMS.txt where the database has one, otherwise an md5
of every signal file. The result is kept in data/.cache/common/duplicates.json,
so that a build does not need the raw files. A new database should be run
through this before it is mixed in (COMMON_FORMAT.md, section 7.2).

Usage:
    python -I src/data/duplicates.py                 # every database; with the
                                                      # master's splits when it exists
    python -I src/data/duplicates.py --only chapman
    python -I src/data/duplicates.py --verify        # also hash the files the
                                                      # publisher lists and compare
"""
import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_CACHE_DIR, DATASET_DIRS, MASTER_DATASET_PATH  # noqa: E402

# Where the signal files of a database lie under its data/raw folder
SIGNAL_FILES = {
    "mitdb": ("", "*.dat"),
    "ptbxl": ("records500", "*/*_hr.dat"),
    "chapman": ("WFDBRecords", "*/*/*.mat"),
    "afdb": ("", "*.dat"),
    "svdb": ("", "*.dat"),
    "incartdb": ("", "*.dat"),
    "cpsc2018": ("Training_WFDB", "*.mat"),
    "challenge2017": ("training2017", "*.mat"),
}
SHA_LIST = "SHA256SUMS.txt"       # the publisher's list, where there is one
CACHE = DATA_CACHE_DIR / "duplicates.json"


def record_name(dataset: str, path: Path) -> str:
    """The record a signal file belongs to, as the master names it."""
    stem = path.stem
    return stem[:-3] if dataset == "ptbxl" else stem       # 00001_hr -> 00001


def signal_files(dataset: str) -> list:
    """The signal files of a database, in record order."""
    folder, pattern = SIGNAL_FILES[dataset]
    return sorted((DATASET_DIRS[dataset] / folder).glob(pattern))


def listed_checksums(dataset: str) -> dict:
    """{record: sha256} as the publisher's SHA256SUMS.txt gives it — empty
    when the database has no list, or when a listed file is missing."""
    folder, pattern = SIGNAL_FILES[dataset]
    root = DATASET_DIRS[dataset]
    if not (root / SHA_LIST).exists():
        return {}
    listed = {}
    for line in (root / SHA_LIST).read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition(" ")
        path = root / name.strip().lstrip("*")
        if path.match(f"{folder}/{pattern}" if folder else pattern):
            listed[record_name(dataset, path)] = digest.lower()
    return listed


def file_checksum(path: Path, algorithm: str = "md5") -> str:
    digest = hashlib.new(algorithm)
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def checksum_groups(dataset: str) -> list:
    """[[record, record, ...], ...] — every group of records of the database
    whose signal files are identical, read from the files now."""
    files = signal_files(dataset)
    if not files:
        return []
    listed = listed_checksums(dataset)
    if len(listed) != len(files):      # no list, or it does not cover the files
        listed = {record_name(dataset, path): file_checksum(path) for path in files}
    by_checksum = collections.defaultdict(list)
    for path in files:
        by_checksum[listed[record_name(dataset, path)]].append(record_name(dataset, path))
    return sorted(sorted(names) for names in by_checksum.values() if len(names) > 1)


def duplicate_groups(dataset: str, refresh: bool = False) -> list:
    """checksum_groups(dataset), kept in data/.cache/common/duplicates.json
    from build to build. Without the raw files the kept result is used as it
    is; with them it is read again when the number of signal files changed."""
    kept = {}
    if CACHE.exists():
        kept = json.loads(CACHE.read_text(encoding="utf-8"))
    present = len(signal_files(dataset))
    entry = kept.get(dataset)
    if refresh or entry is None or (present and present != entry["files"]):
        entry = {"files": present, "groups": checksum_groups(dataset) if present else []}
        kept[dataset] = entry
        if present:
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    return [list(group) for group in entry["groups"]]


def first_copies(groups: list) -> dict:
    """{record: record} — every copy of a repeated recording, and the first
    record of its group, which it follows."""
    return {name: group[0] for group in groups for name in group[1:]}


def share_patient_ids(record: list, patient: list, dataset: str, copies: dict) -> int:
    """Give every copy of a repeated recording the patient id of the first
    copy. `record` and `patient` hold the two text columns of one database,
    part by part; returns them as two arrays and the number of rows changed."""
    record, patient = np.concatenate(record), np.concatenate(patient)
    first_rows = np.unique(record, return_index=True)[1]
    patient_of = dict(zip(record[first_rows], patient[first_rows]))
    changed = 0
    for name, lead in copies.items():
        rows = record == f"{dataset}:{name}"
        changed += int(rows.sum())
        patient[rows] = patient_of[f"{dataset}:{lead}"]
    return record, patient, changed


def follow(splits: np.ndarray, vocabulary: np.ndarray, dataset: str, groups: list):
    """`splits` (one per record of `vocabulary`) with every copy of a repeated
    recording moved to the split of the first copy. Returns the new splits and
    the records that moved."""
    splits = np.array(splits, copy=True)
    moved = []
    for group in groups:
        names = [f"{dataset}:{name}" for name in group]
        at = [int(i) for i, name in zip(np.searchsorted(vocabulary, names), names)
              if i < len(vocabulary) and str(vocabulary[i]) == name]
        if len(at) < 2:               # a copy that is not among the records
            continue
        lead = splits[at[0]]
        moved.extend(str(vocabulary[i]) for i in at[1:] if splits[i] != lead)
        splits[at] = lead
    return splits, moved


def verify(dataset: str) -> tuple:
    """(records the publisher's SHA256SUMS.txt lists, records whose signal
    file is not what it lists — an incomplete or a damaged download)."""
    listed = listed_checksums(dataset)
    wrong = [record_name(dataset, path) for path in signal_files(dataset)
             if record_name(dataset, path) in listed
             and file_checksum(path, "sha256") != listed[record_name(dataset, path)]]
    return len(listed), wrong


def report(only: list) -> None:
    """What every database repeats, and where the copies sit in the master."""
    master = None
    if MASTER_DATASET_PATH.exists():
        with np.load(MASTER_DATASET_PATH, allow_pickle=False) as data:
            record, split, patient = data["record"], data["split"], data["patient_id"]
            names = data["record_values"]
            patient_names = data["patient_id_values"]
        first = np.unique(record, return_index=True)[1]
        master = {str(names[record[i]]): (str(split[i]), str(patient_names[patient[i]]))
                  for i in first}
    for dataset in only:
        files = signal_files(dataset)
        groups = duplicate_groups(dataset, refresh=True)
        members = sum(map(len, groups))
        line = (f"{dataset:13s} {len(files):>6,} signal files; "
                f"{len(groups):,} recording(s) shipped more than once, {members:,} records")
        if groups:
            sizes = collections.Counter(len(group) for group in groups)
            line += f" (group sizes {dict(sorted(sizes.items()))})"
        print(line)
        if not (groups and master):
            continue
        straddling, patients, shown = 0, 0, 0
        for group in groups:
            if any(f"{dataset}:{name}" not in master for name in group):
                continue
            states = [master[f"{dataset}:{name}"] for name in group]
            straddling += len({s[0] for s in states}) > 1
            patients += len({s[1] for s in states}) > 1
            if (len({s[0] for s in states}) > 1 or len({s[1] for s in states}) > 1) and shown < 5:
                shown += 1
                print("    " + "  ~  ".join(f"{name} [{split}, {pat}]" for name, (split, pat)
                                              in zip(group, states)))
        print(f"    in the master: {straddling} group(s) in more than one split, "
              f"{patients} with more than one patient id"
              + ("  — run build_master.py" if straddling or patients else "  — kept together"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", choices=sorted(SIGNAL_FILES),
                        default=[ds for ds in SIGNAL_FILES if DATASET_DIRS[ds].exists()])
    parser.add_argument("--verify", action="store_true",
                        help="hash every listed file and compare with the publisher's list")
    args = parser.parse_args()
    if args.verify:
        for dataset in args.only:
            n, wrong = verify(dataset)
            print(f"{dataset:13s} {n:>6,} files hashed; not as listed: {wrong or 'none'}")
    report(args.only)


if __name__ == "__main__":
    main()
