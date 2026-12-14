"""Extract the downloaded PhysioNet zip archives into the standard data/raw layout.

Usage (from the repository root):
    python src/data/extract_archives.py                 # every archive found
    python src/data/extract_archives.py --only mitdb afdb

Each archive holds a single top-level folder (e.g. "MIT-BIH Arrhythmia (mitdb)/").
It is stripped so the records land directly in data/raw/<dataset>/ — the layout
src/config.py and docs/DATASETS.md expect. Hidden cache folders (such as the
".cache/huggingface" leftovers inside the PTB-XL mirror) are skipped.

Files that already exist with the same size are kept, so an interrupted run
simply resumes. Run before the converters in src/data/convert_*.py.
"""
import argparse
import shutil
import sys
import time
import zipfile
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATASET_DIRS  # noqa: E402

ARCHIVES = {
    "mitdb": "MIT-BIH Arrhythmia (mitdb).zip",
    "ptbxl": "PTB-XL (ptbxl).zip",
    "afdb": "MIT-BIH AF (afdb).zip",
    "chapman": "Chapman-Shaoxing.zip",
    "svdb": "MIT-BIH Supraventricular (svdb).zip",
    "nstdb": "MIT-BIH Noise Stress Test (nstdb).zip",
    "challenge2017": "PhysioNet Challenge 2017 (challenge2017).zip",
    "cpsc2018": "CPSC 2018 (cpsc2018).zip",
}
# What the entries of an archive are read for. An archive listing here keeps
# only these entries of its top-level folder; the rest of it (papers, a sample
# set, the challenge's own source code) is left out.
KEEP = {"challenge2017": ("REFERENCE-v3.csv", "training2017.zip")}
# An archive that holds its records in a zip of its own: {dataset: (zip, the
# one folder of that zip that is read)}. The zip is extracted where it was
# written, its folder kept:
# training2017.zip -> data/raw/challenge2017/training2017/<record>.hea
# The labels read by the converter are the top-level REFERENCE-v3.csv; the
# REFERENCE.csv inside training2017/ is an earlier version of them.
NESTED = {"challenge2017": ("training2017.zip", "training2017")}


def _copy(archive: zipfile.ZipFile, dest: Path, strip: int, keep=()) -> tuple[int, int]:
    """Write the files of an open archive below `dest`, leaving the first
    `strip` path components of every entry out, and any entry whose first
    remaining component is not in `keep` (when given); returns (written,
    skipped)."""
    written = skipped = 0
    for info in archive.infolist():
        parts = [p for p in info.filename.split("/") if p]
        if len(parts) <= strip:           # the top-level folder itself
            continue
        rest = parts[strip:]
        if keep and rest[0] not in keep:
            continue                      # not what this archive is read for
        if any(p.startswith(".") or p == ".." for p in rest):
            continue                      # hidden caches; never escape `dest`
        target = dest.joinpath(*rest)
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_size == info.file_size:
            skipped += 1
            continue
        partial = target.with_name(target.name + ".part")
        with archive.open(info) as src, open(partial, "wb") as out:
            shutil.copyfileobj(src, out, 1024 * 1024)
        partial.replace(target)
        written += 1
    return written, skipped


def extract(dataset: str, zip_path: Path, dest: Path) -> tuple[int, int, int]:
    """Extract one archive; returns (written, skipped, entries)."""
    with zipfile.ZipFile(zip_path) as archive:
        entries = len(archive.infolist())
        written, skipped = _copy(archive, dest, strip=1, keep=KEEP.get(dataset, ()))
    if dataset in NESTED:
        name, folder = NESTED[dataset]
        inner = dest / name
        if inner.exists():
            with zipfile.ZipFile(inner) as archive:
                more, same = _copy(archive, dest, strip=0, keep=(folder,))
            written, skipped = written + more, skipped + same
    return written, skipped, entries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", choices=sorted(ARCHIVES),
                        default=sorted(ARCHIVES),
                        help="subset of datasets to extract (default: all)")
    args = parser.parse_args()

    root = DATASET_DIRS["mitdb"].parent          # data/raw
    for dataset in args.only:
        zip_path = root / ARCHIVES[dataset]
        if not zip_path.exists():
            print(f"{dataset:8s} archive not found: {zip_path.name} — skipped")
            continue
        dest = DATASET_DIRS[dataset]
        t0 = time.time()
        written, skipped, total = extract(dataset, zip_path, dest)
        print(f"{dataset:8s} -> {dest}  |  written {written:,}  "
              f"already present {skipped:,}  ({total:,} entries)  "
              f"[{time.time() - t0:.0f} s]")


if __name__ == "__main__":
    main()
