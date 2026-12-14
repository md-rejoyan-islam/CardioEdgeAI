"""Independent audit of data/processed/master_common.npz against its sources.

validate_master.py checks the master against itself (schema, label provenance,
patient-wise splits, record counts). This script checks it against the raw
databases it was built from, and against the conditions of the thesis plan:

  * signal path — for a sample of records of every database the lead is read
    again from the raw file and taken through resampling, the 0.5-40 Hz
    band-pass, the per-record z-score and the R-centred window with code that
    does not use src/data/common.py, and the result is compared sample by
    sample with the window stored in the .npz itself (validate_master.py reads
    the build buffer in data/.cache/, so the file people load is never checked);
  * labels — for every record the beat classes, symbols and R positions
    (MIT-BIH, SVDB, INCART), the diagnosis and rhythm codes (PTB-XL, Chapman,
    CPSC 2018), the reference label (Challenge 2017), the automated beat
    positions (AFDB) and the beat-resolved rhythm (MIT-BIH, AFDB, SVDB, INCART)
    are rebuilt from the database's own annotation or diagnosis files and
    compared with the stored columns. A record the database calls normal may
    still be left unlabelled, because the beats found on its signal do not look
    like a normal rhythm; those records are found here and the rule is
    evaluated on every one of them, as it is on every record that was labelled;
  * the quality measure of Challenge 2017 (share of the leader's peaks the
    check detector confirmed) recomputed on a sample of its records;
  * splits — MIT-BIH against DS1 / DS2, PTB-XL against its strat_fold, and the
    records of every INCART patient in one split;
  * the recordings a database ships twice (two record names, byte-identical
    signal files): every signal file is hashed here from its bytes, the
    publisher's SHA256SUMS.txt is compared with the files where there is one,
    and the copies of one recording must share one patient id, one split and
    their windows;
  * what the plan asks for that no earlier check measured: the lead each record
    was taken from, where the R peak sits inside the window, the polarity of
    the stored lead, and how much 50 / 60 Hz mains hum is left.

Run after build_master.py:  python src/data/audit_master.py [--per-dataset 8] [--quality 200]
Prints one PASS / FAIL / INFO line per check and exits 1 on a FAIL.
"""
import argparse
import ast
import csv
import hashlib
import json
import multiprocessing
import sys
import zipfile
from fractions import Fraction
from pathlib import Path

import numpy as np
import scipy.io
import scipy.signal as sps
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import (DATA_CACHE_DIR, DATASET_DIRS, DATA_RAW_DIR,  # noqa: E402
                        MASTER_DATASET_PATH, MITDB_DS1, MITDB_VAL_RECORDS,
                        SAMPLING_RATE_HZ)
from src.data import common  # noqa: E402

FS = SAMPLING_RATE_HZ
BEFORE, AFTER = 144, 216                  # 0.4 s before / 0.6 s after the R peak
WINDOW = BEFORE + AFTER
CHUNK = 100_000                           # rows per read of the 4.1 GB window array
WORKERS = 4                               # detector workers; a forked worker slowly copies
                                          # the parent's memory as it runs
# AAMI classes of the MIT-BIH beat symbols, as the thesis plan lists them
AAMI = {symbol: group for group, symbols in
        (("N", ("N", "L", "R", "e", "j")), ("S", ("A", "a", "J", "S")),
         ("V", ("V", "E")), ("F", ("F",)), ("Q", ("/", "f", "Q")))
        for symbol in symbols}
CHAPMAN_SINUS_RHYTHM = "426783006"
# Rhythm diagnoses among the SNOMED-CT codes CPSC 2018 shares with Chapman
# (ConditionNames_SNOMED-CT.csv), written out here as the audit reads them
SNOMED_RHYTHMS = {"426783006": "SR", "426177001": "SB", "427084000": "ST", "164889003": "AFIB",
                  "164890007": "AF", "427393009": "SA", "426761007": "SVT", "713422000": "AT",
                  "233896004": "AVNRT", "233897008": "AVRT", "195101003": "SAAWR"}
# Reference label of Challenge 2017 -> rhythm code of the master
CHALLENGE_RHYTHM = {"N": "N", "A": "AFIB", "O": "O", "~": "~"}
# Databases whose beats are labelled N on the strength of a record-level
# "normal" diagnosis
RECORD_LABELLED = ("ptbxl", "chapman", "cpsc2018", "challenge2017")
# Where the records of every database lie below data/raw, the one lead read
# from every record, and the expert beat annotations (scale of a sample
# number into the 360 Hz record) where the database has them
RAW_FOLDERS = {
    "mitdb": DATA_RAW_DIR,
    "ptbxl": DATASET_DIRS["ptbxl"] / "records500",
    "chapman": DATASET_DIRS["chapman"] / "WFDBRecords",
    "afdb": DATASET_DIRS["afdb"],
    "svdb": DATASET_DIRS["svdb"],
    "incartdb": DATASET_DIRS["incartdb"],
    "cpsc2018": DATASET_DIRS["cpsc2018"] / "Training_WFDB",
    "challenge2017": DATASET_DIRS["challenge2017"] / "training2017",
}
LEAD_NAME = {"ptbxl": "II", "afdb": "ECG1", "svdb": "ECG1", "incartdb": "II",
             "cpsc2018": "II", "challenge2017": "ECG"}
EXPERT_BEATS = {"mitdb": 1.0, "svdb": 45 / 16, "incartdb": 360 / 257}   # 360 Hz / fs
RHYTHM_SCALE = {"mitdb": 1.0, "afdb": 360 / 250, "svdb": 45 / 16, "incartdb": 360 / 257}
CHECKS = []
_HEADERS = None                           # Chapman header index of the rhythm-rule workers


def check(name: str, status: str, detail: str = "") -> None:
    """status: 'PASS', 'FAIL' or 'INFO'."""
    if status != "INFO":
        CHECKS.append(status == "PASS")
    print(f"  [{status}] {name}" + (f" — {detail}" if detail else ""), flush=True)


# ---------- reading the raw databases (independent of the converters) ----------
def chapman_headers() -> dict:
    """{record name: .hea path} of every Chapman record."""
    return {path.stem: path
            for path in (DATASET_DIRS["chapman"] / "WFDBRecords").glob("*/*/*.hea")}


def chapman_lead(name: str, headers: dict):
    """Lead II of a Chapman record: (signal, rate, lead names).

    Two headers defeat wfdb: in JS01052.hea the record line has run into the
    lead I line ("500000/mV" where the date belongs), in JS23074.hea as well
    ("S23074 12 500 5000 JS23074.mat ..."). Those are read from the signal
    specification lines and the .mat file instead. In both, the damaged line
    is the lead I line, and the rows of the .mat follow the signal lines, so
    lead II is the second row — not the first, as a list of the intact lines
    alone would suggest.
    """
    path = headers[name]
    try:
        rec = wfdb.rdrecord(str(path.with_suffix("")))
        names = list(rec.sig_name)
        return (rec.p_signal[:, names.index("II")].astype(np.float64), rec.fs, names)
    except (ValueError, IndexError):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        specs = [line.split() for line in lines if line.strip() and not line.startswith("#")]
        names = [spec[-1] for spec in specs]
        signal = scipy.io.loadmat(str(path.with_suffix(".mat")))["val"]
        if len(specs) != signal.shape[0]:
            raise ValueError(f"{path.name}: {len(specs)} signal lines for "
                             f"{signal.shape[0]} rows in the .mat file")
        lead = names.index("II")
        return (signal[lead].astype(np.float64) / float(specs[lead][2].split("/")[0]),
                int(lines[0].split()[2]), names)


def raw_records(dataset: str, headers: dict) -> list:
    """Every record of a database that has a signal file on disk."""
    if dataset == "chapman":
        return sorted(headers)
    folder = RAW_FOLDERS[dataset]
    if dataset == "afdb":                 # two records of the database hold annotations only
        return sorted(path.stem for path in folder.glob("*.dat"))
    if dataset == "ptbxl":                # records500/<folder>/<id>_hr
        return sorted(path.stem for path in folder.glob("*/*.hea"))
    pattern = "I*.hea" if dataset == "incartdb" else "*.hea"
    return sorted(path.stem for path in folder.glob(pattern))


def raw_path(dataset: str, name: str, headers: dict) -> Path:
    """Path of one record, without its extension."""
    if dataset == "ptbxl":
        return RAW_FOLDERS[dataset] / f"{int(name) // 1000 * 1000:05d}" / f"{name}_hr"
    if dataset == "chapman":
        return headers[name].with_suffix("")
    return RAW_FOLDERS[dataset] / name


def read_lead(dataset: str, name: str, headers: dict):
    """(lead signal in mV at the native rate, rate, lead names) of one record,
    read by the lead rule of the master: MLII where a MIT-BIH record has it
    and otherwise its first channel; lead II; ECG1; the recorder's own lead."""
    if dataset == "chapman":              # two of its headers defeat wfdb
        return chapman_lead(name, headers)
    rec = wfdb.rdrecord(str(raw_path(dataset, name, headers)))
    names = list(rec.sig_name)
    if dataset == "mitdb":                # MLII wherever the record has it
        lead = names.index("MLII") if "MLII" in names else 0
    else:
        lead = names.index(LEAD_NAME[dataset])
    return rec.p_signal[:, lead].astype(np.float64), rec.fs, names


def expert_beats(path: Path, scale: float) -> list:
    """(R position, AAMI class, symbol) of every beat an .atr file annotates
    that lies far enough inside the record for its window — what the master
    stores of a database with expert annotations."""
    ann = wfdb.rdann(str(path), "atr")
    length = int(np.ceil(wfdb.rdheader(str(path)).sig_len * scale))
    beats = []
    for sample, symbol in zip(ann.sample, ann.symbol):
        if symbol not in AAMI:
            continue
        r = int(np.round(sample * scale))
        if BEFORE <= r and r + AFTER <= length:
            beats.append((r, AAMI[symbol], symbol))
    return beats


def rebuild(signal: np.ndarray, fs: float):
    """(normalised record, index scale, unfiltered record, filtered record), 360 Hz.

    The signal path of the plan written out here: resample, 4th-order
    zero-phase Butterworth 0.5-40 Hz, z-score over the whole record.
    """
    ratio = Fraction(FS / fs).limit_denominator(1000)
    scale = 1.0
    if ratio != 1:
        signal = sps.resample_poly(signal, ratio.numerator, ratio.denominator)
        scale = ratio.numerator / ratio.denominator
    sos = sps.butter(4, [0.5, 40.0], btype="bandpass", fs=FS, output="sos")
    filtered = sps.sosfiltfilt(sos, signal)
    return (filtered - filtered.mean()) / (filtered.std() + 1e-9), scale, signal, filtered


def hum_db(signal: np.ndarray) -> tuple:
    """Spectral line at 50 Hz and at 60 Hz, each relative to its neighbours."""
    freq, psd = sps.welch(signal, fs=FS, nperseg=2048)

    def peak(f0: float) -> float:
        line = psd[(freq > f0 - 0.5) & (freq < f0 + 0.5)].max()
        around = np.median(psd[((freq > f0 - 6) & (freq < f0 - 2))
                               | ((freq > f0 + 2) & (freq < f0 + 6))])
        return float(10 * np.log10(line / max(around, 1e-30)))

    return peak(50.0), peak(60.0)


# The signal files of every database, to find the recordings it ships twice
SIGNAL_FILES = {"mitdb": ("", "*.dat"), "ptbxl": ("records500", "*/*_hr.dat"),
                "chapman": ("WFDBRecords", "*/*/*.mat"), "afdb": ("", "*.dat"),
                "svdb": ("", "*.dat"), "incartdb": ("", "*.dat"),
                "cpsc2018": ("Training_WFDB", "*.mat"),
                "challenge2017": ("training2017", "*.mat")}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def repeated_on_disk() -> tuple:
    """({dataset: [[record, ...], ...]}, [records not as the publisher's
    SHA256SUMS.txt lists them]) — every signal file hashed here from its
    bytes. No list and no kept result of the build is trusted for the groups;
    the publisher's list is only compared with what was hashed."""
    groups, damaged = {}, []
    for ds in common.DATASETS:
        folder, pattern = SIGNAL_FILES[ds]
        files = sorted((DATASET_DIRS[ds] / folder).glob(pattern))
        if not files:
            continue
        by_hash = {}
        for path in files:
            name = path.stem[:-3] if ds == "ptbxl" else path.stem      # 00001_hr -> 00001
            by_hash.setdefault(_sha256(path), []).append(name)
        groups[ds] = sorted(sorted(names) for names in by_hash.values() if len(names) > 1)
        listed = DATASET_DIRS[ds] / "SHA256SUMS.txt"
        if not listed.exists():
            continue
        hashed = {name: digest for digest, names in by_hash.items() for name in names}
        for line in listed.read_text(encoding="utf-8").splitlines():
            digest, _, name = line.partition(" ")
            path = DATASET_DIRS[ds] / name.strip().lstrip("*")
            if path.match(f"{folder}/{pattern}" if folder else pattern):
                record = path.stem[:-3] if ds == "ptbxl" else path.stem
                if hashed.get(record) != digest.lower():
                    damaged.append(f"{ds}:{record}")
    return groups, damaged


def rhythm_markers(path: Path) -> list:
    """[(sample, code)] of every rhythm annotation of a record with an .atr file."""
    ann = wfdb.rdann(str(path), "atr")
    return [(int(sample), note[1:].strip("\x00"))
            for sample, note in zip(ann.sample, ann.aux_note) if note.startswith("(")]


def stored_windows():
    """Rows of X exactly as stored in the .npz, in chunks. The first item is
    the (shape, dtype) of the array."""
    with zipfile.ZipFile(MASTER_DATASET_PATH) as archive, archive.open("X.npy") as fh:
        version = np.lib.format.read_magic(fh)
        reader = {(1, 0): np.lib.format.read_array_header_1_0,
                  (2, 0): np.lib.format.read_array_header_2_0}[version]
        shape, _, dtype = reader(fh)
        yield shape, dtype
        size = shape[1] * dtype.itemsize
        while True:
            buffer = fh.read(CHUNK * size)
            if not buffer:
                break
            yield np.frombuffer(buffer, dtype=dtype).reshape(-1, shape[1])


# ---------- the normal-rhythm rule, evaluated on the raw signal ----------
def _rhythm_worker(item):
    """(record, passes common.normal_beat_positions, stored beats, check peaks,
    stored peaks the check detector does not confirm) of one PTB-XL / Chapman record."""
    import neurokit2 as nk
    name, stored = item
    dataset, short = name.split(":")
    signal, fs, _ = read_lead(dataset, short, _HEADERS)
    _, _, _, filtered = rebuild(signal, fs)
    check_peaks = np.asarray(nk.ecg_peaks(filtered, sampling_rate=FS,
                                          method=common.PEAK_CHECK)[1]["ECG_R_Peaks"])
    unconfirmed = int(sum(np.abs(check_peaks - peak).min() > common.PEAK_MATCH
                          for peak in stored)) if len(check_peaks) else len(stored)
    return (name, common.normal_beat_positions(stored, len(filtered), check_peaks),
            int(len(stored)), int(len(check_peaks)), unconfirmed)


def rhythm_rule(items: dict) -> dict:
    """{_rhythm_worker output by record} for {record: stored R peaks}, in parallel."""
    global _HEADERS
    _HEADERS = chapman_headers()                     # inherited by the workers
    with multiprocessing.get_context("fork").Pool(WORKERS) as pool:
        return {name: result for name, *result in pool.map(
            _rhythm_worker, sorted(items.items()), chunksize=40)}


def _quality_worker(item):
    """(record, quality recomputed: share of the leader's peaks the check
    detector confirms) of one Challenge 2017 record."""
    name, _ = item
    dataset, short = name.split(":")
    signal, fs, _ = read_lead(dataset, short, _HEADERS)
    _, _, _, filtered = rebuild(signal, fs)
    found = common.run_detectors(filtered)
    return name, common.confirmation(found[common.PEAK_PRIMARY], found[common.PEAK_CHECK])


def quality_rule(items: dict) -> dict:
    """{_quality_worker output by record} for a sample of {record: stored quality}."""
    global _HEADERS
    _HEADERS = {}                                    # no Chapman header is needed
    with multiprocessing.get_context("fork").Pool(WORKERS) as pool:
        return dict(pool.map(_quality_worker, sorted(items.items()), chunksize=8))


# ---------- the audit ----------
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-dataset", type=int, default=8,
                        help="records per database rebuilt from the raw files")
    parser.add_argument("--quality", type=int, default=200,
                        help="Challenge 2017 records whose quality measure is recomputed")
    args = parser.parse_args()
    rng = np.random.default_rng(42)
    headers = chapman_headers()

    with np.load(MASTER_DATASET_PATH, allow_pickle=False) as data:
        master = {key: data[key] for key in data.files if key != "X"}
    n = len(master["y"])

    def text(column: str) -> np.ndarray:       # a stored text column, decoded
        return master[f"{column}_values"][master[column]]

    def holds(column: str, rows: np.ndarray, value: str) -> bool:
        """Whether every row of a text column holds exactly `value` — read
        from the stored codes, without decoding the column. The diagnosis
        columns hold long strings; decoded for every beat of the master they
        take more memory than this machine can spare."""
        names = master[f"{column}_values"]
        at = int(np.searchsorted(names, value))
        return bool(at < len(names) and str(names[at]) == value
                    and np.all(master[column][rows] == at))

    dataset = master["dataset"]
    record = text("record")
    name_of = {str(rec): str(rec).split(":", 1)[1] for rec in np.unique(record)}
    patient = text("patient_id")
    split, r = master["split"], master["r"]
    y, sym, rhythm = text("y"), text("beat_sym"), text("rhythm")
    label_src = text("label_src")
    peak_src, rhythm_src = text("peak_src"), text("rhythm_src")
    quality = common.meta(master)["record_quality"]

    starts = np.flatnonzero(np.r_[True, record[1:] != record[:-1]])
    ends = np.r_[starts[1:], n]
    rows_of = {str(record[s]): slice(int(s), int(e)) for s, e in zip(starts, ends)}
    records_of = {ds: sorted(rec for rec in rows_of if rec.startswith(ds + ":"))
                  for ds in common.DATASETS}

    print(f"master_common.npz: {n:,} beats, {len(rows_of):,} records, built "
          f"{common.meta(master)['created_utc']}")

    # =====================================================================
    print("\n1. The window array in the file")
    # =====================================================================
    on_disk = {ds: len(raw_records(ds, headers)) for ds in common.DATASETS}
    check("every record with a signal file on disk is in the master",
          "PASS" if all(len(records_of[ds]) == on_disk[ds] for ds in common.DATASETS) else "FAIL",
          ", ".join(f"{ds} {len(records_of[ds]):,}/{on_disk[ds]:,}" for ds in common.DATASETS))

    want = np.zeros(n, dtype=bool)
    sample = {}                                   # record -> rows to rebuild
    for ds in common.DATASETS:
        pool = np.array(records_of[ds])
        for rec in rng.choice(pool, min(args.per_dataset, len(pool)), replace=False):
            rows = np.arange(rows_of[str(rec)].start, rows_of[str(rec)].stop)
            take = rows[np.linspace(0, len(rows) - 1, min(40, len(rows))).astype(int)]
            sample[str(rec)] = take
            want[take] = True
    want[::max(1, n // 2000)] = True              # spread-out rows, against the build buffer

    offset = np.empty(n, dtype=np.int16)          # largest deflection relative to the R peak
    sign = np.empty(n, dtype=np.int8)             # and its sign
    finite = True
    stored = {}
    at = 0
    stream = stored_windows()
    shape, dtype = next(stream)
    for chunk in stream:
        end = at + len(chunk)
        finite &= bool(np.isfinite(chunk).all())
        idx = np.abs(chunk).argmax(axis=1)
        offset[at:end] = idx - BEFORE
        sign[at:end] = np.sign(chunk[np.arange(len(chunk)), idx])
        for i in np.flatnonzero(want[at:end]):
            stored[at + int(i)] = chunk[int(i)].copy()
        at = end
    check("X in the .npz is (rows, 360) float32 and holds exactly the rows the other columns do",
          "PASS" if shape == (n, WINDOW) and dtype == np.float32 and at == n else "FAIL",
          f"{shape} {dtype}")
    check("every stored window is finite", "PASS" if finite else "FAIL")

    buffer_path = DATA_CACHE_DIR / "master_X.npy"
    if buffer_path.exists():
        buffer = np.load(buffer_path, mmap_mode="r")
        rows = np.array(sorted(stored))
        gap = float(np.abs(np.asarray(buffer[rows]) - np.stack([stored[i] for i in rows])).max())
        check("the build buffer validate_master.py reads is identical to the file",
              "PASS" if gap == 0 else "FAIL", f"largest difference {gap:g}")
    else:
        check("build buffer not present; the file was audited directly", "INFO")

    # sequence models take consecutive rows of a record as a sequence of beats
    contiguous = len(np.unique(record)) == len(starts)
    ordered = all(np.all(np.diff(r[rows_of[rec]]) > 0) for rec in rows_of)
    check("the rows of a record are contiguous, sorted by R peak, without a repeated R peak",
          "PASS" if contiguous and ordered and all(
              len(np.unique(r[rows_of[rec]])) == rows_of[rec].stop - rows_of[rec].start
              for rec in rows_of) else "FAIL")

    # =====================================================================
    print(f"\n2. Signal path rebuilt from the raw files ({args.per_dataset} records per database)")
    # =====================================================================
    hum = {ds: [] for ds in common.DATASETS}
    worst, bad = 0.0, []
    for rec, rows in sample.items():
        ds = rec.split(":")[0]
        signal, fs, _ = read_lead(ds, name_of[rec], headers)
        norm, _, resampled, filtered = rebuild(signal, fs)
        hum[ds].append(hum_db(resampled) + hum_db(filtered))
        expected = np.stack([norm[r[i] - BEFORE:r[i] + AFTER] for i in rows])
        gap = float(np.abs(expected - np.stack([stored[int(i)] for i in rows])).max())
        worst = max(worst, gap)
        if gap > 1e-4:
            bad.append(f"{rec} {gap:g}")
    check("rebuilt windows equal the stored windows (lead, resampling, band-pass, "
          "z-score, R-centred cut)", "PASS" if not bad else "FAIL",
          f"{sum(map(len, sample.values()))} windows of {len(sample)} records, largest "
          f"difference {worst:g}" + (f"; differing: {', '.join(bad[:6])}" if bad else ""))

    print("\n    mains hum in the 360 Hz records (spectral line above its neighbours; "
          "above +12 dB is visible interference), before and after the band-pass")
    for ds in common.DATASETS:
        lines = np.array(hum[ds])
        print(f"    {ds:12s} 50 Hz: median {np.median(lines[:, 0]):5.1f} dB, max {lines[:, 0].max():5.1f}"
              f" -> after {np.median(lines[:, 2]):5.1f} dB"
              f"   60 Hz: median {np.median(lines[:, 1]):5.1f} dB, max {lines[:, 1].max():5.1f}"
              f" -> after {np.median(lines[:, 3]):5.1f} dB")

    normal = (label_src == "record") | ((label_src == "beat") & (y == "N"))
    print("\n    R peak inside the window (largest deflection) and polarity of the stored lead")
    for ds in common.DATASETS:
        rows = dataset == ds
        line = (f"    {ds:12s} all beats — largest deflection within ±2 samples of the R position: "
                f"{np.mean(np.abs(offset[rows]) <= 2):6.1%}, within ±15: "
                f"{np.mean(np.abs(offset[rows]) <= 15):6.1%}, positive: {np.mean(sign[rows] > 0):6.1%}")
        if np.any(rows & normal):
            line += (f"   |   normal beats — ±2: {np.mean(np.abs(offset[rows & normal]) <= 2):6.1%}"
                     f", ±15: {np.mean(np.abs(offset[rows & normal]) <= 15):6.1%}")
        print(line)

    # =====================================================================
    print("\n3. The lead each record was taken from (plan: one lead, II / MLII / ECG1)")
    # =====================================================================
    # MIT-BIH, all 48 records: the stored windows must equal windows rebuilt
    # from MLII wherever the record has that lead
    stored_rows = ((lambda rows: np.asarray(buffer[rows])) if buffer_path.exists()
                   else (lambda rows: np.stack([stored[int(i)] for i in rows])))
    mislead, no_mlii, checked = [], [], 0
    for rec in records_of["mitdb"]:
        names = wfdb.rdheader(str(DATA_RAW_DIR / name_of[rec])).sig_name
        if "MLII" not in names:
            no_mlii.append(f"{name_of[rec]} took {names[0]} (no MLII in the record)")
            continue
        rows = rows_of[rec]
        take = np.arange(rows.start, rows.stop)[np.linspace(0, rows.stop - rows.start - 1, 30).astype(int)]
        try:
            have = stored_rows(take)
        except KeyError:                         # no build buffer and not in the sample
            continue
        signal, fs, _ = read_lead("mitdb", name_of[rec], headers)      # MLII, by the rule
        norm, _, _, _ = rebuild(signal, fs)
        gap = float(np.abs(np.stack([norm[r[i] - BEFORE:r[i] + AFTER] for i in take]) - have).max())
        checked += 1
        if gap > 1e-4:
            mislead.append(f"{name_of[rec]} differs from its MLII windows by {gap:g}")
    check("every MIT-BIH record that has an MLII lead stores windows built from it",
          "PASS" if not mislead else "FAIL",
          f"{checked} records compared with windows rebuilt from MLII"
          + (f"; differing: {', '.join(mislead)}" if mislead else ""))
    check("MIT-BIH records without an MLII lead take their first channel", "INFO",
          "; ".join(no_mlii) or "none")

    # =====================================================================
    print("\n4. Labels rebuilt from the databases")
    # =====================================================================
    # --- MIT-BIH: every beat class, symbol and R position
    wrong, dropped = [], 0
    for rec in records_of["mitdb"]:
        path = DATA_RAW_DIR / name_of[rec]
        length = wfdb.rdheader(str(path)).sig_len
        ann = wfdb.rdann(str(path), "atr")
        beats = [(int(s), AAMI[symbol], symbol)
                 for s, symbol in zip(ann.sample, ann.symbol) if symbol in AAMI]
        inside = [beat for beat in beats if BEFORE <= beat[0] and beat[0] + AFTER <= length]
        dropped += len(beats) - len(inside)
        rows = rows_of[rec]
        if not (np.array_equal(r[rows], [b[0] for b in inside])
                and list(y[rows]) == [b[1] for b in inside]
                and list(sym[rows]) == [b[2] for b in inside]
                and set(label_src[rows]) == {"beat"}):
            wrong.append(rec)
    check("MIT-BIH: beat classes, symbols and R positions equal the expert annotations",
          "PASS" if not wrong else "FAIL",
          f"{sum(rows_of[x].stop - rows_of[x].start for x in records_of['mitdb']):,} beats"
          + (f"; differing records: {', '.join(wrong)}" if wrong else "")
          + f"; {dropped} annotated beat(s) outside the record and dropped")

    # --- the rhythm in effect at every beat, where the database annotates it
    wrong, no_source = [], []
    for ds, scale in RHYTHM_SCALE.items():
        for rec in records_of[ds]:
            marks = rhythm_markers(raw_path(ds, name_of[rec], headers))
            at_mark = np.round(np.array([m[0] for m in marks], dtype=float) * scale)
            codes = [m[1] for m in marks]
            rows = rows_of[rec]
            segment = np.searchsorted(at_mark, r[rows], side="right") - 1
            if [codes[i] if i >= 0 else "" for i in segment] != list(rhythm[rows]):
                wrong.append(rec)
            # a record without any rhythm annotation does not claim a rhythm source
            if ds in ("svdb", "incartdb") and set(rhythm_src[rows]) != ({"segment"} if codes else {""}):
                no_source.append(rec)
    check("MIT-BIH, AFDB, SVDB and INCART: every beat carries the rhythm annotated around it",
          "PASS" if not wrong else "FAIL", "; ".join(wrong) or "all records")
    check("SVDB and INCART: a record without rhythm annotations has no rhythm source",
          "PASS" if not no_source else "FAIL", "; ".join(no_source) or "all records")

    # --- AFDB: the automated beat positions
    wrong = []
    for rec in records_of["afdb"]:
        base = DATASET_DIRS["afdb"] / name_of[rec]
        length = wfdb.rdheader(str(base)).sig_len
        ann = wfdb.rdann(str(base), "qrsc" if base.with_suffix(".qrsc").exists() else "qrs")
        expected = np.sort(np.round(np.asarray(ann.sample, dtype=float) * 360 / 250).astype(np.int64))
        last = int(np.ceil(length * 360 / 250))          # length after resample_poly
        expected = expected[(expected >= BEFORE) & (expected + AFTER <= last)]
        if not np.array_equal(r[rows_of[rec]], expected):
            wrong.append(rec)
    check("AFDB: R positions equal the database's beat markers scaled to 360 Hz",
          "PASS" if not wrong else "FAIL", "; ".join(wrong) or "all records")

    # --- SVDB and INCART: every beat class, symbol and R position
    wrong, dropped = [], {}
    for ds in ("svdb", "incartdb"):
        dropped[ds] = 0
        for rec in records_of[ds]:
            path = raw_path(ds, name_of[rec], headers)
            scale = EXPERT_BEATS[ds]
            ann = wfdb.rdann(str(path), "atr")
            annotated = sum(symbol in AAMI for symbol in ann.symbol)
            beats = expert_beats(path, scale)
            dropped[ds] += annotated - len(beats)
            rows = rows_of[rec]
            if not (np.array_equal(r[rows], [b[0] for b in beats])
                    and list(y[rows]) == [b[1] for b in beats]
                    and list(sym[rows]) == [b[2] for b in beats]
                    and set(label_src[rows]) == {"beat"}
                    and set(peak_src[rows]) == {"annot"}):
                wrong.append(rec)
    check("SVDB and INCART: beat classes, symbols and R positions equal the expert "
          "annotations scaled to 360 Hz",
          "PASS" if not wrong else "FAIL",
          "; ".join(f"{ds} {sum(rows_of[x].stop - rows_of[x].start for x in records_of[ds]):,} beats"
                    for ds in ("svdb", "incartdb"))
          + (f"; differing records: {', '.join(wrong)}" if wrong else "")
          + "; annotated beat(s) outside the record and dropped: "
          + ", ".join(f"{ds} {n}" for ds, n in dropped.items()))

    # --- CPSC 2018: the diagnosis codes of every header, and N only on a record
    # whose only diagnosis is Sinus Rhythm
    wrong, wrong_rhythm, cpsc_demoted = [], [], []
    for rec in records_of["cpsc2018"]:
        lines = raw_path("cpsc2018", name_of[rec], headers).with_suffix(".hea").read_text(
            encoding="utf-8", errors="replace").splitlines()
        code_line = next((line for line in lines if line.startswith("#Dx:")), "")
        codes = [code.strip() for code in code_line[4:].split(",") if code.strip()]
        database_normal = codes == [CHAPMAN_SINUS_RHYTHM]
        rows = rows_of[rec]
        labelled = set(label_src[rows]) == {"record"}
        rhythms = sorted(SNOMED_RHYTHMS[c] for c in codes if c in SNOMED_RHYTHMS)
        if not (holds("dx", rows, ",".join(codes))
                and set(y[rows]) == ({"N"} if labelled else {"U"})
                and (database_normal or not labelled)
                and set(peak_src[rows]) == {"detected"}):
            wrong.append(rec)
        if rhythm[rows][0] != ",".join(rhythms):
            wrong_rhythm.append(rec)
        if database_normal and not labelled:
            cpsc_demoted.append(rec)
    check("CPSC 2018: SNOMED-CT codes rebuilt from every header, N only on a record "
          "whose only diagnosis is Sinus Rhythm, and the rhythm codes of a record "
          "in its rhythm column",
          "PASS" if not wrong and not wrong_rhythm else "FAIL",
          f"{len(records_of['cpsc2018']):,} records; {len(cpsc_demoted):,} sinus-rhythm "
          f"records left unlabelled by the rhythm rule"
          + (f"; differing: {', '.join(wrong[:6])}" if wrong else "")
          + (f"; rhythm differing: {', '.join(wrong_rhythm[:6])}" if wrong_rhythm else ""))

    # --- Challenge 2017: the reference label of every record
    with open(DATASET_DIRS["challenge2017"] / "REFERENCE-v3.csv", encoding="utf-8") as fh:
        reference = dict(line.strip().split(",") for line in fh if line.strip())
    wrong, challenge_demoted = [], []
    for rec in records_of["challenge2017"]:
        label = reference[name_of[rec]]
        database_normal = label == "N"
        rows = rows_of[rec]
        labelled = set(label_src[rows]) == {"record"}
        if not (holds("dx", rows, label) and holds("dx_raw", rows, label)
                and rhythm[rows][0] == CHALLENGE_RHYTHM[label]
                and set(rhythm_src[rows]) == {"record"}
                and set(y[rows]) == ({"N"} if labelled else {"U"})
                and (database_normal or not labelled)
                and set(peak_src[rows]) == {"detected"}):
            wrong.append(rec)
        if database_normal and not labelled:
            challenge_demoted.append(rec)
    check("Challenge 2017: reference label rebuilt from REFERENCE-v3.csv for every record, "
          "N only on a record labelled normal",
          "PASS" if not wrong else "FAIL",
          f"{len(records_of['challenge2017']):,} records; {len(challenge_demoted):,} normal "
          f"records left unlabelled by the rhythm rule"
          + (f"; differing: {', '.join(wrong[:6])}" if wrong else ""))

    # --- Challenge 2017: its quality measure, recomputed on a sample
    pool = np.array(records_of["challenge2017"])
    chosen = rng.choice(pool, min(args.quality, len(pool)), replace=False)
    again = quality_rule({str(rec): 0.0 for rec in chosen})
    gap = max(abs(again[rec] - quality[rec]) for rec in again) if again else 0.0
    check("Challenge 2017: the stored quality measure equals the share of the leader's "
          "peaks the check detector confirms",
          "PASS" if gap <= 1e-6 else "FAIL",
          f"{len(again)} records recomputed, largest difference {gap:g}")

    # --- PTB-XL: what the database says, and that only a database-normal record is labelled
    root = DATASET_DIRS["ptbxl"]
    with open(root / "scp_statements.csv", encoding="utf-8", newline="") as fh:
        statements = list(csv.DictReader(fh))
    rhythm_codes = {s[""] for s in statements if s["rhythm"].strip() == "1.0"}
    classes = {s[""]: s["diagnostic_class"] for s in statements if s["diagnostic_class"].strip()}
    wrong, demoted = [], []
    with open(root / "ptbxl_database.csv", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            rec = f"ptbxl:{int(row['ecg_id']):05d}"
            if rec not in rows_of:
                continue
            codes = ast.literal_eval(row["scp_codes"])
            database_normal = (codes.get("NORM") == 100.0 and set(codes) <= {"NORM", "SR"}
                               and not row["extra_beats"].strip()
                               and not row["pacemaker"].strip()
                               and row["validated_by_human"].strip() == "True")
            fold = int(row["strat_fold"])
            rows = rows_of[rec]
            labelled = set(label_src[rows]) == {"record"}
            constant = all(len(set(col[rows])) == 1
                           for col in (master["dx"], rhythm, master["dx_super"], label_src, y,
                                       split, patient))
            if not (constant
                    and set(label_src[rows]) <= {"record", "none"}
                    and set(y[rows]) == ({"N"} if labelled else {"U"})
                    and (database_normal or not labelled)
                    and holds("dx", rows, ",".join(sorted(codes)))
                    and rhythm[rows][0] == ",".join(sorted(c for c in codes if c in rhythm_codes))
                    and holds("dx_super", rows,
                              ",".join(sorted({classes[c] for c in codes if c in classes})))
                    and split[rows][0] == ("fit" if fold <= 7 else "val" if fold == 8 else "test")
                    and patient[rows][0] == f"ptbxl:{int(float(row['patient_id'])):d}"):
                wrong.append(rec)
            if database_normal and not labelled:
                demoted.append(rec)
    check("PTB-XL: statement and rhythm codes, patient id and strat_fold split rebuilt from "
          "the two CSV files, and N only on a record the database calls normal",
          "PASS" if not wrong else "FAIL",
          f"{len(records_of['ptbxl']):,} records; {len(demoted):,} database-normal records "
          f"left unlabelled by the rhythm rule"
          + (f"; differing: {', '.join(wrong[:6])}" if wrong else ""))

    # --- Chapman: the same, from every header
    wrong, chapman_demoted = [], []
    for rec in records_of["chapman"]:
        lines = headers[name_of[rec]].read_text(encoding="utf-8", errors="replace").splitlines()
        code_line = next((line for line in lines if line.startswith("#Dx:")), "")
        codes = [code.strip() for code in code_line[4:].split(",") if code.strip()]
        database_normal = codes == [CHAPMAN_SINUS_RHYTHM]
        rows = rows_of[rec]
        labelled = set(label_src[rows]) == {"record"}
        if not (holds("dx", rows, ",".join(codes))
                and set(y[rows]) == ({"N"} if labelled else {"U"})
                and (database_normal or not labelled)):
            wrong.append(rec)
        if database_normal and not labelled:
            chapman_demoted.append(rec)
    check("Chapman: SNOMED codes rebuilt from every header, and N only on a record "
          "whose only diagnosis is Sinus Rhythm",
          "PASS" if not wrong else "FAIL",
          f"{len(records_of['chapman']):,} records; {len(chapman_demoted):,} sinus-rhythm "
          f"records left unlabelled by the rhythm rule"
          + (f"; differing: {', '.join(wrong[:6])}" if wrong else ""))

    # =====================================================================
    print("\n5. The normal-rhythm rule, on the signal of every record it decides")
    # =====================================================================
    must_pass = {rec: r[rows_of[rec]] for rec in rows_of
                 if rec.split(":")[0] in RECORD_LABELLED
                 and label_src[rows_of[rec]][0] == "record"}
    must_fail = {rec: r[rows_of[rec]]
                 for rec in demoted + chapman_demoted + cpsc_demoted + challenge_demoted}
    print(f"    evaluating {len(must_pass):,} labelled and {len(must_fail):,} unlabelled "
          f"records with the check detector ...", flush=True)
    verdict = rhythm_rule({**must_pass, **must_fail})
    beats = sum(verdict[rec][1] for rec in must_pass)
    unconfirmed = sum(verdict[rec][3] for rec in must_pass)
    check("every record labelled N as a whole passes common.normal_beat_positions "
          "(intervals of a normal rhythm, peaks confirmed by the check detector)",
          "PASS" if all(verdict[rec][0] for rec in must_pass) else "FAIL",
          f"{len(must_pass):,} records, {beats:,} beats, {unconfirmed:,} beats "
          f"({unconfirmed / max(beats, 1):.3%}) the check detector does not confirm")
    check("every database-normal record left unlabelled fails that same rule",
          "PASS" if all(not verdict[rec][0] for rec in must_fail) else "FAIL",
          f"{len(must_fail):,} records")

    # =====================================================================
    print("\n6. Splits")
    # =====================================================================
    overlap = common.patient_overlap(patient, split)
    check("no patient is in two splits, apart from the documented MIT-BIH 201 / 202",
          "PASS" if set(overlap) == set(common.KNOWN_PATIENT_OVERLAPS) else "FAIL",
          f"{len(overlap)} documented")
    wrong = [rec for rec in records_of["mitdb"]
             if set(split[rows_of[rec]]) != {
                 ("val" if name_of[rec] in MITDB_VAL_RECORDS else "fit")
                 if name_of[rec] in MITDB_DS1 else "test"}]
    check("MIT-BIH: DS1 goes to fit / val, every other record to test", "PASS" if not wrong else "FAIL")
    for ds in ("chapman", "afdb", "svdb", "cpsc2018", "challenge2017"):
        # patients, not records: the copies of a repeated recording share one id
        where = [set() for _ in common.SPLITS]
        for rec in records_of[ds]:
            where[common.SPLITS.index(str(split[rows_of[rec]][0]))].add(str(patient[rows_of[rec]][0]))
        counts = [len(patients) for patients in where]
        print(f"    {ds:12s} patients fit / val / test: " + " / ".join(str(c) for c in counts)
              + f"  ({' / '.join(f'{100 * c / sum(counts):.0f} %' for c in counts)})")
    # INCART: 32 patients with up to four records — every record follows its patient
    patients = {}
    for rec in records_of["incartdb"]:
        patients.setdefault(str(patient[rows_of[rec]][0]), set()).add(str(split[rows_of[rec]][0]))
    counts = [sum(parts == {part} for parts in patients.values()) for part in common.SPLITS]
    print(f"    {'incartdb':12s} patients fit / val / test: " + " / ".join(str(c) for c in counts)
          + f"  ({' / '.join(f'{100 * c / sum(counts):.0f} %' for c in counts)})")
    check("INCART: the records of a patient are all in one split, as the header's "
          "'patient N' groups them",
          "PASS" if all(len(parts) == 1 for parts in patients.values()) else "FAIL",
          f"{len(patients)} patients, {len(records_of['incartdb'])} records")

    # recordings a database ships twice: hashed again here, from the bytes of
    # every signal file; the copies must be one patient in one split
    found, damaged = repeated_on_disk()
    check("every signal file is what the publisher's SHA256SUMS.txt lists, where it lists it",
          "PASS" if not damaged else "FAIL",
          f"{sum(len(groups) for groups in found.values())} repeated recording(s) on disk: "
          + ", ".join(f"{ds} {len(groups)}" for ds, groups in found.items() if groups)
          + (f"; not as listed: {', '.join(damaged[:6])}" if damaged else "; none differs"))
    kept_path = DATA_CACHE_DIR / "duplicates.json"
    kept = json.loads(kept_path.read_text(encoding="utf-8")) if kept_path.exists() else {}
    unknown = [ds for ds, groups in found.items()
               if ds in kept and [list(g) for g in kept[ds]["groups"]] != groups]
    straddling, apart, differing, counted = [], [], [], 0
    for ds, groups in found.items():
        for group in groups:
            recs = [f"{ds}:{name}" for name in group]
            if any(rec not in rows_of for rec in recs):
                continue
            counted += 1
            if len({str(split[rows_of[rec]][0]) for rec in recs}) > 1:
                straddling.append(recs)
            if len({str(patient[rows_of[rec]][0]) for rec in recs}) > 1:
                apart.append(recs)
            if buffer_path.exists():
                lead = rows_of[recs[0]]
                for rec in recs[1:]:
                    own = rows_of[rec]
                    k = min(lead.stop - lead.start, own.stop - own.start)
                    if k and float(np.abs(stored_rows(np.arange(lead.start, lead.start + k))
                                          - stored_rows(np.arange(own.start, own.start + k))).max()):
                        differing.append([recs[0], rec])
    check("recordings the databases ship twice are one patient in one split, and the "
          "build knew every one of them",
          "PASS" if not straddling and not apart and not unknown else "FAIL",
          f"{counted} group(s) in the master"
          + (f"; unknown to the build: {', '.join(unknown)}" if unknown
             else "; the same groups the build used" if kept else "; no kept list of the build")
          + f"; in more than one split: {len(straddling)}; with more than one patient id: {len(apart)}"
          + "".join(f" ({' ~ '.join(g)})" for g in (straddling + apart)[:3]))
    if buffer_path.exists():
        check("the copies of a repeated recording hold the same windows",
              "PASS" if not differing else "FAIL",
              f"{counted} group(s), every copy identical to the first" if not differing
              else f"{len(differing)} pair(s) differ: "
                   + ", ".join(f"{a} ~ {b}" for a, b in differing[:4]))

    # =====================================================================
    print("\n7. The fifth database of the plan")
    # =====================================================================
    check("Kaggle ECG Heartbeat is on this machine", "INFO",
          "yes" if (DATA_RAW_DIR.parent / "kaggle_ecg").exists()
          else "no (it needs a Kaggle account); its beats derive from MIT-BIH and carry "
               "no R-peak index and no patient id")

    failed = CHECKS.count(False)
    print("\n" + ("ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED")
          + f" — {CHECKS.count(True)} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
