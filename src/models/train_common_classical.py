"""Train the classical models of the ten-model comparison — models 1 to 4 of
the plan — on the 28 hand-crafted features of the common dataset, and measure
them before and after turning them into int8 arrays.

    python -I src/models/train_common_classical.py --smoke
    python -I src/models/train_common_classical.py --models 1,2,3x,3l,4l,4r --jobs 4
    python -I src/models/train_common_classical.py --augment all --tag aug --jobs 4

The models, as the plan describes them:
  1   logistic regression   standardized features, L2, C = 1, lbfgs, 2,000 iterations
  2   random forest         300 trees, unlimited depth; the plan's MCU variant is
                           a second forest — 100 trees, the best depth of 10-14
  3x  XGBoost               300 rounds, depth 6, learning rate 0.05, subsample 0.8
  3l  LightGBM              the same
  4l  linear SVM            LinearSVC, C = 1
  4r  RBF SVM               SVC, C = 1, gamma = scale — on 20,000 stratified beats,
                          because its training time grows with the square of n

Every model is scored on the four test sets of src/models/common_data.py —
test A (MIT-BIH), test B (plus PTB-XL and Chapman), test C (SVDB and INCART),
test D (CPSC 2018 and Challenge 2017).

--augment changes the training beats and nothing else, exactly as it does for
the networks (src/models/augment.py): a share of them is negated, taken down
to 128 Hz and back, or given a piece of the NSTDB noise bank, and their
features are taken again. The RR features do not change — the beats are the
same beats. --tag keeps such a run apart from the plain one.

Every model gets the class weights of the networks (common_data.class_weights:
each class keeps the share of the training loss it had in v1), so the ten
models are comparable. The plan lists class_weight='balanced' for 1, 2 and 4.

before   the library model as trained: pickle size, accuracy, latency
after    an int8 port — the arrays a C port for a microcontroller holds:
         features on an int8 grid with one scale; tree thresholds moved onto
         that grid; leaf values float16; linear weights int8 with int32
         accumulators; support vectors int8. The port is simulated in numpy
         and first checked against the library in float, with the same code.
"""
import argparse
import gc
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")        # classical.py imports the plotting module

import joblib  # noqa: E402
import lightgbm  # noqa: E402
import numpy as np  # noqa: E402
import xgboost  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.svm import LinearSVC, SVC  # noqa: E402

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import MODELS_DIR  # noqa: E402
from src.evaluation.common_bench import call_latency_ms, metrics, pickle_bytes  # noqa: E402
from src.features.classical import morphology_features, rr_features  # noqa: E402
from src.models import augment, common_data  # noqa: E402

try:  # scikit-learn's rule for turning pairwise votes into a class
    from sklearn.utils.multiclass import _ovr_decision_function as ovr_decision  # noqa: E402
except ImportError:  # scikit-learn < 1.8
    from sklearn.utils.multiclass import ovr_decision_function as ovr_decision  # noqa: E402

TASK = "beat"
CLASSES = common_data.CLASSES
BEAT7_TAG = "beat7"
TESTS = common_data.TESTS
RESULTS_DIR = Path(__file__).resolve().parents[2] / "docs" / "common_results"
MODEL_DIR = MODELS_DIR / "trained_models"
SEED = 42
RBF_SAMPLE = 20_000                # beats the RBF SVM is trained on
MINORITY_CAP = 0.25                # of them at most a quarter are S and V
KEEP_OPTIONS = (500, 1000, 2000)   # support vectors tried for its port
SMALL_FOREST = (10, 12, 14)        # depths tried for the plan's MCU forest, 100 trees
SMALL_TREES = 100
SAVE_LIMIT = 30 * 1024 * 1024      # trained models up to this size are saved
RAM_EXTRA = 64                     # accumulators, besides the features and their codes
SMOKE_SIZES = {"fit": 1600, "val": 400, "mitbih": 600, "common": 900,
               "svdb_incart": 900, "cpsc_challenge": 600}
TAG = ""                       # set by --tag: keeps an augmented run apart from the plain one
SMOKE = False                  # set by --smoke: a dry run keeps no model


class Options:
    def __init__(self, jobs: int, smoke: bool):
        self.jobs, self.smoke = jobs, smoke
        self.depths = (6, 8) if smoke else SMALL_FOREST
        self.keeps = (100, 200) if smoke else KEEP_OPTIONS
        self.rbf_sample = 600 if smoke else RBF_SAMPLE


def quantize(value: np.ndarray, scale: float) -> np.ndarray:
    return np.clip(np.round(value / scale), -127, 127).astype(np.int8)


def rr_features_grouped(r: np.ndarray, piece: np.ndarray) -> np.ndarray:
    """Identical to classical.rr_features(r, piece) without O(N_blocks * N) scans."""
    if len(r) == 0:
        return np.zeros((0, 5), dtype=np.float64)
    feats = np.zeros((len(r), 5), dtype=np.float64)
    order = np.argsort(piece, kind="mergesort")
    sorted_piece = piece[order]
    cuts = np.flatnonzero(sorted_piece[1:] != sorted_piece[:-1]) + 1
    for idx in np.split(order, cuts):
        rr = np.diff(r[idx])
        for k, i in enumerate(idx):
            pre = rr[k - 1] if k >= 1 else np.nan
            post = rr[k] if k < len(rr) else np.nan
            local = np.nanmean(rr[max(0, k - 5):k]) if k >= 1 else np.nan
            feats[i] = (
                pre, post, local,
                pre / local if local and local == local else np.nan,
                post - pre,
            )
    col_median = np.nanmedian(feats, axis=0)
    col_median = np.where(np.isfinite(col_median), col_median, 0.0)
    nan_mask = ~np.isfinite(feats)
    feats[nan_mask] = np.take(col_median, np.where(nan_mask)[1])
    return feats


def augmented_features(beats: dict, rows: np.ndarray, piece: np.ndarray, share: dict, snr_db) -> tuple:
    """(features, {kind: beats}) of training beats after augmentation: their
    windows are changed on a copy, as a network's are (augment.apply), and
    their morphology features taken again. The RR features are those of the
    same beats, unchanged."""
    windows = beats["X"][rows]                           # a copy; the master's beats stay as they are
    done = augment.apply(windows, augment.plan(len(rows), SEED, share), SEED, snr_db=snr_db)
    return np.column_stack([rr_features_grouped(beats["r"][rows], piece[rows]),
                            morphology_features(windows)]), done


class Sets:
    """Standardized features of the training, validation and test beats, and
    their codes on the int8 grid every port reads."""

    def __init__(self, smoke: bool, augmentation: dict = None, snr_db=augment.DEFAULT_SNR_DB,
                 task: str = "beat"):
        beats = common_data.load_beats(rr=False, task=task)
        self.task = beats.get("task", task)
        self.classes = tuple(beats.get("classes") or common_data.classes_for(self.task))
        masks = common_data.masks(beats, extra=True, task=self.task)            # tests A to D
        rows = {name: np.flatnonzero(mask) for name, mask in masks.items()}
        if smoke:
            rng = np.random.default_rng(0)
            rows = {name: (rng.choice(r, SMOKE_SIZES[name], replace=len(r) < SMOKE_SIZES[name])
                           if len(r) else r)
                    for name, r in rows.items()}
        piece = beats["record"]
        if self.task == "rhythm":
            has_ctx = beats["has_context"]
            new_block = np.r_[True, ~has_ctx[1:] & has_ctx[:-1]]
            piece = np.cumsum(np.r_[True, (piece[1:] != piece[:-1]) | new_block[1:]])
        features = np.column_stack([rr_features_grouped(beats["r"], piece),
                                    morphology_features(np.asarray(beats["X"]))])
        self.augmented = {}
        if augmentation:                     # the training beats only
            features[rows["fit"]], self.augmented = augmented_features(
                beats, rows["fit"], piece, augmentation, snr_db)
        self.y = {name: beats["y"][r] for name, r in rows.items()}
        self.raw = {name: features[r] for name, r in rows.items()}
        self.mean = self.raw["fit"].mean(axis=0)              # a StandardScaler fitted on training beats
        raw_std = self.raw["fit"].std(axis=0)
        self.std = np.where(raw_std == 0, 1.0, raw_std)
        self.f = {name: (value - self.mean) / self.std for name, value in self.raw.items()}
        self.scale = float(np.percentile(np.abs(self.f["fit"]), 99.95) / 127) or 1.0   # one scale for all features
        self.q = {name: quantize(value, self.scale) for name, value in self.f.items()}
        cw = common_data.class_weights(self.y["fit"], task=self.task)
        self.weight = np.array([cw[c] for c in self.y["fit"]])
        self.bench_set = "mitbih" if len(self.y.get("mitbih", [])) else "common"
        n = self.n = features.shape[1]
        self.front_end = n * (4 + 4) + 4        # means, standard deviations and grid scale, float32
        self.ram = n * (4 + 1) + RAM_EXTRA      # features, their codes and the accumulators
        print(f"{len(self.y['fit']):,} training rows [{self.task}], {n} features, int8 scale {self.scale:.4f}"
              + ("".join(f", {kind} {count:,} beats augmented" for kind, count in self.augmented.items())
                 if self.augmented else ""))


def record(label: str, predict, arrays: dict, sets: Sets, n: int = 100) -> dict:
    """Accuracy on every non-empty test set and the latency of predicting one beat."""
    out = {"label": label, "accuracy": {}}
    for name in TESTS:
        if len(sets.y.get(name, [])):
            out["accuracy"][name] = metrics(sets.y[name], predict(arrays[name]), classes=sets.classes)
    if len(sets.y.get(sets.bench_set, [])):
        out["latency_ms"] = call_latency_ms(lambda sample: predict(sample)[0], arrays[sets.bench_set][:1], n=n)
    return out


def agree(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean(a == b))


def save(key: str, model, name: str = "model.joblib") -> dict:
    """Keep a trained model when it is small enough to keep — never one of a
    dry run, which would replace the trained model of the same key."""
    if SMOKE:
        return {"saved": False, "reason": "smoke run"}
    size = pickle_bytes(model)
    if size > SAVE_LIMIT:
        return {"saved": False, "reason": f"{size / 1024 / 1024:.0f} MB is too large to keep"}
    (MODEL_DIR / key).mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_DIR / key / name)
    return {"saved": True, "path": str(MODEL_DIR / key / name)}


# ---------- linear: logistic regression, linear SVM ----------
class Linear:
    """scores = (q . w + b) * scale per class. With int8 weights and int32
    biases the dot products are exact integers."""

    def __init__(self, w, b, scale=1.0):
        self.w, self.b = np.asarray(w), np.asarray(b)     # int8 and int32 on the grid, float64 off it
        self.scale = np.asarray(scale, dtype=np.float64)

    def __call__(self, q):
        w, b = self.w.astype(np.float64), self.b.astype(np.float64)
        return np.argmax((np.asarray(q, dtype=np.float64) @ w.T + b) * self.scale, axis=1)

    def nbytes(self) -> int:
        return self.w.size + 8 * len(self.b)            # int8 weights; int32 biases and float32 scales


def linear_port(model, scale: float) -> Linear:
    """The model on the int8 grid: one weight step per class, the class's
    largest weight filling the grid."""
    w, b = model.coef_.astype(np.float64), model.intercept_.astype(np.float64)
    unit = np.abs(w).max(axis=1) * scale / 127
    return Linear(np.round(w * scale / unit[:, None]).astype(np.int8), np.round(b / unit).astype(np.int32), unit)


def linear_pipeline(model, sets: Sets, info: dict) -> dict:
    before = record("library model, float64", model.predict, sets.f, sets)
    before["size_bytes"] = pickle_bytes(model)
    port = linear_port(model, sets.scale)
    after = record("int8 port (simulated)", port, sets.q, sets)
    ref = sets.bench_set
    after.update(size_bytes=port.nbytes() + sets.front_end, ram_bytes=sets.ram,
                 port_check=agree(Linear(model.coef_, model.intercept_)(sets.f[ref]),
                                  model.predict(sets.f[ref])))
    return {"before": before, "after": after, "training": info}


# ---------- trees: random forest, XGBoost, LightGBM ----------
class Forest:
    """Trees as flat arrays over nodes. An inner node carries a feature and a
    threshold and its two children; a child of -1 marks a leaf. A leaf holds
    class probabilities (a random forest) or a logit increment that belongs to
    the class of its tree (boosted trees)."""

    def __init__(self, feature, threshold, left, right, value, starts, tree_class=None, base=None,
                 strict_lt: bool = False):
        self.feature, self.threshold = np.asarray(feature), np.asarray(threshold)
        self.left, self.right = np.asarray(left), np.asarray(right)
        self.value, self.starts = np.asarray(value), np.asarray(starts)
        self.tree_class, self.base = tree_class, np.zeros(len(CLASSES)) if base is None else np.asarray(base)
        self.boosted = tree_class is not None
        self.strict_lt = strict_lt

    @classmethod
    def from_sklearn(cls, model):
        parts = [(t.tree_.feature, t.tree_.threshold, t.tree_.children_left, t.tree_.children_right,
                  t.tree_.value.reshape(-1, len(model.classes_))) for t in model.estimators_]
        starts, offset, children = [0], 0, []
        for feature, _, left, right, _ in parts:
            children.append((np.where(left < 0, -1, left + offset), np.where(right < 0, -1, right + offset)))
            offset += len(feature)
            starts.append(offset)
        proba = [value / np.maximum(value.sum(axis=1, keepdims=True), 1e-12) for *_, value in parts]
        return cls(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]),
                   np.concatenate([c[0] for c in children]), np.concatenate([c[1] for c in children]),
                   np.concatenate(proba), starts, base=np.zeros(len(model.classes_)))

    @classmethod
    def from_nested(cls, trees: list, classes: int, flavour: str, base=None):
        """Boosted trees from the nested dictionaries LightGBM and XGBoost dump."""
        parts = [_flatten(tree, flavour) for tree in trees]
        starts, offset, children = [0], 0, []
        for feature, threshold, left, right, _ in parts:
            children.append((np.where(left < 0, -1, left + offset), np.where(right < 0, -1, right + offset)))
            offset += len(feature)
            starts.append(offset)
        base = np.zeros(classes) if base is None else base
        return cls(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]),
                   np.concatenate([c[0] for c in children]), np.concatenate([c[1] for c in children]),
                   np.concatenate([p[4] for p in parts]), starts, np.arange(len(trees)) % classes, base,
                   strict_lt=(flavour == "xgb"))

    def to_int8(self, scale: float) -> "Forest":
        """Thresholds onto the int8 grid — matching each library's split bound —
        and leaf values in float16."""
        snap = np.ceil if self.strict_lt else np.floor
        grid = np.clip(snap(self.threshold / scale), -127, 127)
        return Forest(self.feature, np.where(self.feature < 0, 0, grid).astype(np.int16),
                      self.left, self.right, self.value.astype(np.float16), self.starts,
                      self.tree_class, self.base, strict_lt=self.strict_lt)

    def leaves(self, k: int, q: np.ndarray) -> np.ndarray:
        """Leaf index of every sample in tree k."""
        node = np.full(len(q), self.starts[k], dtype=np.int64)     # where every sample is in the tree
        active = np.flatnonzero(self.left[node] >= 0)              # ... and is not at a leaf yet
        while len(active):
            current = node[active]
            # compared in the thresholds' own precision: XGBoost compares in float32
            value = np.asarray(q[active, self.feature[current]], dtype=self.threshold.dtype)
            right = (value >= self.threshold[current]) if self.strict_lt else (value > self.threshold[current])
            node[active] = np.where(right, self.right[current], self.left[current])
            active = active[self.left[node[active]] >= 0]
        return node

    def __call__(self, q):
        total = np.tile(self.base, (len(q), 1))
        for k in range(len(self.starts) - 1):
            leaf = self.leaves(k, q)
            if self.boosted:
                total[:, self.tree_class[k]] += self.value[leaf]
            else:
                total += self.value[leaf]
        return np.argmax(total, axis=1)

    def nbytes(self) -> int:
        inner = int((self.left >= 0).sum())
        child = 2 if len(self.feature) <= 65535 else 4        # node index: uint16 or uint32
        leaf = 1 + 2 if self.boosted else 2 * len(self.value[0])   # class + float16, or float16 per class
        return inner * (1 + 1 + 2 * child) + (len(self.feature) - inner) * leaf


def _flatten(root: dict, flavour: str):
    """One dumped tree as (feature, threshold, left, right, value) node arrays."""
    feature, threshold, left, right, value = [], [], [], [], []

    def visit(node):
        index = len(feature)
        feature.append(-1), threshold.append(0.0), left.append(-1), right.append(-1), value.append(0.0)
        if flavour == "lgbm":
            if "leaf_value" in node:
                value[index] = float(node["leaf_value"])
                return index
            feature[index], threshold[index] = node["split_feature"], node["threshold"]
            left[index], right[index] = visit(node["left_child"]), visit(node["right_child"])
        else:                                                  # XGBoost, JSON
            if "leaf" in node:
                value[index] = float(node["leaf"])
                return index
            children = {child["nodeid"]: child for child in node["children"]}
            feature[index], threshold[index] = int(node["split"][1:]), node["split_condition"]
            left[index], right[index] = visit(children[node["yes"]]), visit(children[node["no"]])
        return index

    visit(root)
    # XGBoost compares a float32 copy of the input with its thresholds
    precision = np.float32 if flavour == "xgb" else np.float64
    return (np.array(feature), np.array(threshold, dtype=precision), np.array(left),
            np.array(right), np.array(value))


def forest_pipeline(model, sets: Sets, info: dict, trees: Forest, label: str) -> dict:
    """A forest or a boosted ensemble: library, the port's traversal in float,
    and the int8 port."""
    before = record(label, model.predict, sets.f, sets)
    before["size_bytes"] = pickle_bytes(model)
    port = trees.to_int8(sets.scale)
    after = record("int8 port (simulated)", port, sets.q, sets)
    ref = sets.bench_set
    after.update(size_bytes=port.nbytes() + sets.front_end, ram_bytes=sets.ram,
                 nodes=int(len(port.feature)), trees=len(port.starts) - 1,
                 port_check=agree(trees(sets.f[ref]), model.predict(sets.f[ref])))
    return {"before": before, "after": after, "training": info}


def train_forest(sets: Sets, jobs: int, trees: int, depth) -> tuple:
    start = time.perf_counter()
    model = RandomForestClassifier(n_estimators=trees, max_depth=depth, n_jobs=jobs, random_state=SEED)
    model.fit(sets.f["fit"], sets.y["fit"], sample_weight=sets.weight)
    return model, {"n_estimators": trees, "max_depth": depth, "seconds": round(time.perf_counter() - start, 1)}


def small_forest(sets: Sets, options: Options) -> tuple:
    """The plan's MCU forest: 100 trees, the depth with the best validation
    macro-F1 among the depths tried."""
    tried, best = [], None
    for depth in options.depths:
        model, info = train_forest(sets, options.jobs, SMALL_TREES, depth)
        score = metrics(sets.y["val"], model.predict(sets.f["val"]), classes=sets.classes)["macro_f1"]
        tried.append({"max_depth": depth, "val_macro_f1": score})
        if best is None or score > best[0]:
            best = score, model, info
    best[2]["tried"] = tried
    return best[1], best[2]


# ---------- RBF support-vector machine ----------
def pairwise_coefficients(model) -> np.ndarray:
    """The dual coefficients of every pairwise problem over all support
    vectors, as libsvm stores them in k - 1 rows: a vector of class i reads
    row j - 1 against class j, a vector of class j reads row i, and a
    positive decision value votes for class i. (Checked against libsvm's
    own decision values, to machine precision.)"""
    classes = len(model.classes_)
    owner = np.repeat(np.arange(classes), model._n_support)      # support vectors come class by class
    rows = []
    for i in range(classes):
        for j in range(i + 1, classes):
            coef = np.zeros(model.dual_coef_.shape[1])
            coef[owner == i] = model.dual_coef_[j - 1, owner == i]
            coef[owner == j] = model.dual_coef_[i, owner == j]
            rows.append(coef)
    return np.array(rows)


class Rbf:
    """An RBF SVM: support vectors, the coefficients of the pairwise problems
    (one row per pair), their intercepts. Codes are multiplied back by
    `scale`."""

    def __init__(self, sv, dual, intercept, gamma, scale=1.0, n_classes: int | None = None):
        self.sv = np.asarray(sv)                       # int8 codes on the grid, float64 off it
        self.dual = np.asarray(dual, dtype=np.float32)
        self.intercept = np.asarray(intercept, dtype=np.float32)
        self.gamma, self.scale = float(gamma), float(scale)
        self.n_classes = int(n_classes) if n_classes is not None else int(
            round((1 + np.sqrt(1 + 8 * len(self.intercept))) / 2))

    def __call__(self, q, batch: int = 2048):
        sv = self.sv.astype(np.float32) * self.scale
        out = np.empty(len(q), dtype=np.int64)
        for start in range(0, len(q), batch):
            stop = min(start + batch, len(q))
            x = np.asarray(q[start:stop], dtype=np.float32) * self.scale
            distance = ((x ** 2).sum(axis=1)[:, None] + (sv ** 2).sum(axis=1)[None, :]
                        - 2 * x @ sv.T)
            kernel = np.exp(-self.gamma * np.maximum(distance, 0))
            votes = kernel @ self.dual.T + self.intercept
            out[start:stop] = np.argmax(ovr_decision(votes < 0, -votes, self.n_classes), axis=1)
        return out

    def nbytes(self) -> int:
        return self.sv.size + self.dual.size * 2 + 4 * (len(self.intercept) + 1)   # int8, float16, float32


def rbf_port(model, scale: float, keep: int) -> Rbf:
    """The machine with its `keep` most influential support vectors — the
    largest dual coefficient in any pairwise problem — on the int8 grid."""
    sv, dual = model.support_vectors_, pairwise_coefficients(model)
    if keep < len(sv):
        chosen = np.argsort(-np.abs(dual).max(axis=0))[:keep]
        sv, dual = sv[chosen], dual[:, chosen]
    return Rbf(quantize(sv, scale), dual.astype(np.float16).astype(np.float32), model.intercept_,
               model._gamma, scale, n_classes=len(model.classes_))


def rbf_pipeline(model, sets: Sets, info: dict, options: Options) -> dict:
    before = record("scikit-learn, float64", model.predict, sets.f, sets, n=30)
    before["size_bytes"] = pickle_bytes(model)
    reference = metrics(sets.y["val"], model.predict(sets.f["val"]), classes=sets.classes)["macro_f1"]
    full = model.dual_coef_.shape[1]
    curve = [{"support_vectors": keep,
              "val_macro_f1": metrics(sets.y["val"], rbf_port(model, sets.scale, keep)(sets.q["val"]),
                                      classes=sets.classes)["macro_f1"]}
             for keep in (*options.keeps, full)]
    chosen = next((c for c in curve if c["val_macro_f1"] >= reference - 0.01), curve[-1])
    port = rbf_port(model, sets.scale, chosen["support_vectors"])
    after = record("int8 port (simulated)", port, sets.q, sets, n=60)
    check = slice(0, 5000)                    # the kernel port in float, against the library
    after.update(size_bytes=port.nbytes() + sets.front_end, ram_bytes=sets.ram + sets.n * 8,
                 support_vectors=int(len(port.sv)), pruning=curve, full_val_macro_f1=reference,
                 port_check=agree(Rbf(model.support_vectors_, pairwise_coefficients(model),
                                      model.intercept_, model._gamma,
                                      n_classes=len(model.classes_))(sets.f["val"][check]),
                                  model.predict(sets.f["val"][check])))
    return {"before": before, "after": after, "training": info}


# ---------- the models ----------
def logistic(sets: Sets, options: Options) -> tuple:
    start = time.perf_counter()
    model = LogisticRegression(max_iter=2000, C=1.0, solver="lbfgs", random_state=SEED)   # L2
    model.fit(sets.f["fit"], sets.y["fit"], sample_weight=sets.weight)
    info = {"C": 1.0, "max_iter": 2000, "iterations": int(model.n_iter_.max()),
            "seconds": round(time.perf_counter() - start, 1)}
    return model, info, "linear"


def random_forest(sets: Sets, options: Options) -> tuple:
    model, info = train_forest(sets, options.jobs, 300, None)
    return model, info, "forest"


def boosted(sets: Sets, options: Options, library: str) -> tuple:
    start = time.perf_counter()
    config = dict(n_estimators=300, max_depth=6, learning_rate=0.05, subsample=0.8,
                  random_state=SEED, n_jobs=options.jobs)
    if library == "xgboost":
        model = xgboost.XGBClassifier(tree_method="hist", **config)
    else:
        model = lightgbm.LGBMClassifier(subsample_freq=1, verbose=-1, **config)
    model.fit(sets.f["fit"], sets.y["fit"], sample_weight=sets.weight)
    return model, {**config, "seconds": round(time.perf_counter() - start, 1)}, library


def linear_svm(sets: Sets, options: Options) -> tuple:
    start = time.perf_counter()
    model = LinearSVC(C=1.0, max_iter=20_000, random_state=SEED)
    model.fit(sets.f["fit"], sets.y["fit"], sample_weight=sets.weight)
    info = {"C": 1.0, "seconds": round(time.perf_counter() - start, 1)}
    if hasattr(model, "n_iter_"):
        info["iterations"] = int(np.max(model.n_iter_))
    return model, info, "linear"


def rbf_rows(y: np.ndarray, size: int, cap: float = MINORITY_CAP, seed: int = SEED,
             n_classes: int | None = None) -> np.ndarray:
    """Rows of the training beats the RBF SVM is trained on, sorted: `size`
    beats, stratified. Keeps exact N-majority / minority-cap behavior for beat &
    beat7, and balances equally across classes when class 0 is not majority
    (e.g. rhythm)."""
    rng = np.random.default_rng(seed)
    k = len(CLASSES) if n_classes is None else n_classes
    part = [np.flatnonzero(y == c) for c in range(k)]
    if len(y) and len(part[0]) / len(y) < 0.5:
        per_class = max(1, size // max(k, 1))
        chosen = [rng.choice(p, min(per_class, len(p)), replace=False) for p in part if len(p)]
        return np.sort(np.concatenate(chosen)) if chosen else np.arange(0, dtype=np.int64)
    minority = sum(len(p) for p in part[1:])
    share = min(1.0, cap * size / minority) if minority else 1.0
    chosen = [rng.choice(p, int(share * len(p) + 0.5), replace=False) for p in part[1:] if len(p)]
    fill = max(size - sum(len(c) for c in chosen), 0)
    normal = rng.choice(part[0], min(fill, len(part[0])), replace=False) if len(part[0]) else part[0]
    return np.sort(np.concatenate([normal, *chosen]))


def svm_rbf(sets: Sets, options: Options) -> tuple:
    """SVC on a stratified sample of the training beats (rbf_rows)."""
    y, start = sets.y["fit"], time.perf_counter()
    rows = rbf_rows(y, options.rbf_sample, n_classes=len(sets.classes))
    model = SVC(kernel="rbf", C=1.0, gamma="scale", cache_size=512, random_state=SEED)
    model.fit(sets.f["fit"][rows], y[rows], sample_weight=sets.weight[rows])
    info = {"kernel": "rbf", "C": 1.0, "gamma": "scale", "trained_on": int(len(rows)),
            "sample": {c: int((y[rows] == k).sum()) for k, c in enumerate(sets.classes)},
            "support_vectors": int(model.dual_coef_.shape[1]), "seconds": round(time.perf_counter() - start, 1)}
    return model, info, "rbf"


def nested_trees(model, library: str) -> Forest:
    """The dumped trees of a boosted model, as a Forest."""
    booster = model.get_booster() if library == "xgboost" else model.booster_
    if library == "xgboost":
        trees = [json.loads(tree) for tree in booster.get_dump(dump_format="json")]
        config = json.loads(booster.save_config())
        base = json.loads(config["learner"]["learner_model_param"]["base_score"])
        base = base if isinstance(base, list) else [base] * model.n_classes_
        return Forest.from_nested(trees, model.n_classes_, "xgb", base)
    return Forest.from_nested([info["tree_structure"] for info in booster.dump_model()["tree_info"]],
                              model.n_classes_, "lgbm")


MODELS = {
    "1": ("Logistic Regression", logistic),
    "2": ("Random Forest", random_forest),
    "3x": ("XGBoost", lambda s, o: boosted(s, o, "xgboost")),
    "3l": ("LightGBM", lambda s, o: boosted(s, o, "lightgbm")),
    "4l": ("Linear SVM", linear_svm),
    "4r": ("RBF SVM", svm_rbf),
}


def line(stage: str, block: dict) -> str:
    return (f"  {stage:7s} {block.get('size_bytes', 0) / 1024:10.1f} KB  "
            + "  ".join(f"{t} macro-F1 {block['accuracy'][t]['macro_f1']:.3f}"
                        for t in TESTS if t in block.get("accuracy", {}))
            + (f"  port check {block['port_check']:.4f}" if "port_check" in block else ""))


def run_tag(task: str, tag: str) -> str:
    clean = "".join(c if c.isalnum() or c in "-_" else "_" for c in tag.strip())
    if task == "beat7":
        clean = clean or BEAT7_TAG
        if not clean.startswith(BEAT7_TAG):
            clean = f"{BEAT7_TAG}_{clean}"
    return clean


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--task", choices=tuple(common_data.TASK_CLASSES), default="beat",
                        help="beat (3-class N/S/V), beat7 (7-class N/L/R/S/V/F/Q), or "
                             "rhythm (6-class SR/AFIB/AFL/BRADY/TACHY/OTHER)")
    parser.add_argument("--models", default=",".join(MODELS), help="models to train, comma separated")
    parser.add_argument("--jobs", type=int, default=4, help="threads of the tree libraries and the forest")
    parser.add_argument("--smoke", action="store_true", help="dry run on a few beats")
    parser.add_argument("--augment", default="",
                        help="change a share of the training beats while training: all, or any of "
                             "noise, rate, polarity (default: none)")
    parser.add_argument("--augment-share", type=float, default=0.5,
                        help="share of the training beats each augmentation is applied to (default 0.5)")
    parser.add_argument("--snr", default="12,24", help="SNR range in dB of the noise (default 12,24)")
    parser.add_argument("--tag", default="",
                        help="keep this run apart from the plain one: models/trained_models/<tag>/ and "
                             "docs/common_results/<model>_<tag>.json")
    args = parser.parse_args()
    global TASK, CLASSES, MODEL_DIR, TAG, SMOKE
    TASK = args.task
    CLASSES = common_data.classes_for(TASK)
    SMOKE = args.smoke
    TAG = run_tag(TASK, args.tag)
    base_dir = MODELS_DIR / ("rhythm_models" if TASK == "rhythm" else "trained_models")
    MODEL_DIR = (base_dir / TAG) if TAG else base_dir
    low, high = sorted(float(value) for value in args.snr.split(","))
    augmentation = {kind: args.augment_share for kind in augment.kinds(args.augment)}
    options = Options(args.jobs, args.smoke)
    keys = list(MODELS) if args.smoke else [key.strip() for key in args.models.split(",")]
    sets = Sets(args.smoke, augmentation, (low, high), task=TASK)
    prefix = "rhythm_" if TASK == "rhythm" else ""
    for key in keys:
        name, build = MODELS[key]
        print(f"\n=== model {key} [{TASK}]: {name} ===", flush=True)
        model, info, kind = build(sets, options)
        if kind == "linear":
            result = linear_pipeline(model, sets, info)
        elif kind == "forest":
            result = forest_pipeline(model, sets, info, Forest.from_sklearn(model), "scikit-learn, float64")
            if key == "2":
                small, small_info = small_forest(sets, options)
                result["small"] = forest_pipeline(
                    small, sets, small_info, Forest.from_sklearn(small),
                    f"{SMALL_TREES} trees, depth {small_info['max_depth']} — library, float64")
                result["small"]["save"] = save(key, small, "model_small.joblib")
                result["after"] = result["small"]["after"]    # the port is of the small forest
                del small
        elif kind == "rbf":
            result = rbf_pipeline(model, sets, info, options)
        else:
            result = forest_pipeline(model, sets, info, nested_trees(model, kind), f"{name}, float64")
        result.update(key=key, name=name, task=TASK, classes=list(CLASSES),
                      test_sets=[t for t in TESTS if len(sets.y.get(t, []))],
                      test_beats={t: int(len(sets.y[t])) for t in TESTS},
                      save=save(key, model))
        print(line("before", result["before"]), flush=True)
        if "small" in result:
            print(line("small", result["small"]["before"]), flush=True)
        print(line("after", result["after"]), flush=True)
        if not args.smoke:
            out_dir = MODEL_DIR / key
            out_dir.mkdir(parents=True, exist_ok=True)
            result["training"]["augmentation"] = {kind: int(count) for kind, count in sets.augmented.items()}
            (out_dir / f"{prefix}{key}{'_' + TAG if TAG else ''}.json").write_text(
                json.dumps(result, indent=2), encoding="utf-8")
        del model, result
        gc.collect()


if __name__ == "__main__":
    main()
