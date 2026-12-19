"""Training views of data/processed/master_common.npz for the model comparison.

train_common_nn.py and train_common_classical.py read the common dataset
through this module, so every model sees the same beats, the same splits and
the same evaluation sets:

    fit        every N / S / V beat of the fit split: MIT-BIH DS1 without its
               four early-stopping records, the confirmed-normal beats of
               PTB-XL and Chapman, and — since the eight-database build — the
               expert-labelled beats of SVDB and INCART
    val        the four MIT-BIH early-stopping records of v1 (215, 220, 223,
               230), so early stopping is decided on the same beats as in v1
    test A     the MIT-BIH test beats of v1 (DS2 + records 102/104/107/217)
    test B     test A plus the confirmed-normal test beats of PTB-XL and
               Chapman — the four databases of the first build and no other,
               so the scores of the models already trained on that build stay
               comparable
    test C     the expert-labelled test beats of SVDB and INCART: S and V
               beats of other hospitals
    test D     the confirmed-normal test beats of CPSC 2018 and Challenge 2017
               — two more hospitals, and a handheld recorder

Tests C and D are what `masks(beats, extra=True)` adds. TESTS names the four
sets every training and report script scores since the eight-database build;
a result file written for the four-database build holds the first two only.

The validation set has two sizes. The comparison runs (the plain one and
every --tag run of train_common_nn.py) stop early on the accuracy of the
four MIT-BIH records alone, as v1 did — 10,250 beats, 170 of them S. A
--deploy run asks for masks(..., deploy=True): the validation split of SVDB
is added, 28,411 beats with 1,013 S and 1,400 V, and early stopping watches
macro-F1 on them. The SVDB records are in no training set and in no test
set, and their patients are in neither: they were left unused before. The
training and test sets are the same in both.

The sequence models (CNN + GRU, Transformer) classify a beat from CONTEXT = 5
consecutive beats. Every model, beat models included, is therefore scored on
the beats that have those four predecessors inside their record: the first
four beats of each record are left out of the test sets. Test A and test B
hold S and V beats from MIT-BIH alone; the S and V beats of SVDB and INCART
are in the fit split and in test C.

Class weights: v1 trained with {N: 0.6, S: 8, V: 2} on 36,397 / 773 / 3,150
beats. The common dataset adds beats of every class, so class_weights() gives
every class the share of the training loss it had in v1: a weight of
v1_weight * v1_count / count, i.e. the v1 weights themselves as long as the
counts are the v1 counts, and smaller ones once the class has grown.

Three tasks share this module — `--task` of the training scripts — and a
result file says which one it belongs to ("task" and "classes"):

    beat      N / S / V: the sets above
    beat7     the rows of beat plus the F and Q beats, the L beats of MIT-BIH
              (LBBB) and the R beats of MIT-BIH and INCART (RBBB) taken out
              of N: N, L, R, S, V, F, Q. Four MIT-BIH records of the test
              split change sides (BEAT7_*_RECORDS), so L, R and Q are in the
              training, validation and test sets — the 3-class sets stay as
              they were
    rhythm    a beat's window and RR features, labelled with the rhythm
              around it: SR, AFIB, AFL, OTHER (orthogonal to BPM rate). The balanced set
              data/processed/master_rhythm.npz (src/data/slim_master.py
              --rhythm) holds pieces of twenty beats of every class, and a
              model classifies each beat that has its four predecessors; the
              rhythm of a recording is read from the mean of its beats
"""
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_PROCESSED_DIR  # noqa: E402
from src.data import common  # noqa: E402

CLASSES = ("N", "S", "V")
BEAT7_CLASSES = ("N", "L", "R", "S", "V", "F", "Q")
RHYTHM_CLASSES = ("SR", "AFIB", "AFL", "OTHER")
TASK_CLASSES = {"beat": CLASSES, "beat7": BEAT7_CLASSES, "rhythm": RHYTHM_CLASSES}

CONTEXT = 5                       # a sequence model sees the beat and the 4 before it
V1_WEIGHTS = (0.6, 8.0, 2.0)      # class weights of the v1 recipe, ...
V1_COUNTS = (36_397, 773, 3_150)  # ... and the N / S / V beat counts it was tuned on
TESTS = ("mitbih", "common", "svdb_incart", "cpsc_challenge")   # tests A, B, C and D
TEST_LABELS = {"fit": "training", "val": "validation", "mitbih": "test A", "common": "test B",
               "svdb_incart": "test C", "cpsc_challenge": "test D"}
ORIGINAL = ("mitdb", "ptbxl", "chapman", "afdb")     # the databases of the first build
EXTRA_SETS = {"svdb_incart": ("svdb", "incartdb"),   # test C
              "cpsc_challenge": ("cpsc2018", "challenge2017")}   # test D
VALIDATION = {
    "plain": "the four MIT-BIH records 215 / 220 / 223 / 230 plus SVDB val (28,411 beats)",
    "deploy": "those MIT-BIH records and the validation records of SVDB",
    "beat7": "MIT-BIH val + paced/LBBB (107, 207) + SVDB val + INCART val",
    "rhythm": "all rhythm validation records (patient-wise across 8 databases)",
}

# Patient-wise overrides for beat7 ONLY so Q (paced) and L (LBBB) exist in fit, val, AND test
# without changing the v1 3-class (N/S/V) DS1/DS2 benchmark split.
BEAT7_FIT_RECORDS = ("mitdb:102", "mitdb:104")
BEAT7_VAL_RECORDS = ("mitdb:107", "mitdb:207")
BEAT7_TEST_RECORDS = ("mitdb:217",)


def classes_for(task: str = "beat") -> tuple[str, ...]:
    if task not in TASK_CLASSES:
        raise ValueError(f"unknown task {task!r}; choose from {', '.join(TASK_CLASSES)}")
    return TASK_CLASSES[task]


RHYTHM_FILES = (DATA_PROCESSED_DIR / "master_rhythm.npz",                    # where training reads it
                DATA_PROCESSED_DIR.parent / ".cache" / "colab" / "master_rhythm.npz")   # the Colab bundle


def _load_rhythm_source() -> dict:
    """The balanced rhythm set, master_rhythm.npz: from data/processed/, or
    from the folder tools/colab_bundle.sh makes. Without it the task stops.
    The master holds every beat of the six classes too — unbalanced, and
    four times the memory — and a network trained on them would answer a
    different question than the balanced set asks."""
    for path in RHYTHM_FILES:
        if path.is_file():
            with np.load(path, allow_pickle=False) as data:
                return {key: data[key] for key in data.files}
    raise SystemExit("master_rhythm.npz not found. Build it with  python -I src/data/slim_master.py --rhythm "
                     "(tools/colab_bundle.sh does) and upload it to My Drive/cardio_colab/ with the other files.")


def load_beats(rr: bool = True, task: str = "beat") -> dict:
    """Every beat/rhythm row for `task` ('beat', 'beat7', or 'rhythm').

    X (n, 360) float32 windows; r R-peak index; y int class index into classes_for(task);
    dataset / split / record; position of the beat inside its record;
    has_context — four valid predecessors in the same record/block; context (n, CONTEXT).
    """
    cls_tuple = classes_for(task)
    if task == "rhythm":
        raw = _load_rhythm_source()
        sub = common.select(raw, classes=None)
        rgrp = sub["rhythm_grp"]
        keep = np.isin(rgrp, cls_tuple)
        if not np.all(keep):
            sub = {k: (v[keep] if k != "classes" else v) for k, v in sub.items()}
            rgrp = sub["rhythm_grp"]
        y_str = rgrp
    else:
        master = common.load_master(mmap_x=True)
        pick = CLASSES if task == "beat" else ("N", "S", "V", "F", "Q")
        sub = common.select(master, classes=pick)
        if task == "beat7":
            sym = sub["beat_sym"]
            y_str = np.where(sym == "L", "L",
                    np.where(sym == "R", "R",
                    np.where(sub["y"] == "N", "N", sub["y"])))
            sp = sub["split"].copy()
            rec_arr = sub["record"]
            sp[np.isin(rec_arr, BEAT7_FIT_RECORDS)] = "fit"
            sp[np.isin(rec_arr, BEAT7_VAL_RECORDS)] = "val"
            sp[np.isin(rec_arr, BEAT7_TEST_RECORDS)] = "test"
            sub["split"] = sp
        else:
            y_str = sub["y"]

    n = len(sub["r"])
    record = sub["record"]
    starts = np.flatnonzero(np.r_[True, record[1:] != record[:-1]])
    position = np.arange(n) - np.repeat(starts, np.diff(np.r_[starts, n]))
    has_context = sub["has_context"].astype(bool) if "has_context" in sub else (position >= CONTEXT - 1)
    y_lookup = {c: i for i, c in enumerate(cls_tuple)}
    y_idx = np.array([y_lookup[str(c)] for c in y_str], dtype=np.int64)
    beats = {
        "task": task,
        "classes": cls_tuple,
        "X": np.asarray(sub["X"], dtype=np.float32),
        "r": sub["r"],
        "y": y_idx,
        "dataset": sub["dataset"],
        "split": sub["split"],
        "record": record,
        "patient_id": sub.get("patient_id", record),
        "position": position,
        "has_context": has_context,
        "context": np.arange(n)[:, None] - np.arange(CONTEXT - 1, -1, -1),
    }
    if rr:
        from src.models.cnn import rr_feature_matrix  # noqa: E402 — needs TensorFlow
        piece = record                           # RR intervals are read inside a record
        if task == "rhythm":
            # ... and inside a block of it: the rows between two blocks of one
            # record are not in the set, and the gap between them is no RR interval
            new_block = np.r_[True, ~has_context[1:] & has_context[:-1]]
            piece = np.cumsum(np.r_[True, (record[1:] != record[:-1]) | new_block[1:]])
        beats["rr"] = rr_feature_matrix(sub["r"], piece).astype(np.float32)
    return beats


def masks(beats: dict, extra: bool = False, deploy: bool = False, task: str | None = None) -> dict:
    """Row masks of fit / val / tests A-D. Preserves plain/deploy 3-class behavior exactly."""
    task = task or beats.get("task", "beat")
    dataset, split, has = beats["dataset"], beats["split"], beats["has_context"]
    test = (split == "test") & has
    if task == "rhythm":
        # every model of the rhythm task trains and is scored on the same
        # rows: those with their four predecessors, whatever it reads
        usable, held_out = has, split == "val"
    elif task == "beat7":
        usable = True
        held_out = np.isin(dataset, ("mitdb", "svdb", "incartdb")) & (split == "val")
    else:
        usable = True
        held_out = np.isin(dataset, ("mitdb", "svdb")) & (split == "val")
        if deploy:
            held_out |= (dataset == "svdb") & (split == "val")
    out = {
        "fit": (split == "fit") & usable,
        "val": held_out & usable,
        "mitbih": (dataset == "mitdb") & (split == "test") & has,
        "common": test & np.isin(dataset, ORIGINAL),
    }
    if extra:
        out.update({name: test & np.isin(dataset, members)
                    for name, members in EXTRA_SETS.items()})
    return out


def class_weights(y_fit: np.ndarray, task: str = "beat", mode: str = "smoothed") -> dict:
    """{class: weight} for training (`mode`: `smoothed` (default) uses active-fit n_c^-0.65; `v1` preserves the legacy DS1/DS2 minority loss share for reproducing old runs)."""
    cls_tuple = classes_for(task)
    k = len(cls_tuple)
    counts = np.bincount(y_fit, minlength=k)
    if task == "beat" and mode == "v1":
        return {c: V1_WEIGHTS[c] * V1_COUNTS[c] / max(int(counts[c]), 1) for c in range(k)}
    total = float(counts.sum()) or 1.0
    if task == "beat7" or (task == "beat" and mode == "smoothed"):
        # Smoothed inverse frequency prevents rare F/Q or expanded-N classes from skewing gradients
        return {c: float(np.clip((total / (k * max(int(counts[c]), 1))) ** 0.65, 0.25, 15.0)) for c in range(k)}
    return {c: float(np.clip(total / (k * max(int(counts[c]), 1)), 0.25, 5.0)) for c in range(k)}


def patient_counts(beats: dict, extra: bool = True, deploy: bool = False) -> dict:
    """Unique patient counts per split and class (exposes sparse Q/L/R patient support in beat7)."""
    pid_raw = beats.get("patient_id")
    if pid_raw is None:
        pid_raw = beats.get("record")
    if pid_raw is None:
        return {}
    task = beats.get("task", "beat")
    cls_tuple = tuple(beats.get("classes") or classes_for(task))
    pids = np.asarray(pid_raw)
    out = {}
    for name, mask in masks(beats, extra, deploy, task=task).items():
        if not np.any(mask):
            out[name] = {cls: 0 for cls in cls_tuple} | {"patients": 0}
            continue
        row = {"patients": int(len(set(pids[mask])))}
        for ci, cls in enumerate(cls_tuple):
            cm = mask & (beats["y"] == ci)
            row[cls] = int(len(set(pids[cm]))) if np.any(cm) else 0
        out[name] = row
    return out


def describe(beats: dict, extra: bool = True, deploy: bool = False) -> dict:
    """Counts per set and class, for the log and the report."""
    task = beats.get("task", "beat")
    cls_tuple = tuple(beats.get("classes") or classes_for(task))
    out = {}
    for name, mask in masks(beats, extra, deploy, task=task).items():
        counts = np.bincount(beats["y"][mask], minlength=len(cls_tuple))
        out[name] = {cls: int(c) for cls, c in zip(cls_tuple, counts)}
        out[name]["beats"] = int(mask.sum())
    return out


def rare_oversample_rows(beats: dict, fit_rows: np.ndarray, factor: float = 2.0, seed: int = 42) -> np.ndarray:
    """Oversample minority classes (<5% of fit) & rare-patient beats inside `fit` only."""
    if factor <= 1.0 or not len(fit_rows):
        return fit_rows
    rng = np.random.default_rng(seed)
    y_fit = beats["y"][fit_rows]
    cls_tuple = tuple(beats.get("classes") or classes_for(beats.get("task", "beat")))
    counts = np.bincount(y_fit, minlength=len(cls_tuple))
    total = float(counts.sum()) or 1.0
    pid_raw = beats.get("patient_id") if beats.get("patient_id") is not None else beats.get("record")
    pids = np.asarray(pid_raw)[fit_rows] if pid_raw is not None else None

    extra = [fit_rows]
    repeats = int(round(factor)) - 1
    for c in range(len(cls_tuple)):
        cls_pos = np.flatnonzero(y_fit == c)
        if not len(cls_pos):
            continue
        rare_share = (counts[c] / total) < 0.05
        rare_pts = (len(set(pids[cls_pos])) <= 5) if pids is not None else False
        if rare_share or rare_pts:
            # Cap single-class additions at 25% of majority class so RAM stays bounded
            max_add = max(len(cls_pos), int(0.25 * counts.max()))
            n_add = min(max_add, len(cls_pos) * max(repeats, 1))
            extra.append(fit_rows[rng.choice(cls_pos, size=n_add, replace=n_add > len(cls_pos))])
    out = np.concatenate(extra)
    rng.shuffle(out)
    return out


def sequences(X: np.ndarray, context: np.ndarray) -> np.ndarray:
    """(n, CONTEXT, 360) — the windows of every beat's sequence."""
    return X[context]


def print_counts(beats: dict, deploy: bool = False) -> None:
    task = beats.get("task", "beat")
    cls_tuple = tuple(beats.get("classes") or classes_for(task))
    p_counts = patient_counts(beats, deploy=deploy)
    for name, counts in describe(beats, deploy=deploy).items():
        pc = p_counts.get(name, {})
        cols = "   ".join(f"{cls} {counts[cls]:>6,} ({pc.get(cls, 0)}pt)" for cls in cls_tuple)
        print(f"  {name:8s} {counts['beats']:>7,} rows ({pc.get('patients', 0)} pts)   {cols}")
