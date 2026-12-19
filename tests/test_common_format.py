"""Unit tests of the common beat-level format (src/data/common.py).

No database is needed: every case is synthetic. The R-peak rule is checked
against the situations that made it necessary — a T wave taken for a beat, a
beat the inference-time detector missed, a fast rhythm in which that detector
finds nothing, and a paced record in which it marks the pacing spike. The
rules added with the databases SVDB, INCART, CPSC 2018, Challenge 2017 and
NSTDB are checked the same way, and so is the rule for a recording a database
ships twice.

Run: python tests/test_common_format.py
"""
import io
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[1]
sys.path.append(str(REPO))

import numpy as np  # noqa: E402

from src.data import common  # noqa: E402


def peaks(primary=(), check=(), witness=()) -> dict:
    """Peaks of the three detectors of the rule."""
    return {method: np.array(found, dtype=np.int64) for method, found in
            zip(common.PEAK_METHODS, (primary, check, witness))}


def test_combine_peaks() -> None:
    beats = [300, 660, 1020, 1380, 1740]          # one beat every 360 samples
    # all three detectors agree
    assert common.combine_peaks(peaks(beats, beats, beats)).tolist() == beats
    # a T wave 94 samples after every beat: kept out
    twave = sorted(beat + offset for beat in beats for offset in (0, 94))
    assert common.combine_peaks(peaks(twave, beats, beats)).tolist() == beats
    # a beat the check missed leaves a hole of two cycles: kept
    hole = [300, 660, 1380, 1740]
    assert common.combine_peaks(peaks(beats, hole, hole)).tolist() == beats
    assert common.combine_peaks(peaks(beats, beats[:-1], beats[:-1])).tolist() == beats
    # a peak inside a normal cycle that only the witness takes: kept
    extra = sorted(beats + [440])
    assert common.combine_peaks(peaks(extra, beats, extra)).tolist() == extra
    # the check lost the rhythm (fast rates): the leader is trusted alone
    svt = list(range(300, 3300, 110))
    assert common.combine_peaks(peaks(svt, [300, 3100], svt)).tolist() == svt
    # pacing spikes instead of R waves: the check is judging other points
    spikes = [beat - 75 for beat in beats]
    assert common.combine_peaks(peaks(beats, spikes, [beat - 45 for beat in beats])).tolist() == beats
    # degenerate records
    assert common.combine_peaks(peaks([], beats, [])).tolist() == beats
    assert common.combine_peaks(peaks([500], beats, [])).tolist() == [500]
    assert common.combine_peaks(peaks()).tolist() == []


def test_signal_path() -> None:
    for fs, length in ((500, 5000), (250, 2500)):
        signal, scale = common.to_model_rate(np.sin(np.arange(length)), fs)
        assert signal.shape == (3600,) and abs(scale * fs - 360) < 1e-9
    norm = common.zscore(np.arange(720, dtype=float))
    assert abs(norm.mean()) < 1e-9 and abs(norm.std() - 1) < 1e-6

    # a window needs 0.4 s before and 0.6 s after the peak
    X, kept, mask = common.cut_beats(np.arange(1000, dtype=float), [100, 143, 144, 500, 784, 785])
    assert X.shape == (3, common.WINDOW) and X.dtype == np.float32
    assert kept.tolist() == [144, 500, 784] and mask.tolist() == [False, False, True, True, True, False]
    assert np.array_equal(X[1], np.arange(356, 716))


def test_labels() -> None:
    assert common.rhythm_group("SR") == "SR"
    assert common.rhythm_group("SB") == "SR"               # rate is orthogonal to rhythm (Rate Engine handles <60 BPM)
    assert common.rhythm_group("STACH") == "SR"            # sinus tachycardia also folds into SR rhythm morphology
    assert common.rhythm_group("AFIB", "N") == "AFIB"      # the most specific group wins
    assert common.rhythm_group("AF") == "AFL"              # Chapman's AF = atrial flutter
    assert common.rhythm_group("AFLT") == "AFL"            # and PTB-XL's AFLT
    assert common.rhythm_group("SVT", "SB") == "OTHER"     # SVT maps to OTHER, beating SR priority
    assert common.rhythm_group("SA") == "OTHER"
    assert common.rhythm_group() == ""

    # a text column broadcast to every beat must keep its whole text
    X, r, _ = common.cut_beats(common.zscore(np.arange(1000, dtype=float)), [200, 400, 600])
    part = common.make_part(X, r, "mitdb", "100", "100", y="N", rhythm="AFIB", rhythm_grp="AFIB")
    assert len(part) == len(common.PART_FIELDS) and set(part) == set(common.PART_FIELDS)
    assert all(len(value) == 3 for value in part.values())
    assert set(part["label_src"]) == {"none"} and set(part["record"]) == {"mitdb:100"}
    assert set(part["rhythm_grp"]) == {"AFIB"} and set(part["beat_sym"]) == {""}


def test_select() -> None:
    """select() decodes the coded columns and returns one entry per kept beat."""
    master = {
        "X": np.arange(12, dtype=np.float32).reshape(4, 3),
        "y": np.array([1, 0, 1, 2]), "y_values": np.array(["N", "S", "U"]),
        "dataset": np.array(["mitdb", "ptbxl", "mitdb", "afdb"]),
        "split": np.array(["fit", "test", "test", "fit"]),
        "rhythm": np.array([0, 1, 0, 1]), "rhythm_values": np.array(["SR", "AFIB"]),
        "classes": np.array(["N", "S"]),
    }
    sub = common.select(master, datasets=("mitdb", "ptbxl"))     # beats 0 (S), 1 (N), 2 (S)
    assert sub["y"].tolist() == ["S", "N", "S"] and sub["X"].shape == (3, 3)
    assert sub["rhythm"].tolist() == ["SR", "AFIB", "SR"] and "rhythm_values" not in sub
    assert sub["classes"].tolist() == ["N", "S"]
    everything = common.select(master, classes=None, splits=("fit",))
    assert everything["y"].tolist() == ["S", "U"]                # beats 0 and 3


def test_rhythm_annotations() -> None:
    """Rhythm notes of an .atr file, resolved per beat as MIT-BIH does it."""
    ann = SimpleNamespace(sample=[100, 400, 700, 800, 1100], aux_note=["(AFIB\x00", "", "(N\x00", "(VT", ""])
    marks, codes = common.rhythm_markers(ann)
    assert marks.tolist() == [100, 700, 800] and codes == ["AFIB", "N", "VT"]
    r = np.array([50, 120, 500, 750, 1200])
    assert common.beat_rhythm(marks, codes, r).tolist() == ["", "AFIB", "AFIB", "N", "VT"]
    empty, none = common.rhythm_markers(SimpleNamespace(sample=[1], aux_note=["", "+ note"]))
    assert empty.tolist() == [] and none == []
    assert common.beat_rhythm(empty, none, r).tolist() == [""] * 5
    # a record resampled to 360 Hz carries its marks to the same scale as its beats
    scaled = np.round(marks[1:] * 45 / 16).astype(np.int64)        # 128 -> 360 Hz
    beats = np.round(r[2:] * 45 / 16).astype(np.int64)
    assert common.beat_rhythm(scaled, codes[1:], beats).tolist() == ["", "N", "VT"]
    # the codes of the newer databases
    assert common.rhythm_group("PREX") == "OTHER"      # INCART: pre-excitation
    assert common.rhythm_group("WPWAF") == "OTHER"     # INCART: WPW with AF
    assert common.rhythm_group("AFIB") == "AFIB"


def test_confirmation() -> None:
    assert common.confirmation([100, 200, 300], [100, 205, 500]) == 2 / 3
    assert common.confirmation([100], []) == 0.0
    assert common.confirmation([], [100]) == 0.0
    assert common.confirmation([100, 200], [135, 236]) == 1.0     # 35 and 36 samples away: confirmed
    assert common.confirmation([100], [137]) == 0.0              # 37 samples away: not


def test_record_level_databases() -> None:
    """The label rules of CPSC 2018, Challenge 2017 and INCART."""
    from src.data import convert_challenge2017, convert_cpsc2018, convert_incartdb

    header = SimpleNamespace(comments=["Age: 74", "Sex: Male", "Dx: 59118001, 164889003"])
    assert convert_cpsc2018.dx_codes(header) == ["59118001", "164889003"]
    assert convert_cpsc2018.dx_codes(SimpleNamespace(comments=["Dx:"])) == []
    assert convert_cpsc2018.SINUS_RHYTHM == "426783006"
    assert convert_challenge2017.NORMAL == "N"
    # Challenge 2017's A means atrial fibrillation; the code AF of Chapman means flutter
    groups = {label: common.rhythm_group(code) for label, code in convert_challenge2017.RHYTHM.items()}
    assert groups == {"N": "SR", "A": "AFIB", "O": "OTHER", "~": "OTHER"}
    rec = SimpleNamespace(comments=["<age>: 65 <sex>: F <diagnoses> Coronary artery disease",
                                    "patient 1", "PVCs, noise"])
    assert convert_incartdb.patient_of(rec) == "1"
    assert convert_incartdb.diagnosis(rec) == "Coronary artery disease; PVCs, noise"
    assert convert_incartdb.diagnosis(SimpleNamespace(comments=["<age>: 49 <sex>: M", "patient 26"])) == ""


def test_splits() -> None:
    """The split rules a database without an official split is given."""
    from src.data import build_master

    classes = (np.array([0, 1, 0, 2, 0]), np.array(["N", "S", "V"]))
    sets = build_master.class_sets(np.array([0, 0, 1, 1, 2]), classes, 3)
    assert sets.tolist() == ["N,S", "N,V", "N"]

    drawn = build_master.stratified(np.array(["a"] * 10 + ["b"] * 10))
    for stratum in ("a", "b"):
        part = drawn[np.array(["a"] * 10 + ["b"] * 10) == stratum]
        assert [int((part == s).sum()) for s in common.SPLITS] == [7, 1, 2]   # 70 / 10 / 20 %
    assert np.array_equal(drawn, build_master.stratified(np.array(["a"] * 10 + ["b"] * 10)))

    # 40 patients with two records each: both records of a patient follow it
    patients = np.repeat(np.arange(40), 2)
    strata = np.array(["N,S", "N,S", "V", "V"] * 20)
    split = build_master.per_patient(patients, strata)
    assert np.all(split.reshape(40, 2) == split.reshape(40, 2)[:, :1])
    assert np.array_equal(split[::2], build_master.stratified(np.array(["N,S", "V"] * 20)))

    values, record = np.array([4.0, 4.0, 6.0, 5.0, 5.0]), np.array(["b", "b", "a", "c", "c"])
    assert build_master.first_per_record(values, record) == {"a": 6.0, "b": 4.0, "c": 5.0}


def test_training_sets() -> None:
    """Test B keeps to the four databases of the first build; the newer ones
    form their own test sets."""
    from src.models import common_data

    beats = {
        "dataset": np.array(["mitdb", "mitdb", "ptbxl", "svdb", "incartdb", "cpsc2018",
                             "challenge2017", "mitdb"]),
        "split": np.array(["fit", "test", "test", "test", "fit", "test", "test", "val"]),
        "has_context": np.array([True, True, False, True, True, True, True, True]),
    }
    plain = common_data.masks(beats)
    assert list(plain) == ["fit", "val", "mitbih", "common"]
    assert plain["fit"].tolist() == [True, False, False, False, True, False, False, False]
    assert plain["val"].tolist() == [False] * 7 + [True]
    assert plain["mitbih"].tolist() == [False, True, False, False, False, False, False, False]
    assert plain["common"].tolist() == [False, True, False, False, False, False, False, False]
    full = common_data.masks(beats, extra=True)
    assert full["svdb_incart"].tolist() == [False, False, False, True, False, False, False, False]
    assert full["cpsc_challenge"].tolist() == [False, False, False, False, False, True, True, False]
    assert all(np.array_equal(full[name], mask) for name, mask in plain.items())
    assert list(common_data.TESTS) == ["mitbih", "common", "svdb_incart", "cpsc_challenge"]   # A to D
    assert set(common_data.TESTS[:2]) <= set(plain) and set(common_data.TESTS) <= set(full)


def test_class_weights() -> None:
    """Every class keeps the share of the training loss it had in v1: the v1
    weights on the v1 counts, smaller ones on a class that has grown — and
    never a class left out (a stray comma once turned 3,150 into 3 and 150,
    which gave V a weight a thousandth of what it should have)."""
    from src.models import common_data

    assert len(common_data.CLASSES) == len(common_data.V1_WEIGHTS) == len(common_data.V1_COUNTS) == 3
    assert common_data.V1_COUNTS[2] == 3_150
    v1 = np.repeat(np.arange(3), common_data.V1_COUNTS)
    weights = common_data.class_weights(v1, mode="v1")
    assert all(abs(weights[c] - common_data.V1_WEIGHTS[c]) < 1e-12 for c in range(3))
    grown = np.repeat(np.arange(3), (474_512, 10_577, 26_195))          # the eight-database training set
    weights = common_data.class_weights(grown, mode="v1")
    counts = np.bincount(grown, minlength=3)
    for c in range(3):
        share = weights[c] * counts[c] / sum(w * n for w, n in zip(weights.values(), counts))
        v1_share = (common_data.V1_WEIGHTS[c] * common_data.V1_COUNTS[c]
                    / sum(w * n for w, n in zip(common_data.V1_WEIGHTS, common_data.V1_COUNTS)))
        assert abs(share - v1_share) < 1e-12
    assert 0.2 < weights[2] < 0.3 and 0.5 < weights[1] < 0.7 and 0.04 < weights[0] < 0.05

    # The DEFAULT recipe is now smoothed inverse-frequency from the active
    # counts (v1 stays opt-in for reproducing legacy runs).
    default = common_data.class_weights(grown)
    total = grown.size
    for c, n in enumerate((474_512, 10_577, 26_195)):
        expected = float(np.clip((total / (3 * n)) ** 0.65, 0.25, 15.0))
        assert abs(default[c] - expected) < 1e-9


def test_noise() -> None:
    """NSTDB: noise added at a chosen SNR."""
    from src.data import convert_nstdb

    window = np.sin(np.arange(360) / 7).astype(np.float32)
    noise = np.tile(np.array([1.0, -1.0], dtype=np.float32), 180)
    rms = np.sqrt(np.mean(window.astype(np.float64) ** 2))
    for snr in (0.0, 12.0, 24.0):
        added = convert_nstdb.mix(window, noise, snr).astype(np.float64) - window
        assert abs(np.sqrt(np.mean(added ** 2)) - rms / 10 ** (snr / 20)) < 1e-5
    assert not np.array_equal(convert_nstdb.mix(window, noise, 24.0), window)
    assert np.array_equal(convert_nstdb.mix(np.zeros(360, dtype=np.float32), noise, 24.0),
                          np.zeros(360, dtype=np.float32))
    noise_bank = np.arange(2 * 1000, dtype=np.float32).reshape(2, 1000)
    piece = convert_nstdb.cut(noise_bank, np.random.default_rng(0))
    assert piece.shape == (360,) and piece.dtype == np.float32

    # the clean twin of a stressed record is normalised with the stressed
    # record's statistics: equal where the stressed record is clean
    clean = np.sin(np.arange(6000) / 7) * 0.5
    stressed = clean + np.where(np.arange(6000) >= 3000, 0.3, 0.0) * np.cos(np.arange(6000) / 3)
    mean, std = stressed.mean(), stressed.std()
    twin = common.zscore(clean, mean, std)
    assert np.array_equal(common.zscore(stressed), common.zscore(stressed, mean, std))
    assert np.array_equal(twin[:3000], common.zscore(stressed)[:3000])
    assert not np.array_equal(twin[3000:], common.zscore(stressed)[3000:])
    assert np.allclose(twin, (clean - mean) / (std + common.ZSCORE_EPS))
    assert not np.allclose(twin, common.zscore(clean))         # not its own statistics


def test_damaged_header() -> None:
    """The two Chapman headers wfdb cannot read: the record line has run
    into the lead I line, and the fallback must still take lead II — the
    second row of the .mat file, not the first."""
    import scipy.io
    from src.data import convert_chapman

    spec = "{}.mat 16+24 1000/mV 16 0 -24 -23878 0 {}"
    good = [spec.format("JS00001", lead) for lead in ("II", "III", "aVR", "aVL", "aVF",
                                                      "V1", "V2", "V3", "V4", "V5", "V6")]
    shapes = {            # record line + lead I line, as the two damaged files carry them
        "JS01052": "JS01052 12 500 500000/mV 16 0 15 31255 0 I",
        "JS23074": "S23074 12 500 5000 " + spec.format("JS23074", "I"),
    }
    with tempfile.TemporaryDirectory() as tmp:
        for name, first in shapes.items():
            root = Path(tmp) / name
            root.mkdir()
            (root / f"{name}.hea").write_text("\n".join([first] + good + ["#Dx: 426783006"]))
            scipy.io.savemat(str(root / f"{name}.mat"),
                             {"val": np.arange(60, dtype=np.int16).reshape(12, 5) * 100})
            signal, fs, codes = convert_chapman.read_record(root / name)
            assert fs == 500 and codes == ["426783006"]
            assert np.array_equal(signal, np.arange(5, 10, dtype=np.float64) / 10)   # row 1 = lead II


def test_repeated_recordings() -> None:
    """A database that ships a recording twice: the copies are found by the
    checksum of the signal file, they take the patient id of the first copy,
    and every copy takes its split."""
    import hashlib

    from src.data import duplicates

    files = {"A0001": b"one", "A0002": b"two", "A0003": b"one", "A0004": b"one"}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "Training_WFDB").mkdir()
        for name, content in files.items():
            (root / "Training_WFDB" / f"{name}.mat").write_bytes(content)
        (root / "Training_WFDB" / "A0001.hea").write_text("not a signal file")
        listed = duplicates.DATASET_DIRS
        duplicates.DATASET_DIRS = {**listed, "cpsc2018": root}
        try:
            # no SHA256SUMS.txt: every file is hashed
            assert duplicates.signal_files("cpsc2018") == sorted(
                (root / "Training_WFDB").glob("*.mat"))
            assert duplicates.checksum_groups("cpsc2018") == [["A0001", "A0003", "A0004"]]
            # the publisher's list, where it covers the files, is used instead
            lines = [f"{hashlib.sha256(content).hexdigest()} Training_WFDB/{name}.mat\n"
                     for name, content in files.items() if name != "A0004"]
            (root / "SHA256SUMS.txt").write_text("".join(lines))
            assert sorted(duplicates.listed_checksums("cpsc2018")) == ["A0001", "A0002", "A0003"]
            assert duplicates.checksum_groups("cpsc2018") == [["A0001", "A0003", "A0004"]]   # list incomplete
            (root / "SHA256SUMS.txt").write_text(
                "".join(lines) + f"{hashlib.sha256(b'one').hexdigest()} Training_WFDB/A0004.mat\n")
            (root / "Training_WFDB" / "A0004.mat").write_bytes(b"changed since the list was made")
            assert duplicates.listed_checksums("cpsc2018")["A0004"] == hashlib.sha256(b"one").hexdigest()
            assert duplicates.verify("cpsc2018") == (4, ["A0004"])
        finally:
            duplicates.DATASET_DIRS = listed

    groups = [["A0001", "A0003", "A0004"]]
    copies = duplicates.first_copies(groups)
    assert copies == {"A0003": "A0001", "A0004": "A0001"}

    record = [np.array(["cpsc2018:A0002"] * 2 + ["cpsc2018:A0003"]),
              np.array(["cpsc2018:A0001", "cpsc2018:A0004"] * 2)[[0, 1, 1]]]
    patient = [np.array(["cpsc2018:A0002"] * 2 + ["cpsc2018:A0003"]),
               np.array(["cpsc2018:A0001", "cpsc2018:A0004", "cpsc2018:A0004"])]
    names, ids, changed = duplicates.share_patient_ids(record, patient, "cpsc2018", copies)
    assert changed == 3 and names.tolist() == np.concatenate(record).tolist()
    assert ids.tolist() == ["cpsc2018:A0002"] * 2 + ["cpsc2018:A0001"] * 4

    vocabulary = np.array([f"cpsc2018:A000{i}" for i in (1, 2, 3, 4)])
    drawn = np.array(["fit", "test", "test", "val"])
    followed, moved = duplicates.follow(drawn, vocabulary, "cpsc2018", groups)
    assert followed.tolist() == ["fit", "test", "fit", "fit"]           # the first copy's split
    assert moved == ["cpsc2018:A0003", "cpsc2018:A0004"]
    assert drawn.tolist() == ["fit", "test", "test", "val"]             # left as it was
    assert duplicates.follow(np.array(["test", "fit", "test", "test"]), vocabulary,
                             "cpsc2018", groups)[1] == []                # already together
    assert duplicates.follow(drawn, vocabulary, "cpsc2018", [["A0002", "A0009"]])[1] == []


def test_augmentation() -> None:
    """Augmentation changes the beats it chooses — and only those — and does
    what it says: a sign change, a smoother window, noise at the level asked
    for; a sequence model's five windows are changed as a whole."""
    from src.models import augment

    assert augment.kinds("") == [] and augment.kinds("all") == ["polarity", "rate", "noise"]
    assert augment.kinds("noise, rate") == ["noise", "rate"]

    # a beat-like wave: a tall spike and a small one on a flat line
    windows = np.zeros((400, 360), dtype=np.float32)
    windows[:, 150:160], windows[:, 170:176] = 1.0, 0.3
    before = windows.copy()
    share = {"polarity": 0.5, "rate": 0.5, "noise": 0.5}
    chosen = augment.plan(400, 42, share)
    assert sorted(len(rows) for rows in chosen.values()) == [200, 200, 200]
    assert all(np.array_equal(rows, again) for rows, again in          # the seed decides which beats
               zip(chosen.values(), augment.plan(400, 42, share).values()))
    bank = np.random.default_rng(0).normal(size=(6, 5_000)).astype(np.float32) * 0.1
    assert augment.apply(windows, chosen, 42, bank=bank) == {"polarity": 200, "rate": 200, "noise": 200}

    def only(kind):
        return np.setdiff1d(chosen[kind], np.concatenate([rows for name, rows in chosen.items() if name != kind]))

    assert np.array_equal(windows[only("polarity")], -before[only("polarity")])
    assert np.isfinite(windows[only("rate")]).all()
    assert (np.abs(np.diff(windows[only("rate")], axis=1)).max(axis=1)
            < np.abs(np.diff(before[only("rate")], axis=1)).max(axis=1)).all()      # smoother
    untouched = np.setdiff1d(np.arange(400), np.concatenate(list(chosen.values())))
    assert len(untouched) and np.array_equal(windows[untouched], before[untouched])

    # noise at 20 dB: the noise's RMS is a tenth of the signal's
    clean = np.random.default_rng(1).normal(size=(2_000, 360)).astype(np.float32)
    noisy = clean.copy()
    augment.apply(noisy, augment.plan(2_000, 1, {"noise": 1.0}), 1, snr_db=(20.0, 20.0), bank=bank)
    ratio = np.sqrt(np.mean((noisy - clean) ** 2, axis=1) / np.mean(clean ** 2, axis=1))
    assert abs(float(np.median(ratio)) - 0.1) < 0.01 and np.ptp(ratio) < 1e-4

    sequence = np.ones((10, 5, 360, 1), dtype=np.float32)                # the networks' input tensor
    augment.apply(sequence, augment.plan(10, 3, {"polarity": 1.0}), 3)
    assert (sequence == -1).all()


def test_archives() -> None:
    """A flat archive loses its top-level folder; Challenge 2017's archive,
    which holds its records in a zip of its own, yields that zip's folder."""
    from src.data import extract_archives

    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as archive:
        archive.writestr("training2017/A00001.hea", "A00001 1 300 9000")
        archive.writestr("training2017/REFERENCE.csv", "A00001,O\n")
        archive.writestr("README.txt", "an old note")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        outer = tmp / "challenge.zip"
        with zipfile.ZipFile(outer, "w") as archive:
            archive.writestr("challenge-1.0.0/REFERENCE-v3.csv", "A00001,N\n")
            archive.writestr("challenge-1.0.0/paper.pdf", "a paper")
            archive.writestr("challenge-1.0.0/training2017.zip", inner.getvalue())
        dest = tmp / "challenge2017"
        dest.mkdir()
        assert extract_archives.extract("challenge2017", outer, dest) == (4, 0, 3)
        assert sorted(p.name for p in dest.iterdir()) == ["REFERENCE-v3.csv", "training2017", "training2017.zip"]
        assert (dest / "training2017" / "A00001.hea").read_text() == "A00001 1 300 9000"
        assert not (dest / "paper.pdf").exists() and not (dest / "training2017" / "README.txt").exists()
        assert extract_archives.extract("challenge2017", outer, dest) == (0, 4, 3)    # resumes

        flat = tmp / "flat.zip"
        with zipfile.ZipFile(flat, "w") as archive:
            archive.writestr("database-1.0.0/", "")
            archive.writestr("database-1.0.0/100.hea", "100 2 360")
            archive.writestr("database-1.0.0/.cache/junk", "leftover")
        dest = tmp / "mitdb"
        dest.mkdir()
        assert extract_archives.extract("mitdb", flat, dest) == (1, 0, 3)
        assert [p.name for p in dest.iterdir()] == ["100.hea"]


if __name__ == "__main__":
    for name, test in sorted((name, test) for name, test in globals().items()
                             if name.startswith("test_")):
        test()
        print(f"PASS {name}")
    print("all common-format tests passed")
