"""The neural networks of the ten-model comparison, built for conversion.

Every convolution is a Conv2D with (1, k) kernels on a (batch, 1, time, 1)
tensor — the pattern v1 needs, because TFLite's integer quantizer cannot
calibrate a graph whose first op is Conv1D. The sequence models (CNN + GRU,
Transformer) classify a beat from five consecutive beats, each given as its
own window input, and their recurrent and attention steps are written out
beat by beat with the basic layers TFLite Micro has integer kernels for:
Keras' own recurrent layers carry a loop that a microcontroller cannot run.

Every builder returns (model, inputs) — the list of input tensors a sample
provides:
    [window]                 morphology-only CNN
    [window, rr]             the beat models
    [w0 .. w4, rr]           the sequence models; w4 is the beat classified
"""
import sys
from pathlib import Path

import tensorflow as tf
from keras.saving import register_keras_serializable
from tensorflow import keras

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.models.common_data import CLASSES, CONTEXT  # noqa: E402

L = keras.layers
UNITS = 32                      # units of the recurrent / attention / dense heads
HEADS = 4                       # attention heads of the transformer


class Block:
    """A residual block of the tiny ResNet: two convolutions and a skip
    connection, then ReLU. The skip is a 1x1 convolution wherever the block
    changes the width or the length of its input."""

    def __init__(self, incoming: int, filters: int, kernel: int, strides: int):
        self.main = [
            L.Conv2D(filters, (1, kernel), strides=(1, strides), padding="same",
                     use_bias=False),
            L.BatchNormalization(), L.ReLU(),
            L.Conv2D(filters, (1, kernel), padding="same", use_bias=False),
            L.BatchNormalization()]
        self.skip = []
        if strides != 1 or incoming != filters:
            self.skip = [L.Conv2D(filters, (1, 1), strides=(1, strides), use_bias=False),
                         L.BatchNormalization()]

    def __call__(self, x):
        y = x
        for layer in self.main:
            y = layer(y)
        for layer in self.skip:
            x = layer(x)
        return L.ReLU()(L.Add()([y, x]))


class Morphology:
    """The layers that turn one beat window into a feature vector. Built
    once; a sequence model applies the same layers to each of its beats."""

    def __init__(self, kind: str):
        self.kind, self.steps = kind, []
        if kind == "cnn":
            for filters, kernel in ((16, 7), (32, 5), (64, 3)):
                self.steps += [L.Conv2D(filters, (1, kernel), padding="same", use_bias=False),
                               L.BatchNormalization(), L.ReLU(), L.MaxPooling2D((1, 2))]
        elif kind == "dscnn":            # depthwise + pointwise instead of a full convolution
            for filters, kernel in ((16, 7), (32, 5), (64, 3)):
                self.steps += [L.DepthwiseConv2D((1, kernel), padding="same", use_bias=False),
                               L.BatchNormalization(), L.ReLU(),
                               L.Conv2D(filters, (1, 1), use_bias=False),
                               L.BatchNormalization(), L.ReLU(), L.MaxPooling2D((1, 2))]
        elif kind == "resnet":
            self.steps += [L.Conv2D(16, (1, 7), padding="same", use_bias=False),
                           L.BatchNormalization(), L.ReLU(), L.MaxPooling2D((1, 2)),
                           Block(16, 16, 5, 1), Block(16, 32, 3, 2), Block(32, 64, 3, 2)]
        else:
            raise ValueError(f"unknown morphology {kind!r}")

    def __call__(self, window):
        x = L.Reshape((1, 360, 1))(window)
        for step in self.steps:
            x = step(x)
        return L.GlobalAveragePooling2D()(x)


def _head(features, rr=None):
    h = features if rr is None else L.Concatenate()([features, rr])
    h = L.Dense(UNITS, activation="relu")(h)
    return L.Dropout(0.3)(h)


def _output(h, n_classes: int = len(CLASSES)):
    return L.Dense(n_classes, activation="softmax", name="probabilities")(h)


def build_beat(kind: str, with_rr: bool, name: str, n_classes: int = len(CLASSES)):
    """A per-beat classifier: the morphology layers of `kind`, the four RR
    features when `with_rr`, a 32-unit dense head."""
    window = keras.Input((360, 1), name="window")
    inputs, rr = [window], None
    if with_rr:
        rr = keras.Input((4,), name="rr")
        inputs.append(rr)
    model = keras.Model(inputs, _output(_head(Morphology(kind)(window), rr), n_classes), name=name)
    return model, inputs


def sequence_inputs():
    windows = [keras.Input((360, 1), name=f"beat_{k}") for k in range(CONTEXT)]
    return windows + [keras.Input((4,), name="rr")]


def unrolled_gru(features: list, units: int):
    """The hidden state of a GRU after the last of `features` (one vector per
    beat), written out beat by beat. The first step has no previous state,
    which is the zero state of a GRU; 1 - z comes from a fixed rescaling."""
    x_z, h_z, x_r, h_r, x_h, h_h = (L.Dense(units) for _ in range(6))
    sigmoid, tanh = L.Activation("sigmoid"), L.Activation("tanh")
    add, mul = (lambda a, b: L.Add()([a, b])), (lambda a, b: L.Multiply()([a, b]))
    one_minus = L.Rescaling(-1.0, 1.0, trainable=False)
    h = None
    for x in features:
        z = sigmoid(x_z(x) if h is None else add(x_z(x), h_z(h)))
        r = sigmoid(x_r(x) if h is None else add(x_r(x), h_r(h)))
        candidate = tanh(x_h(x) if h is None else add(x_h(x), h_h(mul(r, h))))
        h = mul(z, candidate) if h is None else add(mul(one_minus(z), h), mul(z, candidate))
    return h


def build_cnn_gru(name: str, n_classes: int = len(CLASSES)):
    """A shared CNN encoder per beat, a GRU over the five beat vectors, then
    the RR features and the dense head."""
    inputs = sequence_inputs()
    encoder = Morphology("cnn")
    h = unrolled_gru([encoder(window) for window in inputs[:CONTEXT]], UNITS)
    model = keras.Model(inputs, _output(_head(h, inputs[CONTEXT]), n_classes), name=name)
    return model, inputs


@register_keras_serializable(package="CardioEdgeAI")
class AttentionProduct(L.Layer):
    """One product of the transformer's attention: `left @ right`, or
    `left @ right^T` with transpose_b, batch dimension kept as it is.

    Keras' Dot layer computes the same product and then restores the shape of
    its result with operations of its own; this layer adds nothing around the
    product, so the converted model holds one BATCH_MATMUL and nothing else."""

    def __init__(self, transpose_b: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.transpose_b = transpose_b

    def call(self, inputs):
        left, right = inputs
        return tf.matmul(left, right, transpose_b=self.transpose_b)

    def get_config(self):
        config = super().get_config()
        config["transpose_b"] = self.transpose_b
        return config


@register_keras_serializable(package="CardioEdgeAI")
class Stack(L.Layer):
    """`tf.stack(tensors, axis)` — one PACK operation. The built-in layers would
    first give every tensor a new dimension of its own, each at the price of a
    SHAPE, a STRIDED_SLICE, a PACK and a RESHAPE."""

    def __init__(self, axis: int = 0, **kwargs):
        super().__init__(**kwargs)
        self.axis = axis

    def call(self, inputs):
        return tf.stack(inputs, axis=self.axis)

    def get_config(self):
        config = super().get_config()
        config["axis"] = self.axis
        return config


def build_transformer(name: str, n_classes: int = len(CLASSES)):
    """A shared CNN encoder per beat and multi-head self-attention over the
    five beat vectors; the beat classified is the last one, which asks the
    other four for their attention.

    Every Dense layer reads a two-dimensional tensor, one beat vector per row,
    and the per-beat results are stacked where attention needs three
    dimensions. A Dense layer given three dimensions makes Keras flatten the
    tensor and build its shape back with GATHER and REDUCE_PROD operations —
    and REDUCE_PROD has no kernel in TFLite Micro, so the model would not run
    on the ESP32. The mathematics is the same either way."""

    inputs = sequence_inputs()
    encoder, width = Morphology("cnn"), UNITS // HEADS
    embed = L.Dense(UNITS)
    vectors = [embed(encoder(window)) for window in inputs[:CONTEXT]]   # (batch, units) each
    heads = []
    for _ in range(HEADS):
        query = L.Reshape((1, width))(L.Dense(width)(vectors[-1]))      # (batch, 1, width)
        key, value = L.Dense(width), L.Dense(width)
        keys = Stack(axis=1)([key(v) for v in vectors])                 # (batch, beats, width)
        values = Stack(axis=1)([value(v) for v in vectors])             # (batch, beats, width)
        scores = AttentionProduct(transpose_b=True)([query, keys])      # (batch, 1, beats)
        weights = L.Softmax(axis=-1)(L.Rescaling(width ** -0.5, trainable=False)(scores))
        heads.append(AttentionProduct()([weights, values]))             # (batch, 1, width)
    merged = L.Reshape((UNITS,))(L.Concatenate(axis=2)(heads))          # (batch, units)
    own = L.Add()([vectors[-1], L.Dense(UNITS)(merged)])
    model = keras.Model(inputs, _output(_head(own, inputs[CONTEXT]), n_classes), name=name)
    return model, inputs


def build_student(name: str, n_classes: int = len(CLASSES)):
    """The v1 two-branch architecture with a logit output, for distillation."""
    window, rr = keras.Input((360, 1), name="window"), keras.Input((4,), name="rr")
    model = keras.Model([window, rr], L.Dense(n_classes, name="logits")(
        _head(Morphology("cnn")(window), rr)), name=name)
    return model, [window, rr]


def with_softmax(student: keras.Model) -> keras.Model:
    """The deployable form of a distilled student: softmax over its logits."""
    return keras.Model(student.inputs, L.Softmax(name="probabilities")(student.outputs[0]),
                       name=student.name + "_deploy")


def uses_rr(key: str) -> bool:
    """Whether a model reads the four RR features — all but model 5."""
    return key != "5"


def build_tcn(name: str = "tiny_tcn", n_classes: int = len(CLASSES)):
    """Tiny Dilated Temporal Convolutional Network + RR (based on ECG-TCN 2021
    & Nature SciReports 2026). Uses 4D Conv2D(1, k) with dilation_rate=(1, d)
    so it stays fully INT8-quantizable and TFLite Micro friendly without GRU loops."""
    window = keras.Input((360, 1), name="window")
    rr = keras.Input((4,), name="rr")
    x = L.Reshape((1, 360, 1))(window)
    x = L.Conv2D(16, (1, 5), padding="same", use_bias=False)(x)
    x = L.BatchNormalization()(x)
    x = L.ReLU()(x)
    for dilation, filters in ((1, 16), (2, 24), (4, 32), (8, 32)):
        skip = x if x.shape[-1] == filters else L.Conv2D(filters, (1, 1), use_bias=False)(x)
        y = L.Conv2D(filters, (1, 3), dilation_rate=(1, dilation), padding="same", use_bias=False)(x)
        y = L.BatchNormalization()(y)
        y = L.ReLU()(y)
        y = L.Conv2D(filters, (1, 3), dilation_rate=(1, dilation), padding="same", use_bias=False)(y)
        y = L.BatchNormalization()(y)
        x = L.ReLU()(L.Add()([y, skip]))
    feats = L.GlobalAveragePooling2D()(x)
    model = keras.Model([window, rr], _output(_head(feats, rr), n_classes), name=name)
    return model, [window, rr]


def build_model(key: str, n_classes: int = len(CLASSES)):
    """Build any neural model (5..11 or 10kd) with `n_classes` outputs."""
    builders = {
        "5": lambda: build_beat("cnn", False, "morph_cnn", n_classes),
        "6": lambda: build_beat("cnn", True, "two_branch", n_classes),
        "7": lambda: build_beat("dscnn", True, "ds_cnn", n_classes),
        "8": lambda: build_beat("resnet", True, "resnet", n_classes),
        "9": lambda: build_cnn_gru("cnn_gru", n_classes),
        "10": lambda: build_transformer("transformer", n_classes),
        "10kd": lambda: build_student("student", n_classes),
        "11": lambda: build_tcn("tiny_tcn", n_classes),
    }
    if key not in builders:
        raise ValueError(f"unknown neural model key {key!r}")
    return builders[key]()


# key -> (name, builder, sequence?)
MODELS = {
    "5": ("1D CNN, morphology only", lambda: build_beat("cnn", False, "morph_cnn"), False),
    "6": ("Two-branch 1D-CNN + RR", lambda: build_beat("cnn", True, "two_branch"), False),
    "7": ("Depthwise-separable 1D-CNN + RR", lambda: build_beat("dscnn", True, "ds_cnn"), False),
    "8": ("Tiny ResNet-1D + RR", lambda: build_beat("resnet", True, "resnet"), False),
    "9": ("1D-CNN + GRU (5 beats)", lambda: build_cnn_gru("cnn_gru"), True),
    "10": ("Tiny Transformer (5 beats)", lambda: build_transformer("transformer"), True),
    "11": ("Tiny Dilated TCN + RR", lambda: build_tcn("tiny_tcn"), False),
}
STUDENT = ("10kd", "Distilled student (two-branch CNN + RR)")
