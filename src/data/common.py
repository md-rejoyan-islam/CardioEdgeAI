"""Common beat-level format shared by every ECG database.

One row = one heartbeat, in exactly the shape the v1 model consumes:

    X[i]  360 samples around the R peak (144 before / 216 after = 0.4 s / 0.6 s
          at 360 Hz), 0.5-40 Hz band-passed and z-scored per record — the same
          `bandpass` and per-record normalisation as src/data/preprocess.py.
    r[i]  R-peak sample index inside the 360 Hz record; RR / HRV features are
          derived from it (src/models/cnn.py `rr_feature_matrix`).

Each database is brought into this shape by its own `convert_<dataset>.py`,
which writes one compressed "part" per record or record folder into
data/.cache/common/<dataset>/. `build_master.py` assembles every part into the
single data/processed/master_common.npz.

Beat annotations, detected peaks and record-level diagnoses are not equally
trustworthy, so every label keeps its provenance in its own column:

    y          AAMI beat class N / S / V / F / Q, or 'U' = no trustworthy
               beat-level label (see label_src)
    label_src  'beat'   expert beat annotation                        (mitdb,
               svdb, incartdb)
               'record' the whole record is a confirmed-normal ECG, so
                        every beat is N (see the converters for the exact rule;
                        ptbxl, chapman, cpsc2018, challenge2017 — the beats found
                        on the signal must also look like a normal rhythm,
                        normal_beat_positions)
               'none'   no beat-level label, y == 'U' (afdb, and the
                        unconfirmed records of ptbxl / chapman / cpsc2018 /
                        challenge2017)
    beat_sym   original beat-annotation symbol ('L', 'A', 'V', ...), '' if none
    peak_src   'annot'    R peaks taken from expert beat annotations (mitdb,
               svdb, incartdb)
               'auto'     R peaks taken from the database's own automated beat
                          markers, which locate beats but do not label them
                          (afdb)
               'detected' R peaks found on the signal with the three-detector
                          rule of `combine_peaks`                  (ptbxl, chapman,
                          cpsc2018, challenge2017)
    rhythm     rhythm in effect at the beat, as annotated by the source; ''
               when unannotated
    rhythm_grp harmonised group: SR / AFIB / AFL / OTHER (orthogonal to BPM rate)
    rhythm_src 'segment' the beat lies inside an annotated rhythm segment
                          (mitdb, svdb, incartdb, afdb .atr — expert, resolved
                          per beat)
               'record'  record-level rhythm diagnosis   (ptbxl, chapman,
                          cpsc2018, challenge2017)
    dx         record-level diagnosis codes, comma-joined: PTB-XL statements,
               SNOMED-CT codes (Chapman, CPSC 2018), the reference class of
               Challenge 2017 (N / A / O / ~)
    dx_raw     the diagnosis exactly as the database stores it
    dx_super   PTB-XL official diagnostic superclass(es): NORM/MI/STTC/CD/HYP
    extra_beats, validated_by_human
               further PTB-XL record notes: free text on extra beats found in
               the tracing ("SVES", "1ES", ...) and whether a human validated
               the machine statements
    dataset, record, patient_id   where the beat comes from
    split      'fit' / 'val' / 'test', assigned patient-wise (build_master.py)
"""
import json
import multiprocessing
import os
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import scipy.signal as sps

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import (DATA_CACHE_DIR, MASTER_DATASET_PATH,  # noqa: E402
                        SAMPLING_RATE_HZ)
from src.data.preprocess import AFTER, BEFORE, bandpass  # noqa: E402

WINDOW = BEFORE + AFTER                                   # 360 samples
# The databases of the master, in row order. A new database is appended, so
# the rows of the earlier ones keep their positions (the MIT-BIH rows are
# compared beat for beat with the v1 dataset).
DATASETS = ("mitdb", "ptbxl", "chapman", "afdb",
            "svdb", "incartdb", "cpsc2018", "challenge2017")
SPLITS = ("fit", "val", "test")

# --- label provenance (see module docstring) ---
UNLABELLED = "U"
LABEL_BEAT, LABEL_RECORD, LABEL_NONE = "beat", "record", "none"
PEAK_ANNOT, PEAK_AUTO, PEAK_DETECTED = "annot", "auto", "detected"
# Detectors that locate the R peaks of records without beat annotations. They
# were chosen against the expert MIT-BIH annotations on 10-second pieces
# (src/evaluation/peak_detector_eval.py, docs/peak_detector_eval.json); see
# combine_peaks for how they work together.
PEAK_PRIMARY = "khamis2016"        # the most sensitive candidate on 10 s pieces
PEAK_CHECK = "neurokit"            # the inference-time detector, as a check on the leader
PEAK_WITNESS = "pantompkins1985"   # backs the leader where the check is unreliable
PEAK_METHODS = (PEAK_PRIMARY, PEAK_CHECK, PEAK_WITNESS)
PEAK_MATCH = 36          # 100 ms at 360 Hz: two peaks this close are one beat
MIN_PEAKS = 3            # below this a detector lost the rhythm, not the record
HOLE_FACTOR = 1.3        # a cycle at least this long hides a beat it failed to take
TAIL_SHARE = 0.6         # how far past its last beat a hole counts as one
MIN_KEPT_SHARE = 0.25    # fewer kept than this: the check was judging other points
PEAK_RULE = (f"{PEAK_PRIMARY}, kept where {PEAK_CHECK} agrees or left a hole "
             f"(>= {HOLE_FACTOR} x its cycle) or {PEAK_WITNESS} agrees; taken "
             f"alone when {PEAK_CHECK} finds < {MIN_PEAKS} peaks")
RHYTHM_SEGMENT, RHYTHM_RECORD = "segment", "record"

PART_FIELDS = ("X", "y", "beat_sym", "label_src", "peak_src", "r", "record",
               "patient_id", "dx", "dx_raw", "dx_super", "rhythm",
               "rhythm_grp", "rhythm_src", "extra_beats", "validated_by_human")

# The one patient the standard DS1 / DS2 split of MIT-BIH places on both
# sides: records 201 and 202 are two halves of a single recording. The split
# is kept as it is so that DS2 numbers stay comparable with v1 and with the
# literature; build_master.py writes the overlaps it finds into the meta, and
# validate_master.py fails on any overlap that is not listed here.
KNOWN_PATIENT_OVERLAPS = {
    "mitdb:201": "records 201 (DS1, fit) and 202 (DS2, test) are one patient; "
                 "drop record 202 from the test set for a strictly patient-wise score",
}

# Source rhythm codes -> harmonised group. Rate (Brady <60 / Tachy >100 BPM) is
# handled independently by the deterministic Rate Engine, so sinus brady/tachy
# fold into SR while supraventricular arrhythmias (SVT/AT/PSVT/AVRT/AVNRT) and
# codes missing here (SA, PACE, P, VT, PREX, WPWAF, ...) map to OTHER.
RHYTHM_GROUPS = {
    "N": "SR", "SR": "SR",
    "B": "SR", "SB": "SR", "SBRAD": "SR",
    "T": "SR", "ST": "SR", "STACH": "SR",
    "AFIB": "AFIB",
    "AFL": "AFL", "AFLT": "AFL", "AF": "AFL",   # AF = Chapman, AFLT = PTB-XL
    "SVT": "OTHER", "SVTAC": "OTHER", "PSVT": "OTHER",
    "AT": "OTHER", "AVNRT": "OTHER", "AVRT": "OTHER",
}
# A record carrying several rhythm codes gets its most specific group.
_RHYTHM_PRIORITY = ("AFIB", "AFL", "OTHER", "SR")


def rhythm_group(*codes: str) -> str:
    """Harmonised group of one or more source rhythm codes ('' if none)."""
    groups = {RHYTHM_GROUPS.get(code, "OTHER") for code in codes if code}
    for group in _RHYTHM_PRIORITY:
        if group in groups:
            return group
    return ""


def rhythm_markers(ann):
    """(sample, code) of every rhythm annotation of a record with an .atr file
    — a note that starts with '(' ("(AFIB", "(VT", ...)."""
    samples, codes = [], []
    for sample, note in zip(ann.sample, ann.aux_note):
        if note.startswith("("):
            samples.append(sample)
            codes.append(note[1:].strip("\x00"))   # some files pad with NULs
    return np.asarray(samples, dtype=np.int64), codes


def beat_rhythm(mark_samples, mark_codes, r_kept: np.ndarray) -> np.ndarray:
    """Code of the rhythm annotated around every beat, '' before the first
    marker. `mark_samples` must be in the same sample positions as the beats:
    scaled to 360 Hz where the record was resampled."""
    segment = np.searchsorted(mark_samples, r_kept, side="right") - 1
    return np.array([mark_codes[i] if i >= 0 else "" for i in segment])


# ---------- signal path (identical to the training pipeline) ----------
def to_model_rate(signal: np.ndarray, fs: float):
    """Resample one record to the model rate; returns (signal, index scale).

    The scale converts sample indices of the source record into indices of the
    resampled one (e.g. 1.44 for 250 Hz -> 360 Hz).
    """
    ratio = Fraction(SAMPLING_RATE_HZ / fs).limit_denominator(1000)
    if ratio == 1:
        return signal, 1.0
    resampled = sps.resample_poly(signal, ratio.numerator, ratio.denominator)
    return resampled, ratio.numerator / ratio.denominator


ZSCORE_EPS = 1e-9


def zscore(signal: np.ndarray, mean=None, std=None) -> np.ndarray:
    """Per-record z-score, exactly as preprocess.segment_beats applies it:
    (x - mean) / (std + ZSCORE_EPS). A second record may be normalised with
    the statistics of the first one by passing its mean and std."""
    if mean is None:
        mean = signal.mean()
    if std is None:
        std = signal.std()
    return (signal - mean) / (std + ZSCORE_EPS)


def cut_beats(norm: np.ndarray, r_idx: np.ndarray):
    """R-centred windows; returns (X, kept R indices, kept mask).

    Beats whose window would leave the record are dropped, the same boundary
    rule the MIT-BIH dataset uses.
    """
    r_idx = np.asarray(r_idx, dtype=np.int64)
    start = r_idx - BEFORE
    keep = (start >= 0) & (r_idx + AFTER <= len(norm))
    start = start[keep]
    windows = norm[start[:, None] + np.arange(WINDOW)[None, :]]
    return windows.astype(np.float32), r_idx[keep], keep


def _supported(peak: int, peaks: np.ndarray) -> bool:
    return len(peaks) > 0 and np.abs(peaks - peak).min() <= PEAK_MATCH


def combine_peaks(found: dict) -> np.ndarray:
    """R peaks of a record without annotations, from the peaks of PEAK_METHODS.

    The leader is kept wherever it agrees with the check detector. A peak the
    check did not take is kept only where the check left a hole — the beat
    before and the beat after lie at least HOLE_FACTOR cycles apart, so it
    missed a beat — or where the witness places a peak. Inside a normal cycle
    such a peak is a T wave the leader mistook for a beat. The check detector
    is not consulted at all when it finds fewer than MIN_PEAKS peaks — in fast
    rhythms it loses the rhythm, which is what makes it useless on its own —
    or when it argues with almost every peak: in paced records it marks the
    pacing spike while the leader marks the evoked R wave.
    """
    primary, check, witness = (np.asarray(found[m], dtype=np.int64)
                               for m in PEAK_METHODS)
    if len(primary) < MIN_PEAKS:          # too little to judge: as found
        return primary if len(primary) else check
    if len(check) < MIN_PEAKS:
        return primary
    cycle = np.median(np.diff(check))
    kept = []
    for peak in primary:
        if _supported(peak, check) or _supported(peak, witness):
            kept.append(peak)
            continue
        before, after = check[check < peak], check[check > peak]
        if len(before) and len(after):     # the hole lies between two beats
            hole = after[0] - before[-1] >= HOLE_FACTOR * cycle
        elif len(before):                  # past the check's last beat: half a hole
            hole = peak - before[-1] >= TAIL_SHARE * cycle
        else:                              # before the check's first beat
            hole = after[0] - peak >= TAIL_SHARE * cycle
        if hole:
            kept.append(peak)
    if len(kept) < MIN_KEPT_SHARE * len(primary):
        # the check took another point of every complex — pacing spikes instead
        # of the evoked R wave — so it was never judging the same beats
        return primary
    return np.array(kept, dtype=np.int64)


def run_detectors(filtered: np.ndarray) -> dict:
    """{method: R peaks} of PEAK_METHODS on a record without beat annotations."""
    import neurokit2 as nk
    found = {}
    for method in PEAK_METHODS:
        _, info = nk.ecg_peaks(filtered, sampling_rate=SAMPLING_RATE_HZ, method=method)
        found[method] = np.asarray(info["ECG_R_Peaks"], dtype=np.int64)
    return found


def detect_peaks(filtered: np.ndarray):
    """(peak_src, R peaks, peaks of the check detector) of a record without
    beat annotations. The third value is what normal_beat_positions compares
    against."""
    found = run_detectors(filtered)
    return PEAK_DETECTED, combine_peaks(found), found[PEAK_CHECK]


def confirmation(primary: np.ndarray, check: np.ndarray) -> float:
    """Share of the leader's peaks that the check detector confirms (lies
    PEAK_MATCH samples away) — the quality measure of a record whose beats
    were detected. Where two detectors disagree on most beats of a record, one
    of them is marking another wave or the signal is too noisy."""
    primary = np.asarray(primary, dtype=np.int64)
    if not len(primary):
        return 0.0
    return float(np.mean([_supported(peak, check) for peak in primary]))


# A record whose DIAGNOSIS says "normal ECG" is only trusted as a source of
# normal beats when the beats found on its signal agree with that diagnosis.
NORMAL_RR_S = (0.33, 2.0)        # every interval inside 180 ... 30 bpm
NORMAL_MAX_BPM = 120             # and a mean rate below this
NORMAL_MAX_UNCONFIRMED = (1, 0.1)   # at most 1 beat, or 10 %, where the check
                                    # detector PEAK_MATCH samples away finds none


def normal_beat_positions(r_kept: np.ndarray, length: int,
                          check_peaks: np.ndarray) -> bool:
    """Whether the beats detected on a record may be labelled N on the
    strength of a record-level "normal ECG" (PTB-XL, Chapman, CPSC 2018,
    Challenge 2017).

    Two conditions. The intervals must have the shape of a normal rhythm: a
    beat every 0.3 s is a detector taking a T wave for a beat, or an ectopic
    beat the diagnosis missed. And the check detector must confirm the peaks:
    where two detectors disagree on most beats of a record, one of them is
    marking another wave, and windows cut on such peaks are not normal beats
    whatever their intervals look like.
    """
    r_kept = np.asarray(r_kept, dtype=np.int64)
    if len(r_kept) < 2:
        return True
    rr = np.diff(r_kept) / SAMPLING_RATE_HZ
    if not (rr.min() >= NORMAL_RR_S[0] and rr.max() <= NORMAL_RR_S[1]
            and len(r_kept) / (length / SAMPLING_RATE_HZ) < NORMAL_MAX_BPM / 60):
        return False
    check_peaks = np.asarray(check_peaks, dtype=np.int64)
    if not len(check_peaks):
        return False
    unconfirmed = int(sum(np.abs(check_peaks - peak).min() > PEAK_MATCH
                          for peak in r_kept))
    return unconfirmed <= max(NORMAL_MAX_UNCONFIRMED[0],
                              NORMAL_MAX_UNCONFIRMED[1] * len(r_kept))


# The one lead each database contributes
LEADS = {
    "mitdb": "MLII wherever the record has it (46 records); the first channel "
             "(V5) for records 102 and 104, which have no MLII",
    "ptbxl": "lead II of records500",
    "chapman": "lead II",
    "afdb": "ECG1",
    "svdb": "ECG1 (channel 0): in 58 of its 78 records the normal beats point up "
            "there, against 25 records on ECG2; which anatomical lead it is, the "
            "database does not say",
    "incartdb": "lead II",
    "cpsc2018": "lead II of Training_WFDB",
    "challenge2017": "ECG, the one lead of the handheld recorder — not lead II",
}
RECORD_LABEL_RULE = (
    "a record whose diagnosis says normal ECG labels every beat N only when "
    "the beats found on its signal look like a normal rhythm: intervals inside "
    f"{NORMAL_RR_S[0]}-{NORMAL_RR_S[1]} s, below {NORMAL_MAX_BPM} bpm, and at "
    f"most {NORMAL_MAX_UNCONFIRMED[0]} beat (or {NORMAL_MAX_UNCONFIRMED[1]:.0%}) "
    "that the check detector does not confirm")


def find_lead(sig_names, name: str) -> int:
    """Index of a lead by its WFDB name — never by position."""
    sig_names = list(sig_names)
    if name not in sig_names:
        raise ValueError(f"lead {name!r} missing from {sig_names}")
    return sig_names.index(name)


# ---------- part files ----------
def make_part(X, r, dataset: str, record: str, patient_id: str, *, y,
              beat_sym="", label_src=LABEL_NONE, peak_src=PEAK_ANNOT, dx="",
              dx_raw="", dx_super="", rhythm="", rhythm_grp="",
              rhythm_src=RHYTHM_RECORD, extra_beats="",
              validated_by_human="") -> dict:
    """Bundle the beats of one record into the part schema.

    `y` and any per-beat column may be an array (one entry per beat) or a
    string, which is broadcast to every beat. Record and patient ids are
    prefixed with the dataset so they stay unique across databases.
    """
    n = len(X)
    X = np.asarray(X, dtype=np.float32).reshape(n, WINDOW)

    def column(value):
        if isinstance(value, str):
            # explicit width: an unsized "<U" dtype would clip the text
            return np.full(n, value, dtype=f"<U{max(len(value), 1)}")
        value = np.asarray(value)
        if len(value) != n:
            raise ValueError(f"column of {len(value)} values for {n} beats")
        return value

    return {
        "X": X, "r": np.asarray(r, dtype=np.int64),
        "y": column(y), "beat_sym": column(beat_sym),
        "label_src": column(label_src), "peak_src": column(peak_src),
        "record": column(f"{dataset}:{record}"),
        "patient_id": column(f"{dataset}:{patient_id}"),
        "dx": column(dx), "dx_raw": column(dx_raw), "dx_super": column(dx_super),
        "rhythm": column(rhythm), "rhythm_grp": column(rhythm_grp),
        "rhythm_src": column(rhythm_src),
        "extra_beats": column(extra_beats),
        "validated_by_human": column(validated_by_human),
    }


def join_parts(parts: list) -> dict:
    """Concatenate the per-record parts of one shard into a single part."""
    return {field: np.concatenate([part[field] for part in parts])
            for field in parts[0]}


def save_part(dataset: str, shard: str, part: dict) -> Path:
    """Write a part atomically to data/.cache/common/<dataset>/<shard>.npz."""
    folder = DATA_CACHE_DIR / dataset
    folder.mkdir(parents=True, exist_ok=True)
    path, partial = folder / f"{shard}.npz", folder / f"{shard}.npz.part"
    with open(partial, "wb") as fh:
        np.savez_compressed(fh, **part)
    partial.replace(path)
    return path


def load_part(path: Path) -> dict:
    """Read every array of a part file."""
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


# ---------- shard runner ----------
_CONTEXT = None
_NOTES = []


def worker_context():
    """The converter-specific context installed in this worker by run_shards."""
    if _CONTEXT is None:
        raise RuntimeError("no worker context; only call inside run_shards()")
    return _CONTEXT[1]


def note(message: str) -> None:
    """Report one failed record inside a shard; its other records are kept."""
    _NOTES.append(message)


def _install_context(worker, context) -> None:
    global _CONTEXT
    _CONTEXT = (worker, context)


def _run_shard(shard: str):
    worker, _ = _CONTEXT
    _NOTES.clear()
    try:
        n_beats = int(worker(shard))
    except Exception as exc:  # noqa: BLE001 — one bad shard must not stop a database
        return shard, 0, f"{type(exc).__name__}: {exc}", []
    return shard, n_beats, None, list(_NOTES)


def default_workers() -> int:
    """Parallel workers for 10-second-record databases (AFDB runs serially)."""
    return max(1, min(6, (os.cpu_count() or 2) - 2))


def run_shards(worker, dataset: str, shards, context, *, workers=1,
               limit=None, force=False) -> dict:
    """Run `worker(shard)` over every shard, one part file per shard.

    The worker writes its own part, so windows never travel back through the
    process pool, and returns the number of beats. A shard that raises is
    skipped and logged to <part dir>/failures.jsonl together with the records
    reported through note(); parts already on disk are kept, so an interrupted
    conversion resumes where it stopped.
    """
    folder = DATA_CACHE_DIR / dataset
    shards = list(shards)
    todo = [s for s in shards
            if force or not (folder / f"{s}.npz").exists()]
    if limit is not None:
        todo = todo[:limit]
    print(f"{dataset}: {len(todo)} of {len(shards)} shards to convert "
          f"with {workers} worker(s)")
    summary = {"parts": 0, "beats": 0, "failed_shards": [], "failed_records": 0}
    if not todo:
        return summary

    log = folder / "failures.jsonl"
    folder.mkdir(parents=True, exist_ok=True)
    log.write_text("", encoding="utf-8")

    def report(shard, n_beats, error, notes):
        with open(log, "a", encoding="utf-8") as fh:
            if error:
                summary["failed_shards"].append((shard, error))
                fh.write(json.dumps({"shard": shard, "error": error}) + "\n")
            else:
                summary["parts"] += 1
                summary["beats"] += n_beats
            for item in notes:
                summary["failed_records"] += 1
                fh.write(json.dumps({"shard": shard, "record_error": item}) + "\n")

    t0, every = time.time(), max(1, len(todo) // 20)
    if workers > 1 and len(todo) > 1:
        method = "fork" if "fork" in multiprocessing.get_all_start_methods() else "spawn"
        with multiprocessing.get_context(method).Pool(
                workers, _install_context, (worker, context)) as pool:
            results = pool.imap_unordered(_run_shard, todo)
            for done, (shard, n_beats, error, notes) in enumerate(results, 1):
                report(shard, n_beats, error, notes)
                if done % every == 0 or done == len(todo):
                    print(_progress(dataset, done, len(todo), t0), flush=True)
    else:
        _install_context(worker, context)
        for done, shard in enumerate(todo, 1):
            report(*_run_shard(shard))
            if done % every == 0 or done == len(todo):
                print(_progress(dataset, done, len(todo), t0), flush=True)

    print(f"{dataset}: {summary['parts']} parts, {summary['beats']:,} beats, "
          f"{len(summary['failed_shards'])} failed shard(s), "
          f"{summary['failed_records']} failed record(s) "
          f"in {time.time() - t0:.0f} s")
    for shard, error in summary["failed_shards"][:10]:
        print(f"  FAILED {shard}: {error}")
    return summary


def _progress(dataset: str, done: int, total: int, t0: float) -> str:
    rate = done / (time.time() - t0)
    return (f"  {dataset} {done}/{total} shards  {rate:.2f}/s  "
            f"eta {(total - done) / rate:.0f} s")


# ---------- the assembled master ----------
def load_master(mmap_x: bool = False) -> dict:
    """Arrays of master_common.npz, as stored (text columns coded, see meta).

    With mmap_x=True the window matrix is memory-mapped from the build buffer
    in data/.cache/ when that still exists, so the 3 GB of windows never have
    to fit in RAM.
    """
    with np.load(MASTER_DATASET_PATH, allow_pickle=False) as data:
        arrays = {key: data[key] for key in data.files}
    buffer = DATA_CACHE_DIR / "master_X.npy"
    if mmap_x and buffer.exists() and os.path.getsize(buffer) > 0:
        arrays["X"] = np.load(buffer, mmap_mode="r")
    return arrays


def select(master: dict, datasets=None, splits=None,
           classes=("N", "S", "V")) -> dict:
    """Row subset of the master with every text column decoded.

    datasets / splits / classes restrict the rows (None = keep all); `classes`
    defaults to the v1 model's beat classes, which also drops every
    unlabelled beat (y == 'U').
    """
    keep = np.ones(len(master["y"]), dtype=bool)
    if datasets is not None:
        keep &= np.isin(master["dataset"], datasets)
    if splits is not None:
        keep &= np.isin(master["split"], splits)
    if classes is not None:
        keep &= np.isin(master["y_values"][master["y"]], classes)
    out = {}
    for key, value in master.items():
        if key == "meta" or key.endswith("_values"):
            continue
        if key == "X":
            out[key] = np.asarray(value[keep])    # materialises only the subset
        elif key == "classes":                    # a vocabulary, not one entry per beat
            out[key] = value
        elif f"{key}_values" in master:
            out[key] = master[f"{key}_values"][value[keep]]
        else:
            out[key] = value[keep]
    return out


def patient_overlap(patient: np.ndarray, split: np.ndarray) -> dict:
    """{patient: [splits]} of the patients that sit in more than one split."""
    pairs = np.unique(np.stack([patient, split]), axis=1)
    starts = np.flatnonzero(np.r_[True, pairs[0, 1:] != pairs[0, :-1]])
    sizes = np.diff(np.r_[starts, pairs.shape[1]])
    return {str(pairs[0, s]): [str(x) for x in pairs[1, s:s + n]]
            for s, n in zip(starts, sizes) if n > 1}


def meta(master: dict) -> dict:
    """The build description stored next to the data."""
    return json.loads(str(master["meta"]))
