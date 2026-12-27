"""Unit tests of the int8 ports of the classical models
(src/models/train_common_classical.py), of the training batches of the
sequence models and of the --deploy training recipe (src/models/train_common_nn.py:
the larger validation set, the macro-F1 metric and what early stopping follows).

No database is needed: every model is trained on three Gaussian blobs, and
the batches are built from a synthetic beat table. The tests pin down what
the measurements rely on — that the port's own code, in float, decides
exactly as the library does, that moving it to the int8 grid does not change
a tree's decisions for features that lie on the grid, and that a sequence
model is trained on every beat of its training set exactly once an epoch.
test_sequence_batches and the deploy tests import TensorFlow; the others do not.

Run: python tests/test_common_models.py
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.append(str(REPO))

import numpy as np  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.svm import LinearSVC, SVC  # noqa: E402

from src.models import train_common_classical as classical  # noqa: E402

RNG = np.random.default_rng(0)


def blobs(count: int = 600) -> tuple:
    """Features of three well-separated classes and their labels."""
    centres = np.array([np.zeros(35), np.full(35, 3.0), np.linspace(3, -3, 35)])
    y = np.arange(count) % 3
    x = centres[y] + RNG.normal(size=(count, 35))
    return (x - x.mean(axis=0)) / x.std(axis=0), y


def scale_of(x: np.ndarray) -> float:
    return np.abs(x).max() / 127


def on_grid(x: np.ndarray, scale: float) -> np.ndarray:
    """The features, snapped to the int8 grid and back to floats."""
    return classical.quantize(x, scale) * scale


def test_linear_port() -> None:
    """The port's arithmetic in float is the library; int8 weights keep the
    decisions of features on the grid."""
    x, y = blobs()
    for model in (LogisticRegression(max_iter=2000).fit(x, y), LinearSVC().fit(x, y)):
        exact = classical.Linear(model.coef_, model.intercept_)
        assert np.mean(exact(x) == model.predict(x)) == 1.0
        scale = scale_of(x)
        port = classical.linear_port(model, scale)
        assert np.mean(port(classical.quantize(x, scale)) == exact(on_grid(x, scale))) > 0.97
        assert port.w.dtype == np.int8 and port.b.dtype == np.int32


def test_forest_port() -> None:
    """A sklearn forest walks to the same leaves as predict(), in float and on
    the int8 grid."""
    x, y = blobs()
    model = RandomForestClassifier(n_estimators=25, max_depth=8, random_state=0).fit(x, y)
    trees = classical.Forest.from_sklearn(model)
    assert np.mean(trees(x) == model.predict(x)) == 1.0
    scale = scale_of(x)
    port = trees.to_int8(scale)
    assert np.mean(port(classical.quantize(x, scale)) == trees(on_grid(x, scale))) == 1.0
    assert port.threshold.dtype == np.int16 and port.value.dtype == np.float16


def test_boosted_ports() -> None:
    """The dumped trees of XGBoost and LightGBM add up to what they predict."""
    x, y = blobs()
    for library in ("xgboost", "lightgbm"):
        options = classical.Options(jobs=1, smoke=False)
        model, _, _ = classical.boosted(_Features(x, y), options, library)
        trees = classical.nested_trees(model, library)
        assert np.mean(trees(x) == model.predict(x)) == 1.0, library
        scale = scale_of(x)
        assert np.mean(trees.to_int8(scale)(classical.quantize(x, scale))
                       == trees(on_grid(x, scale))) > 0.99, library
        assert trees.boosted and len(trees.tree_class) == len(trees.starts) - 1


class _Features:
    """Just the arrays boosted() reads, so no dataset is needed."""

    def __init__(self, x, y):
        self.f = {"fit": x}
        self.y = {"fit": y}
        self.weight = np.ones(len(y))


def test_rbf_port() -> None:
    """The pairwise coefficients rebuilt from libsvm's two rows reproduce its
    decisions exactly; pruning keeps the most influential vectors."""
    x, y = blobs()
    model = SVC(kernel="rbf", gamma="scale").fit(x, y)
    exact = classical.Rbf(model.support_vectors_, classical.pairwise_coefficients(model),
                          model.intercept_, model._gamma)
    assert np.mean(exact(x) == model.predict(x)) == 1.0
    port = classical.rbf_port(model, scale_of(x), 50)
    assert len(port.sv) == 50 and port.sv.dtype == np.int8


def test_rbf_rows() -> None:
    """The stratified sample the RBF SVM is trained on: every S and V beat
    while they are few and N filling up; S and V in their own proportions, a
    quarter of the sample at most, when there are more of them than the
    sample holds — as on the eight-database build."""
    few = np.r_[np.zeros(9000, int), np.ones(70, int), np.full(300, 2)]
    rows = classical.rbf_rows(few, 2000)
    assert len(rows) == 2000 and np.all(np.diff(rows) > 0)
    assert np.bincount(few[rows], minlength=3).tolist() == [1630, 70, 300]

    many = np.r_[np.zeros(400_000, int), np.full(9_000, 1), np.full(21_000, 2)]
    rows = classical.rbf_rows(many, 20_000)
    counts = np.bincount(many[rows], minlength=3)
    assert len(rows) == 20_000 and np.all(np.diff(rows) > 0)
    assert counts[1] + counts[2] == 5000 and abs(counts[1] - 1500) <= 1    # 9 : 21 of the 5,000
    assert len(classical.rbf_rows(many, 600)) == 600
    assert np.array_equal(rows, classical.rbf_rows(many, 20_000))          # the seed fixes the draw
    short = classical.rbf_rows(many[:50], 20_000)
    assert np.array_equal(short, np.arange(50))                            # a training set that is shorter


def test_pairwise_coefficients_shape() -> None:
    """One row per pair of classes, even though libsvm stores k - 1 rows."""
    x, y = blobs(90)
    model = SVC(kernel="rbf").fit(x, y)
    pairwise = classical.pairwise_coefficients(model)
    assert pairwise.shape == (3, model.dual_coef_.shape[1]) and model.dual_coef_.shape[0] == 2


def _beats(count: int = 1_100) -> dict:
    """A synthetic beat table for the batches of a sequence model. Window i
    is its beat number plus a 100 Hz ripple, so a window tells its beat and
    whether it was negated, smoothed or given noise."""
    ripple = np.sin(2 * np.pi * 100 * np.arange(360) / 360)
    return {
        "X": (np.arange(count)[:, None] + 0.5 * ripple[None, :]).astype(np.float32),
        "rr": np.zeros((count, 4), np.float32),
        "y": np.arange(count) % 3,
        "dataset": np.array(["test"] * count), "split": np.array(["fit"] * count),
        "has_context": np.arange(count) >= 4,          # the first four have no predecessors
        "context": np.arange(count)[:, None] - np.arange(4, -1, -1),
    }


def test_sequence_batches() -> None:
    """The training batches of a sequence model: nothing held in memory, every
    training beat once an epoch, the windows an array would hold, shuffled
    per epoch from a seed, the augmentation on the beats the plan chose — and
    Keras trains on them."""
    from src.models import augment, candidates, train_common_nn as nn     # imports TensorFlow
    from tensorflow import keras

    beats = _beats()
    data = nn.Data("9", beats)
    assert "fit" not in data.x                                   # built batch by batch, not held
    rows, y = data.rows["fit"], data.y["fit"]
    weight = np.linspace(0.1, 0.9, len(rows))
    stream = nn.batches(data, y, weight)
    assert len(stream) == -(-len(rows) // nn.BATCH) and len(rows) % nn.BATCH != 0   # a shorter last batch

    def windows(source) -> list:                                 # the beats of an epoch, in order
        out = []
        for index in range(len(source)):
            x, _, _ = source[index]
            out += np.rint(x["beat_4"][:, 0, 0]).astype(int).tolist()   # sample 0: the ripple is zero there
        return out

    seen = windows(stream)
    assert seen == rows.tolist()                                 # every training beat, once
    for index in range(len(stream)):
        x, targets, weights = stream[index]
        part = slice(index * nn.BATCH, (index + 1) * nn.BATCH)
        held = nn.inputs(beats, rows[part], True, True)           # what an array would hold
        assert list(x) == list(held) and x["beat_4"].shape == (len(targets), 360, 1)
        assert all(np.array_equal(x[name], held[name]) for name in x)
        assert np.array_equal(targets, y[part]) and np.array_equal(weights, weight[part])

    stream.on_epoch_begin()
    shuffled = windows(stream)
    assert sorted(shuffled) == rows.tolist() and shuffled != rows.tolist()
    again = nn.batches(data, y, weight)
    again.on_epoch_begin()
    assert windows(again) == shuffled                            # the epoch's seed: the same order again

    bank = RNG.normal(size=(3, 720)).astype(np.float32)           # a noise bank of its own
    for kind in augment.KINDS:
        data.chosen = augment.plan(len(rows), nn.SEED, {kind: 0.5})
        chosen = np.zeros(len(rows), bool)
        chosen[data.chosen[kind]] = True
        stream = nn.batches(data, y, weight, bank=bank)
        for index in range(len(stream)):
            x, _, _ = stream[index]
            part = slice(index * nn.BATCH, (index + 1) * nn.BATCH)
            held = nn.inputs(beats, rows[part], True, True)
            for j in range(len(x["beat_4"])):
                position, clean, got = index * nn.BATCH + j, held["beat_4"][j, :, 0], x["beat_4"][j, :, 0]
                other = [np.array_equal(x[name][j], held[name][j]) for name in ("beat_0", "rr")]
                if not chosen[position]:
                    assert np.array_equal(got, clean) and all(other[:1])      # the beats before it: same plan
                elif kind == "polarity":
                    assert np.array_equal(got, -clean) and not other[0]       # every window of the beat
                elif kind == "rate":                           # the ripple is gone: the smoothed window
                    assert not np.array_equal(got, clean)
                    assert np.allclose(got, augment._smooth(clean[None, :])[0], rtol=0, atol=1e-4)
                else:
                    assert np.sqrt(np.mean((got - clean) ** 2)) > 0.005 and not other[0]
                    assert np.array_equal(got, stream[index][0]["beat_4"][j, :, 0])   # a fixed draw

    model = candidates.MODELS["9"][1]()[0]
    model.compile(optimizer="adam", loss=keras.losses.SparseCategoricalCrossentropy(), metrics=["accuracy"])
    # Reset the plan before the batches are built: a tuple assignment evaluates
    # nn.batches() first, which would keep the noise plan of the loop and load
    # the NSTDB noise bank — a database this test does not need.
    data.chosen = {}
    stream = nn.batches(data, y, weight)
    history = model.fit(stream, shuffle=False, epochs=2, verbose=0)
    assert len(history.history["loss"]) == 2 and history.epoch == [0, 1]


def test_int8_conversion() -> None:
    """The calibration samples reach the graph's inputs in the graph's own
    order — which is not the model's — so TensorFlow quantizes without its
    fallback, and the INT8 model decides like the float one."""
    import logging
    from src.evaluation import common_bench as bench
    from src.models import candidates

    class Warnings(logging.Handler):
        def __init__(self):
            super().__init__()
            self.lines = []

        def emit(self, record):
            self.lines.append(record.getMessage())

    for key in ("6", "9"):
        model, _ = candidates.MODELS[key][1]()
        names = [tensor.name.split(":")[0] for tensor in model.inputs]
        data = {name: RNG.normal(size=(64,) + tuple(tensor.shape[1:])).astype(np.float32)
                for name, tensor in zip(names, model.inputs)}
        feed = lambda: ([data[name][i:i + 1] for name in names] for i in range(64))  # noqa: E731
        float32 = bench.predict(bench.convert(model, int8=False), data, batch=16)
        seen, logger = Warnings(), logging.getLogger("absl")
        logger.addHandler(seen)
        try:
            int8 = bench.predict(bench.convert(model, feed=feed, int8=True), data, batch=16)
        finally:
            logger.removeHandler(seen)
        assert not any("Fallback" in line for line in seen.lines), key
        assert np.mean(int8 == float32) > 0.9, key


def _deploy_beats() -> dict:
    """A beat table with a validation split in MIT-BIH and in SVDB, and SVDB
    beats in the training set and in test C."""
    return {
        "dataset": np.array(["mitdb", "mitdb", "svdb", "svdb", "svdb", "incartdb", "ptbxl"]),
        "split": np.array(["val", "fit", "val", "fit", "test", "test", "test"]),
        "has_context": np.array([True] * 7),
    }


def test_deploy_validation_set() -> None:
    """Both plain beat and --deploy now validate on MIT-BIH val + SVDB val
    — on nothing trained or tested on — keeping all other sets aligned."""
    from src.models import common_data

    beats = _deploy_beats()
    plain = common_data.masks(beats, extra=True)
    deploy = common_data.masks(beats, extra=True, deploy=True)
    assert plain["val"].tolist() == [True, False, True, False, False, False, False]
    assert deploy["val"].tolist() == [True, False, True, False, False, False, False]
    assert list(deploy) == list(plain)
    assert all(np.array_equal(plain[name], deploy[name]) for name in plain if name != "val")
    assert not any((deploy["val"] & deploy[name]).any() for name in deploy if name != "val")
    assert set(common_data.VALIDATION) == {"plain", "deploy", "beat7", "rhythm"}   # the 7-class and rhythm tasks: tests/test_common_tasks.py


def test_deploy_data() -> None:
    """Plain beat and --deploy receive the expanded MIT-BIH + SVDB val set
    and identical fit rows — for both single-beat and 5-beat context models."""
    from src.models import train_common_nn as nn     # imports TensorFlow

    beats = _beats()
    beats["dataset"] = np.array(["mitdb"] * 300 + ["svdb"] * 400 + ["incartdb"] * 400)
    beats["split"] = np.array(["val"] * 700 + ["fit"] * 400)
    for key, missing in (("6", 0), ("9", 4)):            # the first four beats have no context
        plain, deploy = nn.Data(key, beats), nn.Data(key, beats, deploy=True)
        assert len(plain.rows["val"]) == 700 - missing and len(deploy.rows["val"]) == 700 - missing
        assert deploy.y["val"].tolist() == plain.y["val"].tolist()
        assert np.array_equal(plain.rows["fit"], deploy.rows["fit"])


def test_macro_f1_metric() -> None:
    """The metric is the macro-F1 of sklearn on the same predictions,
    whichever way the set is cut into batches, and it reads the label of a
    distillation target too."""
    from sklearn.metrics import f1_score
    from src.models import train_common_nn as nn     # imports TensorFlow
    from tensorflow import keras

    truth = RNG.integers(0, 3, size=1000)
    scores = RNG.normal(size=(1000, 3))
    scores[np.arange(1000), truth] += 1.5                 # right more often than not
    expected = f1_score(truth, scores.argmax(axis=1), average="macro")
    whole = nn.macro_f1()
    whole.update_state(truth, scores)
    assert abs(float(whole.result()) - expected) < 1e-5
    split, start = nn.macro_f1(), 0
    for size in (1, 7, 250, 32, 128, 582):                # batches too small to hold every class
        split.update_state(truth[start:start + size], scores[start:start + size])
        start += size
    assert start == 1000 and abs(float(split.result()) - expected) < 1e-5
    taught = nn.macro_f1()
    taught.update_state(np.column_stack([truth, scores]), scores)   # the student's target
    assert abs(float(taught.result()) - expected) < 1e-5
    perfect = nn.macro_f1()
    perfect.update_state(truth, keras.ops.one_hot(truth, 3))
    assert abs(float(perfect.result()) - 1.0) < 1e-6


def test_deploy_early_stopping() -> None:
    """Early stopping follows validation macro-F1 in a --deploy run and
    validation accuracy otherwise; the learning rate follows the loss in both."""
    from src.models import train_common_nn as nn     # imports TensorFlow

    assert [c.monitor for c in nn.callbacks()] == ["val_accuracy", "val_loss"]
    assert [c.monitor for c in nn.callbacks(deploy=True)] == ["val_macro_f1", "val_loss"]
    for run in (nn.callbacks(), nn.callbacks(deploy=True)):
        stopping, rate = run
        assert stopping.mode == "max" and stopping.patience == nn.PATIENCE and stopping.restore_best_weights
        assert rate.mode == "min" and rate.factor == 0.5
    assert nn.watched(True) == "val_macro_f1" and nn.watched(False) == "val_accuracy"


def test_deploy_training_logs() -> None:
    """A network compiled as in a --deploy run logs val_macro_f1 every epoch,
    and early stopping reads it — the student too, whose targets carry the
    label in their first column."""
    from src.models import train_common_nn as nn     # imports TensorFlow
    from tensorflow import keras

    x, y = RNG.normal(size=(600, 5)).astype("float32"), RNG.integers(0, 3, 600)
    recipes = ((["accuracy", nn.macro_f1()], y, keras.losses.SparseCategoricalCrossentropy(from_logits=True)),
               ([nn.label_accuracy(), nn.macro_f1()], np.eye(3, dtype="float32")[y],
                keras.losses.CategoricalCrossentropy(from_logits=True)))
    for metrics, targets, loss in recipes:
        model = keras.Sequential([keras.layers.Input((5,)), keras.layers.Dense(3)])
        model.compile(optimizer="adam", loss=loss, metrics=metrics)
        stopping = nn.callbacks(True)[0]
        history = model.fit(x, targets, validation_data=(x[:200], targets[:200]), epochs=3, batch_size=64,
                            callbacks=[stopping], verbose=0)
        assert len(history.history["val_macro_f1"]) == 3
        assert np.all((np.array(history.history["val_macro_f1"]) >= 0) & (np.array(history.history["val_macro_f1"]) <= 1))
        assert np.isfinite(float(stopping.best)) and stopping.monitor == "val_macro_f1"


def test_deploy_fit() -> None:
    """fit() under --deploy on a synthetic beat table, with the early
    stopping callbacks: validation macro-F1 is logged every epoch, the epoch
    kept and the log follow it, and the network is saved where the tag says
    — in a directory of this test's, not among the trained models."""
    import tempfile
    from src.models import common_data, train_common_nn as nn     # imports TensorFlow

    beats = _beats()
    beats["dataset"] = np.array(["mitdb"] * 300 + ["incartdb"] * 800)
    beats["split"] = np.array(["val"] * 300 + ["fit"] * 800)
    data = nn.Data("6", beats, deploy=True)
    assert len(data.y["val"]) == 300 and len(data.y["fit"]) == 800
    saved = nn.MODEL_DIR
    try:
        with tempfile.TemporaryDirectory() as scratch:
            nn.MODEL_DIR = Path(scratch)
            model, log = nn.fit("6", data, smoke=False)
            assert (Path(scratch) / "6" / "model.keras").exists()
            assert (Path(scratch) / "6" / "model.weights.h5").exists()
            reloaded = nn.load_keras_or_weights(Path(scratch) / "6", "6", 3)
            val_in = data.inputs("val")
            assert np.allclose(model.predict(val_in, verbose=0), reloaded.predict(val_in, verbose=0), atol=1e-6)
    finally:
        nn.MODEL_DIR = saved
    assert log["stopped_on"] == "val_macro_f1" and log["val_beats"] == 300
    assert log["validation"] == common_data.VALIDATION["deploy"]
    assert log["best_epoch"] == int(np.argmax(log["history"]["val_macro_f1"])) + 1
    assert 1 <= log["epochs_run"] <= nn.EPOCHS and "val_accuracy" in log["history"]


if __name__ == "__main__":
    for name, test in sorted((name, test) for name, test in globals().items()
                             if name.startswith("test_")):
        test()
        print(f"PASS {name}")
    print("all common-models tests passed")
