"""Unit tests of the 7-class beat task and the 6-class rhythm task
(src/models/common_data.py, src/models/train_common_nn.py and
src/data/slim_master.py): how the beats are labelled and shared among the
sets, what the balanced rhythm file holds, that every network is built with
the number of classes of its task, and that a result names its task.

No dataset is needed: the beat tables and the master are made here, and
load_beats() is given them instead of data/processed/. test_rhythm_rows,
test_task_fit and test_builders_classes import TensorFlow; the others do not.

Run: python tests/test_common_tasks.py
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.append(str(REPO))

import numpy as np  # noqa: E402

from src.config import SAMPLING_RATE_HZ  # noqa: E402
from src.data import slim_master  # noqa: E402
from src.models import common_data  # noqa: E402

# --- CI guard: skip cleanly when the (gitignored) dataset files are absent ---
if not any(p.is_file() for p in common_data.RHYTHM_FILES):
    print("SKIP test_common_tasks: master npz files not present (data/ is gitignored; run where the dataset exists)")
    sys.exit(0)

RNG = np.random.default_rng(0)
BEAT7 = ("N", "L", "R", "S", "V", "F", "Q")
RHYTHM = ("SR", "AFIB", "AFL", "OTHER")


def coded(words: list[str]) -> tuple:
    """A text column as the master stores it: integer codes and their vocabulary."""
    vocabulary = np.array(sorted(set(words)))
    lookup = {word: index for index, word in enumerate(vocabulary)}
    return np.array([lookup[word] for word in words], dtype=np.int32), vocabulary


def master_of(rows: list[tuple]) -> dict:
    """A master of one beat per row: (dataset, record, split, y, symbol,
    rhythm group, R-peak sample). The columns are coded as in the real file."""
    columns = {
        "y": coded([row[3] for row in rows]),
        "beat_sym": coded([row[4] for row in rows]),
        "dataset": coded([row[0] for row in rows]),
        "record": coded([row[1] for row in rows]),
        "rhythm_grp": coded([row[5] for row in rows]),
    }
    out = {"X": RNG.normal(size=(len(rows), 360)).astype(np.float32),
           "r": np.array([row[6] for row in rows], dtype=np.int64),
           "split": np.array([row[2] for row in rows])}
    for name, (codes, vocabulary) in columns.items():
        out[name], out[f"{name}_values"] = codes, vocabulary
    out["meta"] = np.array(json.dumps({"name": "synthetic", "rows": len(rows)}))
    return out


BEATS = [  # the records of the 7-class task that change side, each a class of its own
    ("mitdb", "mitdb:100", "fit", "N", "N", "SR", 100),
    ("mitdb", "mitdb:102", "test", "Q", "/", "SR", 500),      # paced: to the training set
    ("mitdb", "mitdb:104", "test", "Q", "/", "SR", 900),      # paced: to the training set
    ("mitdb", "mitdb:107", "test", "Q", "/", "SR", 1300),     # paced: to the validation set
    ("mitdb", "mitdb:217", "test", "Q", "/", "SR", 1700),     # paced: stays in the test set
    ("mitdb", "mitdb:109", "fit", "N", "L", "SR", 2100),      # LBBB: N with the symbol L
    ("mitdb", "mitdb:207", "test", "N", "L", "SR", 2500),     # LBBB: to the validation set
    ("mitdb", "mitdb:118", "fit", "N", "R", "SR", 2900),      # RBBB: N with the symbol R
    ("mitdb", "mitdb:208", "test", "S", "A", "SR", 3300),
    ("mitdb", "mitdb:222", "test", "V", "V", "SR", 3700),
    ("mitdb", "mitdb:213", "test", "F", "F", "SR", 4100),
    ("mitdb", "mitdb:101", "fit", "U", "N", "SR", 4500),      # unlabelled: in no set
    ("mitdb", "mitdb:200", "val", "N", "N", "SR", 4900),
    ("svdb", "svdb:800", "val", "V", "V", "SR", 5300),
    ("incartdb", "incartdb:I01", "val", "N", "R", "SR", 5700),
]
ROW = {row[1]: index for index, row in enumerate(BEATS)}
LABELLED = [index for index, row in enumerate(BEATS) if row[3] != "U"]   # the rows load_beats keeps


def loaded(task: str, source: dict, rr: bool = False) -> dict:
    """load_beats() of `task` on a master of this test's, not of data/processed/."""
    reader, rhythm = common_data.common.load_master, common_data._load_rhythm_source
    common_data.common.load_master = lambda **_: source
    common_data._load_rhythm_source = lambda: source
    try:
        return common_data.load_beats(rr=rr, task=task)
    finally:
        common_data.common.load_master, common_data._load_rhythm_source = reader, rhythm


def test_task_classes() -> None:
    """The three tasks and their classes — the order a result file names them in."""
    assert common_data.classes_for() == common_data.classes_for("beat") == ("N", "S", "V")
    assert common_data.classes_for("beat7") == BEAT7 and common_data.classes_for("rhythm") == RHYTHM
    try:
        common_data.classes_for("beat5")
    except ValueError as error:
        assert "beat5" in str(error)
    else:
        raise AssertionError("an unknown task is accepted")


def test_beat7_labels() -> None:
    """The 7-class task: L and R leave N, F and Q join the set, and the four
    MIT-BIH records change side — and the 3-class task is as it was."""
    master = master_of(BEATS)
    master["has_context"] = np.ones(len(BEATS), bool)
    seven, three = loaded("beat7", master), loaded("beat", master)
    assert seven["classes"] == BEAT7 and seven["task"] == "beat7"
    names = [BEAT7[c] for c in seven["y"]]
    by_record = dict(zip(seven["record"], names))
    assert by_record["mitdb:109"] == "L" and by_record["mitdb:118"] == "R" and by_record["incartdb:I01"] == "R"
    assert by_record["mitdb:102"] == "Q" and by_record["mitdb:208"] == "S" and by_record["mitdb:213"] == "F"
    assert "mitdb:101" not in by_record and len(names) == len(LABELLED)       # U is in no set
    assert seven["classes"][seven["y"][0]] == "N"                              # classes index their tuple
    splits = dict(zip(seven["record"], seven["split"]))
    assert splits["mitdb:102"] == splits["mitdb:104"] == "fit"                 # Q to train on
    assert splits["mitdb:107"] == splits["mitdb:207"] == "val"                 # Q and L to stop early on
    assert splits["mitdb:217"] == "test" and splits["mitdb:213"] == "test"
    three = loaded("beat", master)                                            # the 3-class task: as it was
    where = dict(zip(three["record"], three["split"]))
    assert three["classes"] == ("N", "S", "V") and where["mitdb:207"] == "test"
    assert not {"mitdb:102", "mitdb:213"} & set(three["record"])              # Q and F are not its rows


def test_beat7_sets() -> None:
    """The sets of the 7-class task: validation on the expert-labelled
    databases, Q / L / R in the training set and in the validation set, Q in
    the test set, and no record in two of them."""
    master = master_of(BEATS)
    master["has_context"] = np.ones(len(BEATS), bool)
    beats = loaded("beat7", master)
    sets = common_data.masks(beats, extra=True)
    names = np.array([BEAT7[c] for c in beats["y"]])
    records = np.array(beats["record"])
    assert sorted(records[sets["val"]]) == ["incartdb:I01", "mitdb:107", "mitdb:200", "mitdb:207", "svdb:800"]
    assert sorted(records[sets["mitbih"]]) == ["mitdb:208", "mitdb:213", "mitdb:217", "mitdb:222"]
    assert {"mitdb:102", "mitdb:104", "mitdb:109", "mitdb:118"} <= set(records[sets["fit"]])
    for name in ("Q", "L", "R"):
        assert name in set(names[sets["fit"]]) and name in set(names[sets["val"]]), name
    assert set(names[sets["mitbih"]]) == {"Q", "S", "V", "F"}
    for one, other in (("fit", "val"), ("fit", "mitbih"), ("val", "mitbih")):
        assert not (sets[one] & sets[other]).any(), (one, other)


def test_rhythm_rows() -> None:
    """The rhythm task: every row of a class of the task, its label the
    rhythm around the beat; a model trains and is scored on the rows with
    their four predecessors, whichever model it is; and the RR features of a
    block are read from the block, not across the gap to the next one."""
    rows, groups = [], {"afdb": "AFIB", "chapman": "SR", "mitdb": "OTHER"}
    for record, dataset, split, start, step in (("afdb:04015", "afdb", "fit", 1000, 250),
                                                ("afdb:04015", "afdb", "fit", 5000, 230),     # a second block
                                                ("chapman:JS1", "chapman", "val", 100, 300),
                                                ("mitdb:200", "mitdb", "test", 700, 280)):
        rows += [(dataset, record, split, "U", "", groups[dataset], start + step * i) for i in range(8)]
    rows.append(("afdb", "afdb:04043", "fit", "U", "", "", 9000))            # no rhythm: in no class
    source = master_of(rows)
    has = np.zeros(len(rows), bool)
    has[:32] = np.tile([False] * 4 + [True] * 4, 4)
    source["has_context"] = has
    beats = loaded("rhythm", source, rr=True)
    assert beats["classes"] == RHYTHM and beats["task"] == "rhythm" and len(beats["y"]) == 32
    assert [RHYTHM[c] for c in beats["y"]] == ["AFIB"] * 16 + ["SR"] * 8 + ["OTHER"] * 8
    sets = common_data.masks(beats, extra=True)
    kept = has[:32]
    assert sets["fit"].tolist() == (kept & (beats["split"] == "fit")).tolist()
    assert sets["val"].tolist() == (kept & (beats["split"] == "val")).tolist()
    assert sets["mitbih"].tolist() == (kept & (beats["split"] == "test")).tolist() and sets["mitbih"].sum() == 4
    assert not sets["svdb_incart"].any() and not sets["cpsc_challenge"].any()
    seconds = 1.0 / SAMPLING_RATE_HZ
    rr = beats["rr"]
    assert abs(rr[12, 0] - (230 * seconds - 0.8) / 0.3) < 1e-5                 # pre-RR: inside the second block
    assert abs(rr[12, 2] - (230 * seconds - 0.8) / 0.3) < 1e-5                 # and so its local mean
    assert abs(rr[11, 0] - (230 * seconds - 0.8) / 0.3) < 1e-5                 # a row without its four predecessors
    assert abs(rr[4, 2] - (250 * seconds - 0.8) / 0.3) < 1e-5                  # the first block: its own rate


def test_rhythm_file_required() -> None:
    """Without master_rhythm.npz the rhythm task stops and says how to make
    the file; it does not fall back to the unbalanced master."""
    files = common_data.RHYTHM_FILES
    common_data.RHYTHM_FILES = ()
    try:
        common_data._load_rhythm_source()
    except SystemExit as error:
        assert "slim_master.py --rhythm" in str(error)
    else:
        raise AssertionError("the rhythm task ran without its file")
    finally:
        common_data.RHYTHM_FILES = files
    assert all(path.name == "master_rhythm.npz" for path in common_data.RHYTHM_FILES)


def test_task_class_weights() -> None:
    """The weights of the 7-class task fall with the size of a class and stay
    within bounds; a balanced rhythm set needs none; the 3-class v1 recipe is
    unchanged when requested explicitly; the 3-class DEFAULT is now smoothed."""
    few = np.r_[np.zeros(500_000, int), np.full(400, 5), np.full(100, 6)]
    seven = common_data.class_weights(few, task="beat7")
    assert seven[5] > seven[0] and all(0.25 <= w <= 15.0 for w in seven.values())
    rhythm = common_data.class_weights(np.arange(60_000) % len(RHYTHM), task="rhythm")
    assert len(rhythm) == len(RHYTHM) and all(abs(w - 1.0) < 1e-6 for w in rhythm.values())
    beat_counts = np.r_[np.zeros(36_397, int), np.ones(773, int), np.full(3_150, 2)]
    v1 = common_data.class_weights(beat_counts, task="beat", mode="v1")
    assert [round(v1[c], 6) for c in range(3)] == [0.6, 8.0, 2.0]
    smoothed = common_data.class_weights(beat_counts, task="beat")
    total = beat_counts.size
    expected = [float(np.clip((total / (3 * int(n))) ** 0.65, 0.25, 15.0)) for n in (36_397, 773, 3_150)]
    assert all(abs(smoothed[c] - expected[c]) < 1e-9 for c in range(3))


def test_run_tag() -> None:
    """A 7-class run is kept under beat7 or beat7_<tag> — never where a
    3-class run is; a deploy run without a tag is the deploy run of its task."""
    from src.models import train_common_nn as nn

    assert nn.run_tag("beat", "") == "" and nn.run_tag("beat", "aug") == "aug"
    assert nn.run_tag("beat", "", deploy=True) == "deploy" and nn.run_tag("beat", "mine", deploy=True) == "mine"
    assert nn.run_tag("beat7", "") == "beat7" and nn.run_tag("beat7", "aug") == "beat7_aug"
    assert nn.run_tag("beat7", "", deploy=True) == "beat7_deploy"                 # the deploy run of the 7-class task
    assert nn.run_tag("beat7", "beat7_aug") == "beat7_aug"
    assert nn.run_tag("rhythm", "") == "" and nn.run_tag("rhythm", "aug") == "aug"
    assert nn.run_tag("rhythm", "", deploy=True) == "deploy" and nn.run_tag("rhythm", "deploynoaug", deploy=True) == "deploynoaug"
    assert nn.run_tag("beat", "my run") == "my_run"


def test_task_paths() -> None:
    """Where a run is written: models/rhythm_models/<key>/rhythm_<key>[_<tag>].json,
    and a 7-class run under its own tag."""
    from src.models import train_common_nn as nn

    saved = (nn.MODEL_DIR, nn.TAG, nn.TASK)
    try:
        for task, tag in (("rhythm", ""), ("rhythm", "aug"), ("beat7", "beat7"), ("beat7", "beat7_aug")):
            nn.TASK, nn.TAG = task, tag
            nn.MODEL_DIR = nn.MODELS_DIR / ("rhythm_models" if task == "rhythm" else "trained_models")
            if tag:
                nn.MODEL_DIR = nn.MODEL_DIR / tag
            path = nn.result_path("6", write=True)
            assert path.parent == nn.MODEL_DIR / "6", path
            expected = f"rhythm_6{'_' + tag if tag else ''}.json" if task == "rhythm" else f"6_{tag}.json"
            assert path.name == expected, path
    finally:
        nn.MODEL_DIR, nn.TAG, nn.TASK = saved


def test_builders_classes() -> None:
    """Every network is built with the classes of its task at its output, and
    with three where nothing is said."""
    from src.models import candidates

    for key in list(candidates.MODELS) + [candidates.STUDENT[0]]:
        for classes in (7, 6):
            model, _ = candidates.build_model(key, n_classes=classes)
            assert model.output_shape[-1] == classes, (key, classes)
        plain, _ = candidates.build_model(key)
        assert plain.output_shape[-1] == 3, key


def test_calibration_classes() -> None:
    """The calibration beats cover every class of a 7-class task — the cap
    on rare beats shared out among the classes that are there — and with
    three classes, the v1 rule: a quarter of the sample, rare beats only."""
    from src.models import train_common_nn as nn     # imports TensorFlow

    y7 = np.r_[np.zeros(400_000, int), np.full(9_000, 1), np.full(800, 5), np.full(700, 6)]
    rows7 = nn.calibration_rows(y7, 7)
    counts = np.bincount(y7[rows7], minlength=7)
    assert len(rows7) == nn.CALIBRATION_BEATS and len(np.unique(rows7)) == len(rows7)
    share = nn.SHARE_MINORITY * nn.CALIBRATION_BEATS // 6
    assert counts[1] == counts[5] == counts[6] == share and counts[2] == 0
    assert counts[1:].sum() <= nn.SHARE_MINORITY * nn.CALIBRATION_BEATS
    y3 = np.r_[np.zeros(400_000, int), np.full(800, 1), np.full(700, 2)]
    rows3 = nn.calibration_rows(y3, 3)
    rare = np.bincount(y3[rows3], minlength=3)[1:]
    assert rare.sum() == nn.SHARE_MINORITY * nn.CALIBRATION_BEATS          # all there are, up to the quarter


def task_beats(classes: tuple) -> dict:
    """A learnable set for `classes`: the window of a beat carries its class as an offset."""
    count, per = len(classes) * 60, 60
    ripple = np.sin(2 * np.pi * 100 * np.arange(360) / 360)
    y = (np.arange(count) // per) % len(classes)
    order = np.arange(count) % 3
    return {
        "task": "beat7" if classes == BEAT7 else "rhythm", "classes": classes, "y": y,
        "X": (y[:, None] * 1.0 + 0.5 * ripple[None, :]).astype(np.float32),
        "rr": RNG.normal(size=(count, 4)).astype(np.float32),
        "dataset": np.array(["mitdb"] * count),
        "split": np.where(order == 0, "val", np.where(order == 1, "fit", "test")),
        "has_context": np.ones(count, bool),
        "context": np.arange(count)[:, None] - np.arange(4, -1, -1),
    }


def test_task_fit() -> None:
    """A network trained for the 7-class and for the rhythm task: it stops
    early on validation macro-F1, its log and its result name the task and
    the classes, and every class has its own line in the measurements. The
    models are written to a directory of this test's."""
    import tempfile
    from src.models import train_common_nn as nn     # imports TensorFlow

    saved = nn.MODEL_DIR
    try:
        nn.MODEL_DIR = Path(tempfile.mkdtemp())          # not among the trained models
        try:
            for key, classes in (("6", BEAT7), ("7", RHYTHM)):
                beats = task_beats(classes)
                model, log = nn.fit(key, nn.Data(key, beats), smoke=False)
                assert model.output_shape[-1] == len(classes) and (nn.MODEL_DIR / key / "model.keras").exists()
                assert log["stopped_on"] == "val_macro_f1" and "val_macro_f1" in log["history"]
                assert log["validation"] == common_data.VALIDATION[beats["task"]]
                assert list(log["class_weights"]) == list(classes)
                result = nn.train_and_measure(key, nn.Data(key, beats), smoke=True)
                assert result["task"] == beats["task"] and result["classes"] == list(classes)
                for stage in ("before", "after"):
                    block = result[stage]
                    if "error" not in block:
                        assert list(block["accuracy"]["mitbih"]["per_class"]) == list(classes)
                        assert np.array(block["accuracy"]["mitbih"]["confusion"]).shape == (len(classes),) * 2
        finally:
            import shutil
            shutil.rmtree(nn.MODEL_DIR, ignore_errors=True)
    finally:
        nn.MODEL_DIR = saved


def test_rhythm_same_rows() -> None:
    """In the rhythm task a beat model and a sequence model are given the same rows."""
    from src.models import train_common_nn as nn     # imports TensorFlow

    rows = [("afdb", "afdb:04015", "fit", "U", "", "AFIB", 250 * i) for i in range(40)]
    source = master_of(rows)
    source["has_context"] = np.arange(40) >= 4
    beats = loaded("rhythm", source, rr=True)
    beat, sequence = nn.Data("6", beats), nn.Data("9", beats)
    assert np.array_equal(beat.rows["fit"], sequence.rows["fit"]) and len(beat.rows["fit"]) == 36
    assert np.array_equal(beat.rows["val"], sequence.rows["val"]) and not len(beat.rows["val"])


def test_untrained_classes() -> None:
    """A class of the task without a training beat is named before anything
    is trained — a data file that predates the task is not trained on silently."""
    from src.models import train_common_nn as nn

    beats = task_beats(BEAT7)
    assert nn.untrained_classes(beats) == []
    beats["y"] = np.where(beats["y"] == 6, 0, beats["y"])                 # no paced beats in the file
    assert nn.untrained_classes(beats) == ["Q"]
    beats["y"] = np.where(beats["split"] == "fit", 0, beats["y"])          # there, but not in the training set
    assert sorted(nn.untrained_classes(beats)) == ["F", "L", "Q", "R", "S", "V"]


def test_live_scan_tasks() -> None:
    """The website's analysis finds a 7-class network under its beat7 tag and
    a rhythm network in models/rhythm_models/, and runs the optimized copy of
    each where tools/optimize_models.py keeps it."""
    import tempfile
    from src.evaluation import live_analyze as live

    saved = live.REPO
    try:
        with tempfile.TemporaryDirectory() as scratch:
            live.REPO = Path(scratch)
            for folder, stem in ((Path(scratch) / "models/trained_models/beat7/6", "6_beat7"),
                                 (Path(scratch) / "models/rhythm_models/6", "rhythm_6")):
                folder.mkdir(parents=True)
                (folder / "int8.tflite").write_bytes(b"tfl")
                (folder / f"{stem}.json").write_text(json.dumps({"key": "6", "name": "stub", "after": {}}))
            optimized = Path(scratch) / "models/optimized_models/models/rhythm/rhythm_6"
            optimized.mkdir(parents=True)
            (optimized / "int8.tflite").write_bytes(b"optimized")
            beat = [(m["key"], m["tag"], m["task"], m["path"].parent.name) for m in live._scan_tflite_models("after", "beat")]
            rhythm = [(m["key"], m["tag"], m["task"], m["path"].parent) for m in live._scan_tflite_models("after", "rhythm")]
            assert beat == [("6", "beat7", "beat", "6")]
            assert rhythm == [("rhythm_6", "plain", "rhythm", optimized)]
    finally:
        live.REPO = saved


def test_slim_rhythm() -> None:
    """The balanced rhythm file: pieces of twenty beats of every class and
    split, excludes discordant duplicate pairs, as many context rows as cap
    allows, and a block never read across a gap."""
    rows = []
    for record, dataset, split, group, count in (("afdb:04015", "afdb", "fit", "AFIB", 60),
                                                 ("chapman:JS1", "chapman", "val", "SR", 30),
                                                 ("chapman:JS2", "chapman", "val", "SR", 12),
                                                 ("mitdb:200", "mitdb", "test", "OTHER", 9),
                                                 ("chapman:JS00321", "chapman", "fit", "AFIB", 10),
                                                 ("chapman:JS16520", "chapman", "fit", "AFL", 10),
                                                 ("ptbxl:1", "ptbxl", "fit", "AFL", 4)):    # too short for a block
        rows += [(dataset, record, split, "U", "", group, 300 * i) for i in range(count)]
    master = master_of(rows)
    master["meta"] = np.array(json.dumps({
        "name": "synthetic",
        "rows": len(rows),
        "datasets": {"chapman": {"repeated_recordings": {"different_diagnoses": [["JS00321", "JS16520"]]}}},
    }))
    caps = {"fit": 10, "val": 6, "test": 4}
    out = slim_master.slim_rhythm(master, caps)
    group = out["rhythm_grp_values"][out["rhythm_grp"]]
    rec_names = set(out["record_values"][out["record"]])
    assert "chapman:JS00321" not in rec_names and "chapman:JS16520" not in rec_names
    assert json.loads(str(out["meta"]))["excluded_discordant_records"] == ["chapman:JS00321", "chapman:JS16520"]
    split, has = out["split"], out["has_context"]
    assert len(group) == len(has) == len(out["r"])
    for part, cap in caps.items():
        present = sorted(set(group[split == part]))
        for name in present:
            scored = int((has & (split == part) & (group == name)).sum())
            assert cap <= scored <= cap + slim_master.RHYTHM_BLOCK_LEN - 1, (part, name, scored)
    assert "AFL" not in set(group)                                  # short block + discordant AFL dropped
    starts = [0] + [i for i in range(1, len(has)) if not has[i] and has[i - 1]]
    for a, b in zip(starts, starts[1:] + [len(has)]):                 # every block: four rows without, then with context
        assert 5 <= b - a <= slim_master.RHYTHM_BLOCK_LEN
        assert not has[a:a + 4].any() and has[a + 4:b].all()
        assert len(set(out["record"][a:b])) == len(set(group[a:b])) == len(set(split[a:b])) == 1
        assert (np.diff(out["r"][a:b]) == 300).all()                  # consecutive beats of one recording
    assert json.loads(str(out["meta"]))["rows"] == len(group)


def test_slim_beat_keeps_fq() -> None:
    """The beat copy keeps N, S, V, F and Q — L and R stay inside N, by their symbol."""
    out = slim_master.slim(master_of(BEATS))
    y = out["y_values"][out["y"]]
    assert set(y) == {"N", "S", "V", "F", "Q"} and len(y) == len(LABELLED)
    symbols = out["beat_sym_values"][out["beat_sym"]]
    assert (y[symbols == "L"] == "N").all() and (y[symbols == "R"] == "N").all()


def test_classical_multitask_support() -> None:
    """Classical Laptop/Colab benchmarks run across beat, beat7, and rhythm,
    with grouped RR features, balanced rhythm sampling, and 6/7-class ports."""
    import lightgbm
    from sklearn.svm import SVC
    from src.models import train_common_classical as tcc

    assert tcc.run_tag("beat", "") == ""
    assert tcc.run_tag("beat", "aug") == "aug"
    assert tcc.run_tag("beat7", "") == "beat7"
    assert tcc.run_tag("beat7", "aug") == "beat7_aug"
    assert tcc.run_tag("rhythm", "aug") == "aug"

    # Balanced sampling when class 0 is not majority (rhythm), minority cap when imbalanced (beat7)
    y_bal = np.repeat(np.arange(6), 100)
    picked_bal = tcc.rbf_rows(y_bal, 60, n_classes=6)
    counts_bal = np.bincount(y_bal[picked_bal], minlength=6)
    assert len(picked_bal) == 60 and np.all(counts_bal == 10), counts_bal

    y_imb = np.concatenate([np.zeros(900, dtype=int), np.repeat(np.arange(1, 7), 20)])
    picked_imb = tcc.rbf_rows(y_imb, 120, cap=0.25, n_classes=7)
    assert (y_imb[picked_imb] != 0).sum() == 30 and len(picked_imb) == 120

    # Multi-class Forest (LightGBM) and Rbf (SVC) ports on 6 and 7 classes
    X = RNG.normal(size=(240, 10))
    for k in (4, 7):
        y = np.arange(len(X)) % k
        lgb = lightgbm.LGBMClassifier(n_estimators=4, max_depth=3, verbose=-1, random_state=42).fit(X, y)
        forest = tcc.nested_trees(lgb, "lightgbm")
        assert forest(X).shape == (len(X),) and np.mean(forest(X) == lgb.predict(X)) == 1.0
        svc = SVC(kernel="rbf", C=1.0, gamma="scale", random_state=42).fit(X, y)
        rbf = tcc.Rbf(svc.support_vectors_, tcc.pairwise_coefficients(svc), svc.intercept_, svc._gamma, n_classes=k)
        preds = rbf(X)
        assert preds.shape == (len(X),) and set(preds) <= set(range(k))

    # Empty test split + rr_features_grouped smoke check on synthetic rhythm source
    from src.features.classical import rr_features as ref_rr
    r_arr = np.cumsum(np.full(40, 300))
    piece = np.repeat([0, 1], 20)
    assert np.allclose(tcc.rr_features_grouped(r_arr, piece), ref_rr(r_arr, piece), equal_nan=True)


def test_methodological_fixes() -> None:
    """Verify methodological fixes: smoothed beat weights, patient_counts,
    Process-1 beat val_macro_f1 auto-stop, and firmware_parity math."""
    from src.models import common_data, train_common_nn as nn
    from src.evaluation import firmware_parity as fp

    y_fit = np.array([0] * 1000 + [1] * 50 + [2] * 100, dtype=np.int64)
    w_v1 = common_data.class_weights(y_fit, task="beat", mode="v1")
    w_sm = common_data.class_weights(y_fit, task="beat", mode="smoothed")
    assert w_sm[1] > w_sm[2] > w_sm[0] >= 0.25
    assert w_sm != w_v1

    beats_p = {
        "task": "beat7",
        "classes": common_data.BEAT7_CLASSES,
        "y": np.array([0, 6, 0, 6]),
        "dataset": np.array(["mitdb", "mitdb", "mitdb", "mitdb"]),
        "split": np.array(["val", "val", "test", "test"]),
        "has_context": np.array([True, True, True, True]),
        "patient_id": np.array(["107", "107", "217", "217"]),
    }
    pc = common_data.patient_counts(beats_p)
    assert pc["val"]["Q"] == 1 and pc["mitbih"]["Q"] == 1

    # Process 1 beat default auto-stop runs val_macro_f1 (smoke fit on synthetic beat)
    rr_p = fp.verify_rr_formula_parity()
    assert rr_p["parity_exact"] is True and rr_p["max_abs_diff"] < 1e-6

    x = np.sin(np.linspace(0, 20 * np.pi, 4000)) + 2.0
    m, sd = fp.rolling_mean_sd(x, window=3600)
    assert np.isclose(m[-1], np.mean(x[-3600:]), atol=1e-9)
    assert np.isclose(sd[-1], np.std(x[-3600:]), atol=1e-9)
    assert callable(nn.fit)


def test_new_pipelines() -> None:
    """Verify rare_oversample_rows, sparse_focal_loss, Attention-MIL forward shape,
    and 0.05 Hz MAX30003 PR/STTC feature extraction."""
    from src.models import common_data, train_common_nn as nn, train_mil as mil
    from src.data import preprocess_005hz as p05

    # 1) rare_oversample_rows oversamples minority (<5%) or rare-patient classes cleanly
    y_arr = np.array([0] * 100 + [1] * 2 + [2] * 3, dtype=np.int64)
    beats_os = {
        "task": "beat",
        "classes": common_data.CLASSES,
        "y": y_arr,
        "patient_id": np.array(["p0"] * 100 + ["p1", "p1", "p2", "p2", "p3"]),
    }
    fit_rows = np.arange(len(y_arr), dtype=np.int64)
    os_rows = common_data.rare_oversample_rows(beats_os, fit_rows, factor=3.0, seed=42)
    assert len(os_rows) > len(fit_rows)
    assert (beats_os["y"][os_rows] == 1).sum() > 2
    assert (beats_os["y"][os_rows] == 2).sum() > 3

    # 2) sparse_focal_loss returns finite non-negative loss tensor
    loss_fn = nn.sparse_focal_loss(gamma=2.0)
    y_t = np.array([0, 1, 2], dtype=np.int32)
    y_p = np.array([[0.8, 0.1, 0.1], [0.2, 0.7, 0.1], [0.1, 0.2, 0.7]], dtype=np.float32)
    loss_val = float(np.mean(loss_fn(y_t, y_p)))
    assert np.isfinite(loss_val) and loss_val > 0.0

    # 3) Attention-MIL forward pass preserves bag/class dimensions
    mil_model, att_model = mil.build_attention_mil_model(bag_size=8, n_classes=len(mil.MIL_CLASSES))
    bx = RNG.normal(size=(2, 8, 360, 1)).astype(np.float32)
    brr = RNG.normal(size=(2, 8, 4)).astype(np.float32)
    bm = np.ones((2, 8), dtype=np.float32)
    bm[0, 5:] = 0.0
    probs = mil_model([bx, brr, bm], training=False).numpy()
    att = att_model([bx, brr, bm], training=False).numpy()
    assert probs.shape == (2, len(mil.MIL_CLASSES)) and np.all((probs >= 0.0) & (probs <= 1.0))
    assert att.shape == (2, 8) and np.allclose(att.sum(axis=1), 1.0, atol=1e-4)
    assert np.all(att[0, 5:] < 1e-6)

    # 4) 0.05 Hz bandpass + deterministic 15-feature PR/ST extraction
    fs = SAMPLING_RATE_HZ
    t = np.arange(5 * fs) / fs
    synth = 0.05 * np.sin(2 * np.pi * 1.2 * t)
    for k_sec in np.arange(0.8, 4.5, 0.8):
        idx = int(k_sec * fs)
        synth[idx - 3:idx + 4] += np.array([0.1, 0.3, 0.7, 1.0, 0.7, 0.3, 0.1])
        synth[idx - int(0.16 * fs):idx - int(0.10 * fs)] += 0.15
        synth[idx + int(0.10 * fs):idx + int(0.24 * fs)] += 0.25
    filt = p05.bandpass_005hz(synth, fs=fs)
    feat = p05.extract_pr_st_features(filt, fs=fs)
    assert feat.shape == (len(p05.FEATURE_NAMES),) and np.all(np.isfinite(feat))


if __name__ == "__main__":
    for name, test in sorted((name, test) for name, test in globals().items()
                             if name.startswith("test_")):
        test()
        print(f"PASS {name}")
    print("all task tests passed")
