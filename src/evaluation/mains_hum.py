"""Mains hum on the device: test A with 50 Hz added to every beat, through
the firmware's filters and into the INT8 networks.

The networks were trained on beats as the dataset's filter left them, with
50 Hz cut by 18.6 dB. On the device the signal goes through the firmware's
biquads instead (deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino — read here as
src/evaluation/frequency_response.py reads them), and whether the mains
reaches the network is decided there. This measures what it costs. Every
beat of test A gets a 50 Hz sine of a random phase at four amplitudes — in
the units of the beat, where the record's standard deviation is 1 — alone
or with its harmonics, and is given to the network as each filter leaves it:

    none              the beat with the hum, unfiltered — how much hum a network takes at all
    band-pass         through the firmware's 0.5-40 Hz biquads
    as in the sketch  through every biquad the sketch runs: the band-pass and its notch

    python -I src/evaluation/mains_hum.py                 # every saved beat network
    python -I src/evaluation/mains_hum.py --models 6,7 --quick
    python -I src/evaluation/mains_hum.py --tag aug

Writes docs/common_results/mains_hum[_<tag>].json and prints a table for
every network: macro-F1 and accuracy on test A, next to the same network
on the same beats without hum.

What is left out: the device z-scores after filtering, so a large hum
shrinks the beat a little — by 6 % at the largest amplitude here — and the
device's R detector, which a hum may disturb and which is not scored yet.
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")   # before TensorFlow is imported

import numpy as np  # noqa: E402
import scipy.signal as sps  # noqa: E402

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import SAMPLING_RATE_HZ  # noqa: E402
from src.evaluation import common_bench as bench  # noqa: E402
from src.evaluation.frequency_response import NOTCH, firmware_sections  # noqa: E402
from src.evaluation.noise_robustness import KEYS, RESULTS_DIR  # noqa: E402
from src.models import candidates, common_data  # noqa: E402
from src.models.train_common_nn import FILES, MODEL_DIR, Data, inputs, is_sequence  # noqa: E402

MAINS = 50.0                                   # Hz; the grid the device is built for
AMPLITUDES = (0.1, 0.25, 0.5, 1.0)             # of the record's standard deviation
HARMONICS = ((100.0, -12.0), (150.0, -20.0))   # frequency, dB relative to the fundamental
CONDITIONS = ("50 Hz", "50 Hz + harmonics")
QUICK = 20                                     # --quick: every twentieth beat of test A
PAD = 350                                      # samples mirrored on either side of a window
CHUNK = 4000                                   # beats filtered at a time
SEED = 42


def hum(shape: tuple, amplitude: float, harmonics: bool) -> np.ndarray:
    """(beats, samples) of mains hum, the phase drawn per beat. The seed is
    the same for every filter, so each is given the same hum."""
    time = np.arange(shape[1])[None, :] / SAMPLING_RATE_HZ
    out = np.zeros(shape, dtype=np.float64)
    for frequency, relative in [(MAINS, 0.0)] + (list(HARMONICS) if harmonics else []):
        phase = np.random.default_rng([SEED, int(frequency)]).uniform(0, 2 * np.pi, size=(shape[0], 1))
        out += amplitude * 10 ** (relative / 20) * np.sin(2 * np.pi * frequency * time + phase)
    return out


def through(sections: list, windows: np.ndarray) -> np.ndarray:
    """Windows as a chain of biquads leaves them. The device filters a
    stream that was running before the window began; here every window is
    extended by a mirrored second on either side, so the filters start from
    a continuous signal and not from rest."""
    if not sections:
        return windows.astype(np.float32)
    padded = np.pad(windows, ((0, 0), (PAD, PAD)), mode="reflect")
    out = np.empty(windows.shape, dtype=np.float32)
    for start in range(0, len(padded), CHUNK):
        piece = padded[start:start + CHUNK]
        for _, b, a in sections:
            piece = sps.lfilter(b, a, piece, axis=1)
        out[start:start + CHUNK] = piece[:, PAD:-PAD]
    return out


def filters(sections: list) -> list:
    """[(name, chain)] — the filters a beat can be given to a network through."""
    band_pass = [part for part in sections if part[0] != NOTCH]
    out = [("none", []), ("band-pass", band_pass)]
    if len(band_pass) != len(sections):
        out.append(("as in the sketch", sections))
    return out


def measure(key: str, blob: bytes, beats: dict, data: Data, quick: bool, chains: list) -> dict:
    """{filter: {condition: metrics}} of one INT8 network on test A — without
    hum, and with it at every amplitude."""
    take = slice(None, None, QUICK) if quick else slice(None)
    rows, y = data.rows["mitbih"][take], data.y["mitbih"][take]
    x = inputs(beats, rows, is_sequence(key), data.rr)
    clean = x["window"][:, :, 0].astype(np.float64)
    table = {}
    for name, chain in chains:
        def fed(windows):  # noqa: E306
            return {**x, "window": through(chain, windows)[:, :, None]}
        table[name] = {"clean": bench.metrics(y, bench.predict(blob, fed(clean)))}
        for label in CONDITIONS:
            for amplitude in AMPLITUDES:
                noisy = clean + hum(clean.shape, amplitude, label.endswith("harmonics"))
                table[name][f"{label}, {amplitude:g}"] = bench.metrics(y, bench.predict(blob, fed(noisy)))
    peak = float(np.median(np.abs(clean).max(axis=1)))     # the R peak of a typical beat, the amplitudes' units
    return {"key": key, "name": candidates.MODELS[key][0], "beats": int(len(y)), "r_peak": peak, "table": table}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default="",
                        help="beat networks to measure, comma separated (default: every one whose result "
                             "file docs/common_results/<model>[_<tag>].json exists)")
    parser.add_argument("--tag", default="", help="the run kept apart with --tag by the training script")
    parser.add_argument("--quick", action="store_true", help=f"every {QUICK}th beat of test A")
    args = parser.parse_args()

    suffix = f"_{args.tag}" if args.tag else ""
    directory = MODEL_DIR / args.tag if args.tag else MODEL_DIR
    wanted = [key.strip() for key in args.models.split(",") if key.strip()] or KEYS
    keys = [key for key in wanted if not is_sequence(key) and (
        (directory / key / f"{key}{suffix}.json").exists() or (RESULTS_DIR / f"{key}{suffix}.json").exists())]
    if not keys:
        raise SystemExit("no saved beat network to measure")
    chains = filters(firmware_sections())

    beats = common_data.load_beats()
    results = {}
    for key in keys:
        data = Data(key, beats, tests_only=True)
        blob = (directory / key / FILES["after"]).read_bytes()
        results[key] = measure(key, blob, beats, data, args.quick, chains)
        del data

    conditions = list(next(iter(results.values()))["table"]["none"])
    for result in results.values():
        print(f"\nmodel {result['key']} — {result['name']} (INT8, {result['beats']:,} beats of test A; the median "
              f"R peak is {result['r_peak']:.1f} in the units of the amplitudes)")
        print(f"{'':24s}" + "".join(f"{name:>24s}" for name, _ in chains))
        for condition in conditions:
            print(f"{condition:24s}" + "".join(
                f"{m['macro_f1']:.3f} ({100 * m['accuracy']:.1f} %)".rjust(24)
                for m in (result["table"][name][condition] for name, _ in chains)))
    target = RESULTS_DIR / f"mains_hum{suffix}{'_quick' if args.quick else ''}.json"
    target.write_text(json.dumps({"mains_hz": MAINS, "amplitudes": list(AMPLITUDES), "harmonics": list(HARMONICS),
                                  "sketch_filters": [name for name, _, _ in firmware_sections()],
                                  "models": results}, indent=2), encoding="utf-8")
    print(f"\nwritten to {target}")


if __name__ == "__main__":
    main()
