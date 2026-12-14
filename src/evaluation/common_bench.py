"""Measurement for the models trained on the common dataset.

Everything the ten-model comparison reports is measured here, the same way
for every model:

  size         bytes of the artifact (a .tflite blob, a pickled model)
  accuracy     accuracy, macro-F1 and per-class P / R / F1 on two test sets
  latency      one invocation per sample, the interpreter reused, 2 threads —
               the configuration of deploy/tflite/benchmark.py
  RAM          for a TFLite model: the bytes of every tensor that is not a
               constant — the activations a TFLite Micro tensor arena has to
               hold. `activation_bytes` sums them all (an upper bound) and
               `arena_estimate` keeps only those alive at the busiest op
               (about what the arena planner needs)
  operators    the ops of a TFLite model, to see what a microcontroller runtime
               must provide

Inputs are passed as a dict keyed by the Keras input names; the TFLite
model's own input order differs (rr comes before window) and is resolved
by name.

TensorFlow is imported only inside the TFLite functions, so the classical
models can be measured without it.
"""
import pickle
import re
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import (accuracy_score, classification_report,  # noqa: F401
                             confusion_matrix, f1_score)

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.models.common_data import CLASSES, TESTS  # noqa: E402

THREADS = 2
N_TIME = 2000                 # samples timed for the latency statistics, as in benchmark.py
KB = 1024
_WIDTH = {0: 4, 1: 2, 2: 4, 3: 1, 4: 8, 6: 1, 7: 2, 9: 1, 10: 8, 14: 4, 15: 8}   # TFLite type -> bytes


def metrics(y_true: np.ndarray, y_pred: np.ndarray, classes=CLASSES) -> dict:
    """Accuracy, macro-F1, per-class precision / recall / F1, confusion matrix."""
    k = len(classes)
    report = classification_report(y_true, y_pred, labels=range(k),
                                   output_dict=True, zero_division=False)
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, labels=range(k),
                                   average="macro", zero_division=0)),
        "per_class": {cls: {"precision": float(report[str(c)]["precision"]),
                            "recall": float(report[str(c)]["recall"]),
                            "f1": float(report[str(c)]["f1-score"])}
                      for c, cls in enumerate(classes)},
        "confusion": confusion_matrix(y_true, y_pred, labels=range(k)).tolist(),
    }


# ---------- TFLite ----------
def convert(model, feed=None, int8: bool = True) -> bytes:
    """TFLite bytes of a Keras model. With int8, full-integer post-training
    quantization — weights and activations — calibrated on `feed`, a callable
    yielding lists of input arrays, in the model's input order. Tries the
    legacy quantizer v1 used first and the current one when that one refuses
    the graph.

    The converter hands a calibration sample to the graph by position and in
    the graph's own input order — which is not the model's: rr comes before
    window, and a sequence model's five beats come in no order at all. The
    samples are therefore reordered here, by input name, into the order the
    float model shows. Given in the model's order, TensorFlow 2.22 converts
    them only through a fallback, and Colab's 2.21 fails on them."""
    import tensorflow as tf

    def converter(quantized: bool, legacy: bool, samples=None):
        conv = tf.lite.TFLiteConverter.from_keras_model(model)
        if quantized:
            conv.optimizations = [tf.lite.Optimize.DEFAULT]
            conv.representative_dataset = samples
            conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
            conv.inference_input_type = conv.inference_output_type = tf.int8
            conv.experimental_new_quantizer = not legacy
        return conv

    if not int8:
        return converter(False, True).convert()

    names = [tensor.name.split(":")[0] for tensor in model.inputs]
    float32 = tf.lite.Interpreter(model_content=converter(False, True).convert())
    positions = [names.index(_match(d["name"], dict.fromkeys(names))) for d in float32.get_input_details()]

    def calibration():
        """The samples in the graph's input order, as a callable that yields
        them; None when there are none to calibrate on."""
        if feed is None:
            return None
        return lambda: ([sample[position] for position in positions] for sample in feed())

    try:
        return converter(True, True, calibration()).convert()
    except Exception:  # noqa: BLE001 — the current quantizer is the fallback
        return converter(True, False, calibration()).convert()


def _match(name: str, arrays: dict) -> str:
    """The Keras input a TFLite input tensor belongs to: its name ends with
    the input layer's name (serving_default_window -> window,
    serving_default_rr_int8 -> rr)."""
    name = re.sub(r"_(int8|uint8|int16)$", "", name.split(":")[0])
    for key in arrays:
        if re.search(rf"(^|_){key}$", name):
            return key
    raise KeyError(f"no input named {name!r} in {list(arrays)}")


def _length(arrays) -> int:
    return len(next(iter(arrays.values())) if isinstance(arrays, dict) else arrays[0])


def _quantized_input(details: dict, value: np.ndarray) -> np.ndarray:
    """Rows of an input in the tensor's dtype: rounded onto the int8 grid of
    a quantized input, as TFLite Micro does on the device."""
    if details["dtype"] in (np.int8, np.uint8):
        scale, zero = details["quantization"]
        return np.clip(np.round(value / (scale + 1e-12)) + zero, -128, 127).astype(details["dtype"])
    return value.astype(details["dtype"])


def _interpreter(blob: bytes, batch: int, threads: int):
    """An interpreter with every input resized to `batch`, its input details
    and its output details."""
    import tensorflow as tf

    interpreter = tf.lite.Interpreter(model_content=blob, num_threads=threads)
    for details in interpreter.get_input_details():
        interpreter.resize_tensor_input(details["index"], [batch] + list(details["shape"][1:]))
    interpreter.allocate_tensors()
    return interpreter, interpreter.get_input_details(), interpreter.get_output_details()[0]


def _feed(interpreter, inputs: list, arrays, start: int, stop: int) -> None:
    """set_tensor for every input, from rows start:stop of the arrays."""
    for position, details in enumerate(inputs):
        value = arrays[_match(details["name"], arrays)] if isinstance(arrays, dict) else arrays[position]
        interpreter.set_tensor(details["index"],
                               _quantized_input(details, np.ascontiguousarray(value[start:stop])))


def predict(blob: bytes, arrays, batch: int = 256) -> np.ndarray:
    """Class ids of a TFLite model over its input arrays: a dict keyed by
    the Keras input names, or a list in the model's input order."""
    total = _length(arrays)
    out = np.empty(total, dtype=np.int64)
    interpreter = inputs = output = None
    for start in range(0, total, batch):
        stop = min(start + batch, total)
        if stop - start != batch:                       # the last, shorter batch
            interpreter = None
        if interpreter is None:
            interpreter, inputs, output = _interpreter(blob, stop - start, THREADS)
        _feed(interpreter, inputs, arrays, start, stop)
        interpreter.invoke()
        out[start:stop] = np.argmax(interpreter.get_tensor(output["index"]), axis=1)
    return out


def latency_ms(blob: bytes, arrays, n: int = N_TIME) -> dict:
    """Mean / median / p95 milliseconds per sample, one invocation at a time."""
    interpreter, inputs, output = _interpreter(blob, 1, THREADS)
    count = min(n, _length(arrays))
    for i in range(min(10, count)):                     # warm-up
        _feed(interpreter, inputs, arrays, i, i + 1)
        interpreter.invoke()
    times = []
    for i in range(count):
        t0 = time.perf_counter()
        _feed(interpreter, inputs, arrays, i, i + 1)
        interpreter.invoke()
        interpreter.get_tensor(output["index"])
        times.append((time.perf_counter() - t0) * 1e3)
    times.sort()
    return {"mean": statistics.mean(times), "median": statistics.median(times),
            "p95": times[int(0.95 * len(times))]}


def _activations(blob: bytes) -> dict:
    """{tensor index: bytes} of every tensor of a TFLite model that is not a
    constant, at the batch size it was converted with (1)."""
    from tensorflow.lite.python import schema_py_generated as schema
    model = schema.Model.GetRootAsModel(bytearray(blob), 0)
    graph, sizes = model.Subgraphs(0), {}
    for i in range(graph.TensorsLength()):
        tensor = graph.Tensors(i)
        buffer = model.Buffers(tensor.Buffer())
        data = buffer.DataAsNumpy() if buffer is not None else None
        if getattr(data, "size", 0):                  # an array: a constant, lives in flash
            continue
        count = int(np.prod(tensor.ShapeAsNumpy())) if tensor.ShapeLength() else 1
        sizes[i] = count * _WIDTH.get(tensor.Type(), 4)
    return sizes


def activation_bytes(blob: bytes) -> int:
    """Bytes of every non-constant tensor of a TFLite model, summed — the
    most RAM its activations could ever take."""
    return sum(_activations(blob).values())


def arena_estimate(blob: bytes) -> int:
    """Bytes of activation memory alive at the busiest op — about what TFLite
    Micro's memory planner needs once freed tensors are reused, without the
    scratch buffers that convolution kernels ask for on top."""
    import tensorflow as tf

    interpreter = tf.lite.Interpreter(model_content=blob)
    sizes = _activations(blob)
    ops = interpreter._get_ops_details()  # noqa: SLF001
    first, last = {}, {}
    for op_id, op in enumerate(ops):
        for index in op["inputs"] + op["outputs"]:
            if index in sizes:
                first[index] = min(first.get(index, op_id), op_id)
                last[index] = max(last.get(index, op_id + 1), op_id + 1)
    live = [0] * (len(ops) + 1)
    for index, size in sizes.items():
        for op_id in range(first.get(index, 0), last.get(index, 0)):
            live[op_id] += size
    return max(live)


def operators(blob: bytes) -> list:
    """The ops of a TFLite model, each with how often it occurs."""
    import tensorflow as tf

    interpreter = tf.lite.Interpreter(model_content=blob)
    names = sorted(op["op_name"] for op in interpreter._get_ops_details())  # noqa: SLF001
    return [f"{name} x{names.count(name)}" for name in sorted(set(names))]


# ---------- scikit-learn and friends ----------
def pickle_bytes(model) -> int:
    return len(pickle.dumps(model, protocol=4))


def call_latency_ms(predict, sample, n: int = 300) -> dict:
    """Mean / median / p95 milliseconds of predicting one sample with a Python
    model, feature extraction not included."""
    for _ in range(3):
        predict(sample)
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        predict(sample)
        times.append((time.perf_counter() - t0) * 1e3)
    times.sort()
    return {"mean": statistics.mean(times), "median": statistics.median(times),
            "p95": times[int(0.95 * len(times))]}


def measure(predict, sets: dict, make_inputs=None) -> dict:
    """{test set: metrics} of a predictor over {name: (inputs, y)}."""
    out = {}
    for name, (inputs, y) in sets.items():
        prediction = predict(make_inputs(inputs) if make_inputs else inputs)
        out[name] = metrics(y, prediction)
    return out


TEST_NAMES = dict(zip(TESTS, ("MIT-BIH test (v1 test beats)", "common test (plus PTB-XL / Chapman normal)",
                            "SVDB + INCART test (expert labels)",
                            "CPSC 2018 + Challenge 2017 test (normal beats)")))
