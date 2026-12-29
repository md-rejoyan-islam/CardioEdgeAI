"""Train the neural networks of the ten-model comparison — models 5 to 10 of
the plan and the distilled student — on the common dataset, and measure each
one before and after INT8 quantization.

    python -I src/models/train_common_nn.py --smoke        dry run: every model, a few beats, one epoch
    python -I src/models/train_common_nn.py --models 5,6,7,8
    python -I src/models/train_common_nn.py --models 9,10
    python -I src/models/train_common_nn.py --models 10kd  needs the trained model 10
    python -I src/models/train_common_nn.py --bench        re-time the saved TFLite models
    python -I src/models/train_common_nn.py --quantize      make and measure the INT8 model, here, of the
                                                            networks trained where it failed
    python -I src/models/train_common_nn.py --no-int8       train and measure without the INT8 model, where
                                                            TensorFlow cannot quantize these graphs
    python -I src/models/train_common_nn.py --models 9,10 --augment all --tag aug
                                                            the same models trained with
                                                            noise, rate and polarity
                                                            augmentation of the training beats

Every model is trained with the v1 recipe of src/models/cnn.py: Adam 1e-3,
batch 256, at most 25 epochs, early stopping on the accuracy of the four
MIT-BIH validation records (215, 220, 223, 230), seed 42. The class weights
keep each class's share of the training loss where v1 had it
(common_data.class_weights). One recipe for all, so the comparison is
between architectures and not between tuning effort.

--deploy changes two things, for the network that is to go on the device
(data/raw/PROCESS_README.md, process 2): the validation set grows by the
validation records of SVDB (common_data.masks) — 28,411 beats with 1,013 S
and 1,400 V, against 10,250 beats with 170 S — and early stopping and the
epoch that is kept follow macro-F1 on it instead of accuracy. The training
and test sets stay as they are. Such a run is kept apart like an augmented
one: --tag deploy unless --tag says otherwise.

--task chooses what a network classifies. beat, the default: N / S / V.
beat7: N, L, R, S, V, F, Q, the L and R beats taken out of N
(common_data.load_beats) — kept apart under the tag beat7, or beat7_<tag>
where a tag is given, so that it never replaces a 3-class run. rhythm: SR,
AFIB, AFL, OTHER, the rhythm around each beat of the balanced
set master_rhythm.npz — these models go to models/rhythm_models/ and their
results to rhythm_<model>[_<tag>].json. The 7-class and the rhythm runs
stop early on validation macro-F1 from the start — accuracy is a poor guide
with seven or six classes — on the validation rows of the task; with --deploy
they are kept as deploy runs of their own (beat7_deploy, and deploy under
models/rhythm_models/), with the augmentation the flags give. Every result
file names its task and its classes.

Every model is scored on four test sets (src/models/common_data.py): test A,
the MIT-BIH test beats of v1; test B, test A plus the confirmed-normal test
beats of PTB-XL and Chapman; test C, the expert-labelled test beats of SVDB
and INCART; test D, the confirmed-normal test beats of CPSC 2018 and
Challenge 2017.

The sequence models (9, 10) read five windows per beat. Their training
inputs are built one batch at a time (batches()): all of them at once are
3.4 GB, twice that once Keras has copied them — too much for Colab's 12.7 GB
and for this machine.

--augment changes the training beats and nothing else: a share of them
(--augment-share, default one half) is negated, taken down to 128 Hz and
back, or given a piece of the NSTDB noise bank at a random SNR
(src/models/augment.py). The seed fixes which beats, so every model trained
with the same flags sees the same changes. --tag keeps such a run apart from
the plain one: its models go to models/trained_models/<tag>/ and its results to
docs/common_results/<model>_<tag>.json.

The student is the exception, as the plan describes it: the v1 two-branch
network taught by the transformer (model 10) with
0.5 * cross-entropy + 0.5 * KL at a temperature of 4.

Measured for every model, on both test sets:
  before   Keras float32 and TFLite float32 — size, accuracy, macro-F1
  after    TFLite full-INT8 (the v1 quantizer and calibration rule) — plus
           activation bytes, operators and the batch-1 latency of
           deploy/tflite/benchmark.py (2 threads, one beat per invoke)
"""
import argparse
import json
import os
import sys
import time
import warnings
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")   # before TensorFlow is imported
warnings.filterwarnings("ignore", category=UserWarning)  # tf.lite.Interpreter is deprecated

import numpy as np  # noqa: E402

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import MODELS_DIR, SEED  # noqa: E402
from src.data import convert_nstdb  # noqa: E402
from src.evaluation import common_bench as bench  # noqa: E402
from src.models import augment, candidates, common_data  # noqa: E402

EPOCHS = 25
PATIENCE = 8
BATCH = 256
MODEL_DIR = MODELS_DIR / "trained_models"
RESULTS_DIR = Path(__file__).resolve().parents[2] / "docs" / "common_results"
CALIBRATION_BEATS = 4000       # stratified calibration sample for full-INT8 PTQ stability
SHARE_MINORITY = 0.25          # ... of which at most a quarter are S / V
TEACHER = "10"                 # the transformer teaches the student
DISTILL = {"alpha": 0.5, "tau": 4.0, "epochs": 30, "weight_decay": 1e-4}
SMOKE_SIZES = {"fit": 1600, "val": 400, "mitbih": 600, "common": 900,
               "svdb_incart": 900, "cpsc_challenge": 600}
TAG = ""                       # set by --tag: keeps an augmented run apart from the plain one
DEPLOY_TAG = "deploy"          # the tag a --deploy run is kept under when --tag gives none
BEAT7_TAG = "beat7"            # the tag a --task beat7 run is kept under when --tag gives none
FILES = {"before": "float32.tflite", "after": "int8.tflite"}
STUDENT = candidates.STUDENT[0]


def is_sequence(key: str) -> bool:
    """A model whose input is five consecutive beats."""
    return candidates.MODELS[key][2] if key in candidates.MODELS else False


def needs_context(key: str) -> bool:
    """A model scored on beats that have four predecessors in their record:
    the sequence models, and the student its teacher can only teach there."""
    return is_sequence(key) or key == STUDENT


def model_dir(key: str, smoke: bool) -> Path:
    return MODEL_DIR / ("smoke" if smoke else "") / key


def inputs(beats: dict, rows: np.ndarray, sequence: bool, rr: bool) -> dict:
    """The input tensors a model takes for the given beat rows, keyed by
    input name and in the model's input order."""
    timing = {"rr": beats["rr"][rows]} if rr else {}
    if not sequence:
        return {"window": beats["X"][rows][:, :, None], **timing}
    seq = common_data.sequences(beats["X"], beats["context"][rows])   # (n, CONTEXT, 360)
    return {**{f"beat_{k}": seq[:, k, :, None] for k in range(common_data.CONTEXT)}, **timing}


class Data:
    """The beat rows and input tensors of one model's sets: the training and
    validation inputs, and those of a test set one at a time (inputs()) — a
    sequence model's inputs of all four test sets together would not leave
    this machine enough memory to train on. The training inputs of a sequence
    model are not held at all but built batch by batch (batches())."""

    def __init__(self, key: str, beats: dict, smoke: bool = False, tests_only: bool = False,
                 augmentation: dict = None, snr_db=augment.DEFAULT_SNR_DB, deploy: bool = False,
                 stop_on: str = "auto", weights_mode: str = "v1",
                 loss_mode: str = "ce", focal_gamma: float = 2.0, oversample_rare: float = 0.0,
                 lr_schedule: str = "plateau", label_smoothing: float = 0.0,
                 hnm_boost: float = 0.0, epochs_override: int | None = None):
        self.beats, self.sequence, self.rr = beats, is_sequence(key), candidates.uses_rr(key)
        self.task = beats.get("task", "beat")
        self.classes = tuple(beats.get("classes") or common_data.classes_for(self.task))
        self.augment, self.snr_db, self.augmented = augmentation or {}, tuple(snr_db), {}
        self.deploy = deploy            # the larger validation set of a --deploy run
        self.stop_on = stop_on
        self.weights_mode = weights_mode
        self.loss_mode = loss_mode
        self.focal_gamma = float(focal_gamma)
        self.oversample_rare = float(oversample_rare)
        self.lr_schedule = lr_schedule
        self.label_smoothing = float(label_smoothing)
        self.hnm_boost = float(hnm_boost)
        self.epochs_override = int(epochs_override) if epochs_override else None
        self.chosen = {}            # the augmentation plan of the training beats, once made
        masks = common_data.masks(beats, extra=True, deploy=deploy, task=self.task)   # tests A to D
        self.rows = {name: np.flatnonzero(mask & beats["has_context"] if needs_context(key) else mask)
                     for name, mask in masks.items()}
        if smoke:
            rng = np.random.default_rng(0)
            self.rows = {
                name: (rng.choice(rows, SMOKE_SIZES[name], replace=len(rows) < SMOKE_SIZES[name])
                       if len(rows) else rows)
                for name, rows in self.rows.items()
            }
        if tests_only:
            self.rows = {name: rows for name, rows in self.rows.items() if name in common_data.TESTS}
        if not tests_only and self.oversample_rare > 1.0 and len(self.rows.get("fit", [])):
            self.rows["fit"] = common_data.rare_oversample_rows(
                beats, self.rows["fit"], factor=self.oversample_rare, seed=SEED
            )
        self.y = {name: beats["y"][rows] for name, rows in self.rows.items()}
        # a sequence model's training inputs are not held: batches() builds them
        self.x = {name: inputs(beats, rows, self.sequence, self.rr)
                  for name, rows in self.rows.items()
                  if (name == "val" or (name == "fit" and not self.sequence)) and len(rows)}
        self._held = None

    def inputs(self, name: str) -> dict:
        """The input tensors of one of the sets; a test set takes the place of
        the test set asked for before it."""
        if name in self.x:
            return self.x[name]
        self._held = None
        self._held = inputs(self.beats, self.rows[name], self.sequence, self.rr)
        return self._held


def batches(data: Data, y: np.ndarray, weight: np.ndarray, bank=None) -> "keras.utils.PyDataset":
    """The training set of a sequence model as a keras PyDataset: one batch at
    a time, (inputs, targets, weights).

    The five windows of every training beat at once are 3.4 GB, and Keras
    takes a second copy when it is given arrays — more than Colab's 12.7 GB
    holds next to TensorFlow, and more than this machine holds without
    swapping. Batch by batch they take two megabytes.

    The beats are shuffled afresh every epoch, from a seed fixed by the
    epoch, so a run can be repeated. The augmentation of the training beats —
    the plan fit() made, the same beats for every model — is applied to a
    batch as it is built. Its noise is drawn per epoch and batch, where an
    array augmented once keeps one draw for the whole run."""
    import keras

    class Batches(keras.utils.PyDataset):
        def __init__(self):
            super().__init__()
            self.rows = data.rows["fit"]
            self.order, self.epoch = np.arange(len(self.rows)), 0
            self.planned = {}
            for kind, part in data.chosen.items():
                mask = np.zeros(len(self.rows), dtype=bool)
                mask[part] = True
                self.planned[kind] = mask
            self.bank = convert_nstdb.load_noise_bank()[0] if bank is None and "noise" in data.chosen else bank

        def __len__(self) -> int:
            return -(-len(self.rows) // BATCH)               # the last batch is the shorter one

        def on_epoch_begin(self):
            self.order = np.random.default_rng([SEED, self.epoch]).permutation(len(self.rows))
            self.epoch += 1

        def __getitem__(self, index: int):
            part = self.order[index * BATCH:(index + 1) * BATCH]     # positions in the training set
            x = inputs(data.beats, self.rows[part], True, data.rr)
            inside = {kind: np.flatnonzero(mask[part]) for kind, mask in self.planned.items()}
            for k, name in enumerate(x):                 # not rr; noise of its own per beat
                if name != "rr":
                    augment.apply(x[name], inside, SEED + k + 1_000_003 * index + 100_000_007 * self.epoch,
                                  snr_db=data.snr_db, bank=self.bank)
            return x, y[part], weight[part]

    return Batches()


def calibration_rows(y: np.ndarray, n_classes: int = 3) -> np.ndarray:
    """Positions of the calibration beats inside the training set:
    CALIBRATION_BEATS (4,000) stratified beats covering every class (minority classes up to 25% share)."""
    rng = np.random.default_rng(SEED)
    count = min(CALIBRATION_BEATS, len(y))
    n_classes = max(int(n_classes), int(y.max()) + 1 if len(y) else 3)
    minority = np.flatnonzero(y != 0)
    cap = min(int(SHARE_MINORITY * count), len(minority))
    if n_classes <= 3 or cap == 0:
        min_rows = rng.choice(minority, cap, replace=False) if cap else np.array([], dtype=np.int64)
    else:
        # Spread calibration cap across all minority classes so rare F / Q / L / R get calibrated
        chosen_parts = []
        per_cls = max(1, cap // (n_classes - 1))
        for c in range(1, n_classes):
            c_rows = np.flatnonzero(y == c)
            if len(c_rows):
                take = min(per_cls, len(c_rows))
                chosen_parts.append(rng.choice(c_rows, take, replace=False))
        min_rows = np.concatenate(chosen_parts) if chosen_parts else np.array([], dtype=np.int64)
        if len(min_rows) > cap:
            min_rows = rng.choice(min_rows, cap, replace=False)
    normal_rows = np.flatnonzero(y == 0)
    n_normal = min(count - len(min_rows), len(normal_rows))
    normal = rng.choice(normal_rows, n_normal, replace=False) if n_normal else np.array([], dtype=np.int64)
    return rng.permutation(np.r_[min_rows, normal])


def watched(deploy: bool) -> str:
    """The logged quantity early stopping follows: macro-F1 on the validation
    set in a --deploy run, its accuracy otherwise."""
    return "val_macro_f1" if deploy else "val_accuracy"


def callbacks(deploy: bool = False, lr_schedule: str = "plateau", total_epochs: int = EPOCHS,
              steps_per_epoch: int = 1, base_lr: float = 1e-3):
    import tensorflow as tf
    cbs = [
        tf.keras.callbacks.EarlyStopping(monitor=watched(deploy), mode="max", patience=PATIENCE,
                                         restore_best_weights=True),
    ]
    if lr_schedule == "cosine":
        # Linear 2-epoch warmup followed by cosine decay down to 1% of base_lr
        def _sched(epoch, _lr):
            if epoch < 2:
                return float(base_lr * (epoch + 1) / 2.0)
            prog = (epoch - 2) / max(1, total_epochs - 2)
            return float(base_lr * (0.01 + 0.99 * 0.5 * (1.0 + np.cos(np.pi * min(1.0, prog)))))
        cbs.append(tf.keras.callbacks.LearningRateScheduler(_sched, verbose=0))
    else:
        cbs.append(tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", mode="min", factor=0.5, patience=4))
    return cbs


def macro_f1(n_classes: int = len(common_data.CLASSES)):
    """Macro-averaged F1 of the classes, from a confusion matrix summed over
    the batches — so it does not depend on how the validation set is cut into
    batches, and a class absent from a batch counts in the end."""
    import keras

    classes = int(n_classes)

    class MacroF1(keras.metrics.Metric):
        def __init__(self, name="macro_f1", **kwargs):
            super().__init__(name=name, **kwargs)
            self.matrix = self.add_weight(name="matrix", shape=(classes, classes), initializer="zeros")

        def update_state(self, y_true, y_pred, sample_weight=None):
            label = keras.ops.cast(y_true[:, 0] if len(keras.ops.shape(y_true)) == 2 else y_true, "int32")
            predicted = keras.ops.argmax(y_pred, axis=-1)
            truth = keras.ops.one_hot(label, classes)[:, :, None]        # row: the true class
            call = keras.ops.one_hot(predicted, classes)[:, None, :]     # column: what it was called
            self.matrix.assign_add(keras.ops.sum(truth * call, axis=0))

        def result(self):
            right = keras.ops.diag(self.matrix)
            called = keras.ops.sum(self.matrix, axis=0)
            seen = keras.ops.sum(self.matrix, axis=1)
            return keras.ops.mean(2 * right / keras.ops.maximum(called + seen, 1))

    return MacroF1()


def sparse_focal_loss(gamma: float = 2.0, label_smoothing: float = 0.0):
    """Sparse multi-class focal loss with optional label smoothing for hard minority S/F beats."""
    import keras

    eps = float(label_smoothing)

    def loss(y_true, y_pred):
        idx = keras.ops.cast(keras.ops.reshape(y_true, (-1,)), "int32")
        probs = keras.ops.clip(y_pred, 1e-7, 1.0 - 1e-7)
        k = keras.ops.cast(keras.ops.shape(probs)[-1], "float32")
        oh = keras.ops.one_hot(idx, keras.ops.shape(probs)[-1])
        if eps > 0.0:
            oh = oh * (1.0 - eps) + eps / k
        pt = keras.ops.sum(probs * oh, axis=-1)
        return -keras.ops.sum(oh * keras.ops.power(1.0 - probs, gamma) * keras.ops.log(probs), axis=-1) if eps > 0.0 else -keras.ops.power(1.0 - pt, gamma) * keras.ops.log(pt)

    return loss


def sparse_ce_smoothed(label_smoothing: float = 0.0):
    """Sparse categorical cross-entropy with optional label smoothing."""
    import keras

    eps = float(label_smoothing)

    def loss(y_true, y_pred):
        idx = keras.ops.cast(keras.ops.reshape(y_true, (-1,)), "int32")
        probs = keras.ops.clip(y_pred, 1e-7, 1.0 - 1e-7)
        k = keras.ops.cast(keras.ops.shape(probs)[-1], "float32")
        oh = keras.ops.one_hot(idx, keras.ops.shape(probs)[-1]) * (1.0 - eps) + eps / k
        return -keras.ops.sum(oh * keras.ops.log(probs), axis=-1)

    return loss


def distillation_loss(alpha: float, tau: float, weights: np.ndarray):
    """alpha * cross-entropy on the labels + (1 - alpha) * KL(teacher || student)
    at temperature tau, per beat, times the beat's class weight.

    The targets carry the label in column 0 and the teacher's probabilities
    in the other columns, so the loss does its own weighting instead of
    receiving a sample weight from Keras."""
    import keras

    table = keras.ops.convert_to_tensor(weights)

    def loss(y_true, y_pred):
        label = keras.ops.cast(y_true[:, 0], "int32")
        teacher = y_true[:, 1:]
        cross = keras.ops.sparse_categorical_crossentropy(label, y_pred, from_logits=True)
        student_log = keras.ops.log_softmax(y_pred / tau)
        teacher_log = keras.ops.log_softmax(teacher / tau)
        divergence = keras.ops.sum(keras.ops.exp(teacher_log) * (teacher_log - student_log), axis=-1)
        return keras.ops.take(table, label) * (alpha * cross + (1.0 - alpha) * tau * tau * divergence)
    return loss


def label_accuracy():
    """Accuracy against the label a distillation target carries in column 0."""
    import keras

    class LabelAccuracy(keras.metrics.Metric):
        def __init__(self, name="accuracy", **kwargs):
            super().__init__(name=name, **kwargs)
            self.total = self.add_weight(name="total", initializer="zeros")
            self.count = self.add_weight(name="count", initializer="zeros")

        def update_state(self, y_true, y_pred, sample_weight=None):
            label = keras.ops.cast(y_true[:, 0], "int32")
            correct = keras.ops.cast(keras.ops.equal(label, keras.ops.argmax(y_pred, axis=-1)),
                                     "float32")
            self.total.assign_add(keras.ops.sum(correct))
            self.count.assign_add(keras.ops.cast(keras.ops.shape(label)[0], "float32"))

        def result(self):
            return self.total / self.count

    return LabelAccuracy()


def uncompiled(builder, model):
    """The same architecture, freshly built and with the trained weights but
    without a training configuration — what gets saved, so it can be loaded
    without the custom loss of the student."""
    fresh = builder()[0]
    fresh.set_weights(model.get_weights())
    return fresh


def load_keras_or_weights(directory: Path, key: str, n_classes: int):
    """Load portable .weights.h5 via architecture rebuild first (immune to Colab
    TF 2.21 <-> local TF 2.22 .keras serialization drift), else fallback to model.keras."""
    from tensorflow import keras

    weights_path = directory / "model.weights.h5"
    if weights_path.is_file():
        fresh = candidates.build_model(key, n_classes=n_classes)[0]
        fresh.load_weights(weights_path)
        return fresh
    return keras.models.load_model(directory / "model.keras")


def teacher_predictions(teacher, data: Data, chunk: int = 20_000) -> np.ndarray:
    """The teacher's probabilities for every training beat. The teacher reads
    five beats where the student reads one, so its inputs are built here from
    the beats, chunk by chunk — and get the augmentation the student's own
    windows got: the same beats flipped or smoothed, and for the classified
    beat the same piece of noise (the same seed and the same order of beats)."""
    rows, chosen, out = data.rows["fit"], data.chosen, []
    bank = convert_nstdb.load_noise_bank()[0] if "noise" in chosen else None
    for start in range(0, len(rows), chunk):
        stop = min(start + chunk, len(rows))
        x = inputs(data.beats, rows[start:stop], True, True)
        inside = {kind: part[(part >= start) & (part < stop)] - start
                  for kind, part in chosen.items()}
        for k, name in enumerate(x):       # the classified beat is the last of the five
            if name != "rr":
                augment.apply(x[name], inside, SEED if k == common_data.CONTEXT - 1 else SEED + 10 + k,
                              snr_db=data.snr_db, bank=bank)
        out.append(teacher.predict(x, batch_size=512, verbose=0))
    return np.concatenate(out)


def fit(key: str, data: Data, smoke: bool) -> tuple:
    """Build, train and save one model. Returns (model, training log)."""
    import tensorflow as tf
    from tensorflow import keras

    tf.keras.utils.set_random_seed(SEED)
    cls_tuple = data.classes
    n_classes = len(cls_tuple)
    y_fit = data.y["fit"]
    weights_mode = getattr(data, "weights_mode", "v1")
    weights = common_data.class_weights(y_fit, task=data.task, mode=weights_mode)
    sample_weight = np.array([weights[c] for c in y_fit], dtype=np.float32)
    if data.augment:                # the training beats only
        data.chosen = chosen = augment.plan(len(y_fit), SEED, data.augment)
    if data.sequence:               # five windows per beat: too many to hold, so one batch at a time
        x_fit = batches(data, y_fit, sample_weight)
        data.augmented = {kind: int(len(part)) for kind, part in data.chosen.items()}
    else:
        x_fit = data.inputs("fit")
        if data.augment:            # in place, before the first epoch
            bank = convert_nstdb.load_noise_bank()[0] if "noise" in chosen else None
            for k, name in enumerate(x_fit):        # the window input; noise of its own per beat
                if name != "rr":
                    data.augmented = augment.apply(x_fit[name], chosen, SEED + k, snr_db=data.snr_db, bank=bank)
    if data.augment:
        print("  augmentation: " + ", ".join(f"{kind} {rows:,} beats" for kind, rows in data.augmented.items())
              + (f" at {data.snr_db[0]:g}-{data.snr_db[1]:g} dB" if "noise" in data.augmented else ""))
    print("  class weights: " + "  ".join(f"{cls} {weights[c]:.4g}"
                                          for c, cls in enumerate(cls_tuple)), flush=True)
    eye = np.eye(n_classes)

    stop_on = getattr(data, "stop_on", "auto")
    if stop_on == "macro_f1":
        use_f1_stop = True
    elif stop_on == "accuracy":
        use_f1_stop = False
    else:
        use_f1_stop = True   # Process 1 (beat) and beat7/rhythm/deploy all stop on val_macro_f1 by default
    extra = [macro_f1(n_classes)] if use_f1_stop else []
    builder = lambda: candidates.build_model(key, n_classes=n_classes)  # noqa: E731
    if key == STUDENT:
        tdir = model_dir(TEACHER, smoke)
        if not (tdir / "model.weights.h5").exists() and not (tdir / "model.keras").exists():
            raise SystemExit(f"the student needs its teacher: train model {TEACHER} first")
        teacher = load_keras_or_weights(tdir, TEACHER, n_classes)
        print(f"  teacher: transformer, model {TEACHER}")
        taught = np.column_stack([y_fit, teacher_predictions(teacher, data)])
        targets = {"fit": taught, "val": np.column_stack([data.y["val"], eye[data.y["val"]]])}
        sample_weight = None                    # the distillation loss weighs the classes itself
        model = builder()[0]
        model.compile(optimizer=keras.optimizers.AdamW(1e-3, weight_decay=DISTILL["weight_decay"]),
                      loss=distillation_loss(DISTILL["alpha"], DISTILL["tau"],
                                             np.array([weights[c] for c in range(len(eye))], dtype=np.float32)),
                      metrics=[label_accuracy(), *extra])
        epochs = 1 if smoke else DISTILL["epochs"]
    else:
        targets = {"fit": y_fit, "val": data.y["val"]}
        model = builder()[0]
        loss_mode = getattr(data, "loss_mode", "ce")
        focal_gamma = getattr(data, "focal_gamma", 2.0)
        ls = float(getattr(data, "label_smoothing", 0.0))
        if loss_mode == "focal":
            loss_fn = sparse_focal_loss(focal_gamma, label_smoothing=ls)
        elif ls > 0.0:
            loss_fn = sparse_ce_smoothed(ls)
        else:
            loss_fn = keras.losses.SparseCategoricalCrossentropy()
        opt = (keras.optimizers.AdamW(1e-3, weight_decay=1e-4)
               if getattr(data, "lr_schedule", "plateau") == "cosine"
               else keras.optimizers.Adam(1e-3))
        model.compile(optimizer=opt, loss=loss_fn, metrics=["accuracy", *extra])
        epochs = 1 if smoke else (getattr(data, "epochs_override", None) or EPOCHS)

    val_key = data.task if data.task in ("beat7", "rhythm") else ("deploy" if data.deploy else "plain")
    if use_f1_stop:
        print(f"  validation: {common_data.VALIDATION[val_key]} — {len(data.y['val']):,} beats; "
              f"early stopping on {watched(True)}", flush=True)
    lr_sched = getattr(data, "lr_schedule", "plateau")
    print(f"  parameters: {model.count_params():,} | classes ({n_classes}): {', '.join(cls_tuple)}"
          f" | lr={lr_sched} ls={getattr(data, 'label_smoothing', 0.0)} hnm={getattr(data, 'hnm_boost', 0.0)}")
    start = time.perf_counter()
    every = dict(validation_data=(data.inputs("val"), targets["val"]), epochs=epochs,
                 callbacks=callbacks(use_f1_stop, lr_schedule=lr_sched, total_epochs=epochs) if not smoke else [],
                 verbose=2)
    if data.sequence:               # the batches carry their targets and weights, and shuffle themselves
        history = model.fit(x_fit, shuffle=False, **every)
    else:
        history = model.fit(x_fit, targets["fit"], sample_weight=sample_weight, batch_size=BATCH, **every)

    # Optional Stage-2 Hard-Negative Mining (strictly on `fit` split — zero val/test leakage)
    hnm_boost = float(getattr(data, "hnm_boost", 0.0))
    hnm_count = 0
    if (not smoke) and (not data.sequence) and key != STUDENT and hnm_boost > 1.0:
        fit_preds = np.argmax(model.predict(x_fit, batch_size=1024, verbose=0), axis=1)
        hard_mask = (fit_preds != y_fit)
        hnm_count = int(hard_mask.sum())
        if hnm_count > 0:
            print(f"  [HNM] mining {hnm_count:,} hard fit errors ({100*hnm_count/len(y_fit):.2f}%), "
                  f"boosting weight x{hnm_boost:.2f} for fine-tuning", flush=True)
            hnm_weights = sample_weight.copy()
            hnm_weights[hard_mask] *= hnm_boost
            ft_epochs = max(6, epochs // 3)
            model.optimizer.learning_rate.assign(3e-4)
            ft_cbs = callbacks(use_f1_stop, lr_schedule="cosine", total_epochs=ft_epochs, base_lr=3e-4)
            ft_hist = model.fit(
                x_fit, targets["fit"], sample_weight=hnm_weights, batch_size=BATCH,
                validation_data=(data.inputs("val"), targets["val"]),
                epochs=ft_epochs, callbacks=ft_cbs, verbose=2,
            )
            for k_h, vals in ft_hist.history.items():
                if k_h in history.history:
                    history.history[k_h].extend(vals)
    log = {
        "epochs_run": len(history.history["loss"]),
        "best_epoch": int(np.argmax(history.history[watched(use_f1_stop)])) + 1,
        "stopped_on": watched(use_f1_stop),         # the quantity that chose the epoch kept
        "validation": common_data.VALIDATION[val_key],
        "seconds": round(time.perf_counter() - start, 1),
        "fit_beats": int(len(y_fit)),
        "val_beats": int(len(data.y["val"])),
        "patient_counts": common_data.patient_counts(data.beats, deploy=data.deploy),
        "weights_mode": weights_mode,
        "loss_mode": getattr(data, "loss_mode", "ce"),
        "focal_gamma": getattr(data, "focal_gamma", 2.0) if getattr(data, "loss_mode", "ce") == "focal" else None,
        "oversample_rare": getattr(data, "oversample_rare", 0.0),
        "lr_schedule": getattr(data, "lr_schedule", "plateau"),
        "label_smoothing": getattr(data, "label_smoothing", 0.0),
        "hnm_boost": getattr(data, "hnm_boost", 0.0),
        "hnm_mined_beats": hnm_count,
        "class_weights": {cls: float(weights[c]) for c, cls in enumerate(cls_tuple)},
        "tensorflow": tf.__version__,                     # where it was trained
        "device": "GPU" if tf.config.list_physical_devices("GPU") else "CPU",
        "augmentation": {kind: int(rows) for kind, rows in data.augmented.items()},
        "snr_db": list(data.snr_db) if data.augmented.get("noise") else None,
        "history": {name: [float(v) for v in values] for name, values in history.history.items()},
    }
    out_dir = model_dir(key, smoke)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved_net = uncompiled(builder, model)
    saved_net.save(out_dir / "model.keras")
    saved_net.save_weights(out_dir / "model.weights.h5")
    return model, log


def blob_record(label: str, blob: bytes, data: Data, timed: bool = True) -> dict:
    """Size, RAM, operators, accuracy and (optionally) latency of a TFLite model."""
    out = {"label": label, "size_bytes": len(blob), "activation_bytes": bench.activation_bytes(blob),
           "arena_estimate": bench.arena_estimate(blob), "operators": bench.operators(blob),
           "accuracy": {}}
    for name in common_data.TESTS:
        if len(data.y.get(name, [])):
            out["accuracy"][name] = bench.metrics(data.y[name], bench.predict(blob, data.inputs(name)),
                                                  classes=data.classes)
    if timed and len(data.rows.get("mitbih", [])):
        out["latency_ms"] = bench.latency_ms(blob, data.inputs("mitbih"))
    elif timed and len(data.rows.get("common", [])):
        out["latency_ms"] = bench.latency_ms(blob, data.inputs("common"))
    return out


def int8_blob(key: str, data: Data, model) -> bytes:
    """Full-integer TFLite of a trained network, calibrated on the training
    beats calibration_rows() picks."""
    rows = calibration_rows(data.y["fit"], len(data.classes))
    calibrate = inputs(data.beats, data.rows["fit"][rows], data.sequence, data.rr)
    feed = lambda: ([array[i:i + 1] for array in calibrate.values()]  # noqa: E731
                    for i in range(len(rows)))
    return bench.convert(candidates.with_softmax(model) if key == STUDENT else model, feed=feed, int8=True)


def train_and_measure(key: str, data: Data, smoke: bool, int8: bool = True) -> dict:
    """Train, save and measure one model. Without int8 the INT8 model is left
    to the laptop (--no-int8: where TensorFlow cannot quantize these graphs)."""
    from tensorflow import keras

    name = candidates.MODELS[key][0] if key in candidates.MODELS else candidates.STUDENT[1]
    print(f"\n=== model {key} [{data.task}]: {name} ===")
    model, log = fit(key, data, smoke)
    result = {"key": key, "name": name, "task": data.task, "classes": list(data.classes),
              "sequence": data.sequence,
              "test_sets": [n for n in common_data.TESTS if len(data.y.get(n, []))],
              "parameters": int(model.count_params()), "keras_file_bytes": 0,
              "training": log, "test_beats": {n: int(len(v)) for n, v in data.y.items()
                                              if n in common_data.TESTS}}
    directory = model_dir(key, smoke)

    float32 = bench.convert(model, int8=False)
    before = blob_record("TFLite float32", float32, data, timed=not smoke)
    before["keras_accuracy"] = {
        set_name: bench.metrics(data.y[set_name],
                                np.argmax(model.predict(data.inputs(set_name), batch_size=512, verbose=0), axis=1),
                                classes=data.classes)
        for set_name in common_data.TESTS if len(data.y.get(set_name, []))}
    if not smoke:
        (directory / FILES["before"]).write_bytes(float32)
        result["keras_file_bytes"] = (directory / "model.keras").stat().st_size
    result["before"] = before

    if not int8:
        result["after"] = {"label": "TFLite INT8",
                           "error": "not made on this machine — tools/colab_takeback.sh makes it on the laptop"}
        print(f"  TFLite INT8    {result['after']['error']}")
    else:
        try:
            blob = int8_blob(key, data, model)
        except Exception as error:  # noqa: BLE001 — a model that cannot be quantized is a result
            result["after"] = {"label": "TFLite INT8", "error": str(error)[:500]}
            print(f"  INT8 conversion failed: {str(error)[:300]}")
        else:
            result["after"] = blob_record("TFLite INT8", blob, data, timed=not smoke)
            if not smoke:
                (directory / FILES["after"]).write_bytes(blob)

    for line in ("keras_accuracy", "accuracy"):
        for stage in ("before", "after"):
            block = result[stage]
            if line in block:
                for set_name, m in block[line].items():
                    print(f"  {block['label']:15s} {set_name:7s} acc {m['accuracy']:.4f} "
                          f"macro-F1 {m['macro_f1']:.3f}")
    for stage in ("before", "after"):
        block = result[stage]
        if "size_bytes" in block:
            print(f"  {block['label']:15s} {block['size_bytes'] / bench.KB:6.1f} KB | "
                  f"activations {block['activation_bytes'] / bench.KB:5.1f} KB | "
                  + (f"{block['latency_ms']['median']:.3f} ms median" if "latency_ms" in block
                     else f"arena ~{block['arena_estimate'] / bench.KB:.1f} KB not timed")
                  if "size_bytes" in block else block.get("error", "")[:120])
    return result


TASK = "beat"


def untrained_classes(beats: dict) -> list:
    """The classes of the task that have no training beat: a data file older
    than the task — master_train.npz without its F and Q rows under a 7-class
    run, for instance."""
    fit = beats["y"][common_data.masks(beats, extra=True, task=beats.get("task", "beat"))["fit"]]
    return [cls for c, cls in enumerate(beats["classes"]) if not (fit == c).any()]


def run_tag(task: str, tag: str, deploy: bool = False) -> str:
    """The tag a run is kept under. A --deploy run without a tag is the deploy
    run of its task: deploy for the 3-class and the rhythm task, beat7_deploy
    for the 7-class one — which is kept under beat7 where no tag is given and
    under beat7_<tag> where one is, so that it never replaces a 3-class run."""
    clean = "".join(c if c.isalnum() or c in "-_" else "_" for c in tag.strip())
    if deploy and not clean:
        clean = DEPLOY_TAG                 # a run with another validation set never replaces a compared one
    if task == "beat7":
        clean = clean or BEAT7_TAG
        if not clean.startswith(BEAT7_TAG):
            clean = f"{BEAT7_TAG}_{clean}"
    return clean


def result_path(key: str, write: bool = False) -> Path:
    """Keep each model's result JSON directly inside its own trained_models / rhythm_models folder."""
    prefix = "rhythm_" if TASK == "rhythm" else ""
    name = f"{prefix}{key}{'_' + TAG if TAG else ''}.json"
    local = MODEL_DIR / key / name
    if write or local.exists():
        return local
    legacy = RESULTS_DIR / name
    return legacy if legacy.exists() else local


def retime(key: str, data: Data) -> None:
    """Replace the latency numbers of a saved model — run with the machine idle."""
    src_path = result_path(key)
    dst_path = result_path(key, write=True)
    result = json.loads(src_path.read_text(encoding="utf-8"))
    bench_set = "mitbih" if len(data.rows.get("mitbih", [])) else "common"
    for stage, file in FILES.items():
        if "size_bytes" in result[stage]:
            blob = (MODEL_DIR / key / file).read_bytes()
            result[stage]["latency_ms"] = bench.latency_ms(blob, data.inputs(bench_set))
            print(f"model {key:4s} {result[stage]['label']:15s} "
                  f"median {result[stage]['latency_ms']['median']:.3f} ms  "
                  f"p95 {result[stage]['latency_ms']['p95']:.3f} ms")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(json.dumps(result, indent=2), encoding="utf-8")


def quantize(key: str, data: Data) -> None:
    """Quantize and measure, on this machine, a network trained where its
    INT8 model could not be made — and put it into the network's result file.
    Run it with the machine idle, like --bench."""
    import tensorflow as tf
    from tensorflow import keras

    src_path = result_path(key)
    dst_path = result_path(key, write=True)
    if not src_path.exists():
        print(f"model {key}: no result file at {src_path}")
        return
    result = json.loads(src_path.read_text(encoding="utf-8"))
    if "size_bytes" in result["after"]:
        print(f"model {key}: INT8 is measured already")
        return
    print(f"\n=== model {key}: {result['name']} — INT8 on TensorFlow {tf.__version__} ===", flush=True)
    directory = model_dir(key, False)
    try:
        blob = int8_blob(key, data, load_keras_or_weights(directory, key, len(data.classes)))
    except Exception as error:  # noqa: BLE001
        print(f"  INT8 conversion failed here too: {str(error)[:300]}")
        return
    result["after"] = blob_record("TFLite INT8", blob, data)
    result["after"]["tensorflow"] = tf.__version__
    (directory / FILES["after"]).write_bytes(blob)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for set_name, m in result["after"]["accuracy"].items():
        print(f"  TFLite INT8    {set_name:7s} acc {m['accuracy']:.4f} macro-F1 {m['macro_f1']:.3f}")
    print(f"  TFLite INT8    {len(blob) / bench.KB:6.1f} KB | "
          f"{result['after']['latency_ms']['median']:.3f} ms median")


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--task", choices=tuple(common_data.TASK_CLASSES), default="beat",
                        help="beat (3-class N/S/V), beat7 (7-class N/L/R/S/V/F/Q), or "
                             "rhythm (4-class SR/AFIB/AFL/OTHER)")
    parser.add_argument("--models", default="5,6,7,8,9,10",
                        help="models to train, comma separated; 10kd is the distilled student")
    parser.add_argument("--smoke", action="store_true",
                        help="dry run: every model on a few beats for one epoch")
    parser.add_argument("--bench", action="store_true",
                        help="re-time the saved TFLite models, training nothing")
    parser.add_argument("--quantize", action="store_true",
                        help="make and measure the INT8 model, on this machine, of the networks whose "
                             "result file holds none — trained where TensorFlow could not quantize them; "
                             "trains nothing")
    parser.add_argument("--no-int8", action="store_true",
                        help="do not make the INT8 model: for a machine whose TensorFlow cannot quantize these "
                             "graphs; --quantize makes it elsewhere afterwards, as the take-back script does")
    parser.add_argument("--threads", type=int, default=4, help="intra-op threads of TensorFlow")
    parser.add_argument("--augment", default="",
                        help="change a share of the training beats while training: all, or any of "
                             "noise, rate, polarity, shift (or e.g. all,shift; default: none)")
    parser.add_argument("--stop-on", choices=("auto", "macro_f1", "accuracy"), default="macro_f1",
                        help="early-stopping metric: macro_f1 (default across all tasks so minority "
                             "S/V/F/Q/AFL classes are not ignored), auto, or accuracy")
    parser.add_argument("--weights", choices=("v1", "smoothed"), default="smoothed",
                        help="class weighting: smoothed (default; computed from the ACTIVE fit counts "
                             "as (total / (K * count))^0.65 clipped [0.25, 15], so the 8-database "
                             "distribution sets the loss share) or v1 (legacy: preserves the old "
                             "3-database DS1/DS2 minority S/V share — kept only to reproduce v1 runs)")
    parser.add_argument("--loss", choices=("ce", "focal"), default="focal",
                        help="training loss: focal (Phase 3 default, gamma=2.0) or ce")
    parser.add_argument("--focal-gamma", type=float, default=2.0, help="focusing parameter for --loss focal")
    parser.add_argument("--oversample-rare", type=float, default=2.0,
                        help="oversample minority (<5%%) & rare-patient fit rows (Phase 3 default: 2.0)")
    parser.add_argument("--lr-schedule", choices=("plateau", "cosine"), default="cosine",
                        help="LR schedule: cosine (Phase 3 default: 2-ep warmup + cosine decay + AdamW) or plateau")
    parser.add_argument("--label-smoothing", type=float, default=0.05,
                        help="label smoothing epsilon for ce/focal loss (Phase 3 default: 0.05)")
    parser.add_argument("--hnm-boost", type=float, default=1.8,
                        help="Stage-2 Hard-Negative Mining weight boost on fit errors only (Phase 3 default: 1.8; use 0 for tiny model 7)")
    parser.add_argument("--epochs", type=int, default=45,
                        help="max training epochs for neural models (Phase 3 default: 45)")
    parser.add_argument("--augment-share", type=float, default=0.5,
                        help="share of the training beats each augmentation is applied to (default 0.5)")
    parser.add_argument("--snr", default="12,24", help="SNR range in dB of the noise (default 12,24)")
    parser.add_argument("--tag", default="",
                        help="keep this run apart from the plain one: models/trained_models/<tag>/ and "
                             "docs/common_results/<model>_<tag>.json; a 7-class run is kept under beat7 "
                             "or beat7_<tag>")
    parser.add_argument("--deploy", action="store_true",
                        help="a deploy run of the task: for the 3-class beat task the validation set grows by the "
                             "validation records of SVDB and early stopping follows macro-F1 on it instead of the "
                             "accuracy of the four MIT-BIH records; the 7-class and rhythm tasks stop on macro-F1 from "
                             f"the start and are only kept apart — as --tag {DEPLOY_TAG}, or beat7_{DEPLOY_TAG}, "
                             "unless --tag says")
    return parser.parse_args()


def main() -> None:
    args = parse()
    if args.smoke:
        keys, bench.N_TIME = list(candidates.MODELS) + [STUDENT], 50
    else:
        keys = [key.strip() for key in args.models.split(",")]
        unknown = [key for key in keys if key not in candidates.MODELS and key != STUDENT]
        if unknown:
            raise SystemExit(f"unknown model key(s): {', '.join(unknown)}")

    global MODEL_DIR, TAG, TASK
    TASK = args.task
    if TASK == "rhythm":
        MODEL_DIR = MODELS_DIR / "rhythm_models"      # a folder of their own, under models/
    TAG = run_tag(TASK, args.tag, args.deploy)
    if TAG:
        MODEL_DIR = MODEL_DIR / TAG

    low, high = sorted(float(value) for value in args.snr.split(","))
    augmentation = {kind: args.augment_share for kind in augment.kinds(args.augment)}

    import tensorflow as tf
    tf.config.threading.set_intra_op_parallelism_threads(args.threads)
    tf.config.threading.set_inter_op_parallelism_threads(1)

    beats = common_data.load_beats(task=TASK)
    cls_str = " / ".join(beats["classes"])
    print(f"common dataset [{TASK}]: {len(beats['y']):,} rows ({cls_str})")
    common_data.print_counts(beats, deploy=args.deploy)
    empty = untrained_classes(beats)
    if empty:
        raise SystemExit(f"no training beats of {', '.join(empty)} in the {TASK} task: the data file is older than "
                         "the task. Rebuild the bundle (tools/colab_bundle.sh) and upload its npz files again.")
    if augmentation:
        print("augmentation of the training beats: "
              + ", ".join(f"{kind} {share:.0%}" for kind, share in augmentation.items())
              + (f", SNR {low:g}-{high:g} dB" if "noise" in augmentation else ""))
    for key in keys:
        # --quantize calibrates on the training beats, so it keeps them; --bench needs the test sets alone
        data = Data(key, beats, smoke=args.smoke, tests_only=args.bench,
                    augmentation=augmentation, snr_db=(low, high), deploy=args.deploy,
                    stop_on=args.stop_on, weights_mode=args.weights,
                    loss_mode=args.loss, focal_gamma=args.focal_gamma,
                    oversample_rare=args.oversample_rare,
                    lr_schedule=args.lr_schedule,
                    label_smoothing=args.label_smoothing,
                    hnm_boost=args.hnm_boost,
                    epochs_override=args.epochs)
        print(f"model {key}: " + ", ".join(f"{name} {common_data.TEST_LABELS[name]} {len(rows):,}"
                                         for name, rows in data.rows.items() if len(rows)))
        if args.quantize:
            quantize(key, data)
        if args.bench:
            retime(key, data)
        if not (args.quantize or args.bench):
            result = train_and_measure(key, data, args.smoke, int8=not args.no_int8)
            if not args.smoke:
                out_path = result_path(key, write=True)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        del data


if __name__ == "__main__":
    main()
