"""The filters between the electrode and the network: how much of a frequency
the dataset's signal path keeps, and how much the firmware's does.

The dataset (src/data/preprocess.py) is a zero-phase fourth-order
Butterworth band-pass of 0.5-40 Hz, run forwards and backwards. The
firmware (deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) is what a
microcontroller can do sample by sample: biquads, read here from the
sketch's own numbers, so that a change there shows up here. A network has
only ever seen beats as the dataset filters them; where the two responses
are far apart, the device shows it something it was not trained on.

    python -I src/evaluation/frequency_response.py             # the table; docs/common_results/filters.json
    python -I src/evaluation/frequency_response.py --figure docs/figures/filters.png

Prints, from 0.5 to 40 Hz, how far each response moves from its gain at
5 Hz and how far the firmware is from the dataset; then what each does to
50 and 60 Hz — the mains fundamental, where the world's grids are — and to
its harmonics up to the Nyquist frequency.

A response is a magnitude: the firmware's single-pass filters delay the
signal where the dataset's do not, which is not shown here. The R peaks of
the device come from the firmware's own filtered signal, so the window it
cuts is centred as the dataset's is; what differs is its shape.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import scipy.signal as sps

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import FILTER_HIGH_HZ, FILTER_LOW_HZ, FILTER_ORDER, SAMPLING_RATE_HZ  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SKETCH = ROOT / "deploy" / "esp32" / "CardioEdgeAI" / "CardioEdgeAI.ino"
RESULTS = ROOT / "docs" / "common_results" / "filters.json"
PASS_BAND = (FILTER_LOW_HZ, FILTER_HIGH_HZ)     # what the dataset keeps
REFERENCE = 5.0                                 # the gain every pass-band number is measured from
GRID = (0.5, 1.0, 5.0, 10.0, 20.0, 30.0, 35.0, 40.0, 45.0, 50.0, 60.0, 100.0, 150.0)
MAINS = (50.0, 60.0)
HARMONICS = (100.0, 150.0)
NOTCH = "g_notch"                                # the sketch's mains notch, when it has one


def dataset_response(freq: np.ndarray) -> np.ndarray:
    """Magnitude of the dataset's filter at the given frequencies: forwards
    and backwards, so the magnitude is squared."""
    sos = sps.butter(FILTER_ORDER, [FILTER_LOW_HZ, FILTER_HIGH_HZ], btype="bandpass",
                     fs=SAMPLING_RATE_HZ, output="sos")
    return np.abs(sps.sosfreqz(sos, worN=freq, fs=SAMPLING_RATE_HZ)[1]) ** 2


def firmware_sections(path: Path = SKETCH) -> list:
    """[(name, b, a)] of the biquads the sketch filters with — in its own
    convention, y = b0*x + b1*x1 + b2*x2 - a1*y1 - a2*y2, which is the
    difference equation scipy's (b, a) describe. Stops if one is unstable,
    as the sketch would on the device."""
    text = path.read_text(encoding="utf-8")
    chain = re.search(r"float filtered = (.*?);", text, re.S)
    if chain is None:
        raise SystemExit(f"{path}: no line 'float filtered = ...' to read the filters from")
    sections = []
    for name in re.findall(r"runBiquad\((g_\w+),", chain.group(1)):
        numbers = re.search(rf"Biquad {name} = \{{([^}}]*)\}};", text, re.S)
        if numbers is None:
            raise SystemExit(f"{path}: no coefficients for {name}")
        values = [float(piece.strip().rstrip("f")) for piece in numbers.group(1).split(",")[:5]]
        b, a = np.array(values[:3]), np.r_[1.0, values[3:5]]
        if np.any(np.abs(np.roots(a)) >= 1):
            raise SystemExit(f"{path}: {name} is unstable — a pole lies outside the unit circle")
        sections.append((name, b, a))
    if not sections:
        raise SystemExit(f"{path}: the sketch filters with no biquad")
    return sections


def firmware_response(sections: list, freq: np.ndarray) -> np.ndarray:
    total = np.ones(len(freq))
    for _, b, a in sections:
        total *= np.abs(sps.freqz(b, a, worN=freq, fs=SAMPLING_RATE_HZ)[1])
    return total


def in_band(freq: np.ndarray, response: np.ndarray) -> dict:
    """Inside the pass band: the gain at the reference frequency, and how
    far the response rises and drops from it."""
    reference = 20 * np.log10(np.interp(REFERENCE, freq, response))
    inside = (freq >= PASS_BAND[0]) & (freq <= PASS_BAND[1])
    db = 20 * np.log10(response[inside]) - reference
    return {"at_reference_db": round(float(reference), 3),
            "rises_db": round(float(db.max()), 3), "drops_db": round(float(-db.min()), 3),
            "at_40_hz_db": round(float(20 * np.log10(np.interp(FILTER_HIGH_HZ, freq, response))
                                       - reference), 3)}


def db(value: float) -> str:
    return f"{20 * np.log10(value):7.1f} dB"


def figure(curves: dict, target: Path) -> None:
    """The responses to the Nyquist frequency, and the pass band alone."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _, axes = plt.subplots(2, 1, figsize=(9, 6.5),
                           gridspec_kw={"height_ratios": [3, 2]})
    fine = np.geomspace(PASS_BAND[0], SAMPLING_RATE_HZ / 2, 6000)
    for axis in axes:
        axis.axvspan(*PASS_BAND, color="#e8f0fe", zorder=0)
        for name, response in curves.items():
            axis.semilogx(fine, 20 * np.log10(np.maximum(response(fine), 1e-9)), label=name,
                          linewidth=1.6)
        axis.grid(True, which="both", alpha=0.3)
        axis.set_ylabel("gain (dB)")
    for line in MAINS:
        axes[0].axvline(line, color="crimson", linestyle=":", linewidth=1)
    axes[0].set_ylim(-60, 3)
    axes[0].set_xlim(PASS_BAND[0], SAMPLING_RATE_HZ / 2)
    axes[0].set_xlabel("frequency (Hz), log scale — dotted: 50 and 60 Hz")
    axes[0].legend(loc="lower left")
    axes[0].set_title("What reaches the network: the dataset's filter and the firmware's")
    axes[1].set_xlim(*PASS_BAND)
    axes[1].set_ylim(-8, 1)
    axes[1].set_xlabel("frequency (Hz) — the pass band alone")
    plt.tight_layout()
    plt.savefig(target, dpi=130)
    print(f"figure written to {target}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--figure", default="", help="also draw the responses to this file (.png)")
    parser.add_argument("--sketch", default=str(SKETCH), help="the sketch to read the biquads from")
    args = parser.parse_args()

    sections = firmware_sections(Path(args.sketch))
    band_pass = [part for part in sections if part[0] != NOTCH]     # the chain before the notch
    freq = np.geomspace(PASS_BAND[0], SAMPLING_RATE_HZ / 2, 4000)
    dataset = dataset_response(freq)
    firmware = firmware_response(sections, freq)
    inside = (freq >= PASS_BAND[0]) & (freq <= PASS_BAND[1])
    between = 20 * np.log10(firmware[inside]) - 20 * np.log10(dataset[inside])
    far = int(np.argmax(np.abs(between)))
    compared = len(band_pass) != len(sections)                    # the sketch has a notch to compare with

    print(f"sample rate {SAMPLING_RATE_HZ:g} Hz; the firmware of {Path(args.sketch).name}: "
          + ", ".join(name for name, _, _ in sections))
    print(f"\n{'frequency':>10}   {'dataset':>10}   " + f"{'firmware':>10}   "
          + (f"{'before the notch':>16}   " if compared else "") + f"{'firmware - dataset':>18}")
    table = {}
    for line in GRID:
        d, f = np.interp(line, freq, dataset), np.interp(line, freq, firmware)
        row = {"dataset_db": round(float(20 * np.log10(d)), 2),
               "firmware_db": round(float(20 * np.log10(f)), 2)}
        if compared:
            row["band_pass_db"] = round(float(20 * np.log10(np.interp(line, freq, firmware_response(band_pass, freq)))), 2)
        table[str(line)] = row
        print(f"{line:>12g}   {db(d)}   {db(f)}   "
              + (f"{row['band_pass_db']:>12.1f} dB   " if compared else "")
              + f"{20 * np.log10(f / d):>13.1f} dB   "
              + ("pass band" if PASS_BAND[0] <= line <= PASS_BAND[1]
                 else "mains" if line in MAINS else "harmonic" if line in HARMONICS else ""))
    print(f"\n0.5-{FILTER_HIGH_HZ:g} Hz: dataset {in_band(freq, dataset)}")
    print(f"              firmware {in_band(freq, firmware)}")
    print(f"              the two are at most {abs(between[far]):.2f} dB apart, at {freq[inside][far]:.2f} Hz")

    out = {"sample_rate": SAMPLING_RATE_HZ,
           "sketch": str(SKETCH.relative_to(ROOT)) if args.sketch == str(SKETCH) else args.sketch,
           "dataset": {"kind": f"Butterworth {FILTER_ORDER}, {FILTER_LOW_HZ:g}-{FILTER_HIGH_HZ:g} Hz, zero-phase",
                       "pass_band": in_band(freq, dataset)},
           "firmware": {"sections": [{"name": name, "b": b.tolist(), "a": a.tolist()} for name, b, a in sections],
                        "pass_band": in_band(freq, firmware)},
           "max_difference_db": {"pass_band": round(float(abs(between[far])), 3),
                                 "at_hz": round(float(freq[inside][far]), 2)},
           "table": table}
    if compared:
        out["band_pass_without_notch"] = {"pass_band": in_band(freq, firmware_response(band_pass, freq))}
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"written to {RESULTS}")
    if args.figure:
        curves = {"dataset: 0.5-40 Hz, zero-phase": lambda f: dataset_response(np.atleast_1d(f)),
                  "firmware: " + " + ".join(name[2:] for name, _, _ in sections):
                      lambda f: firmware_response(sections, np.atleast_1d(f))}
        if compared:
            curves["firmware before the notch"] = lambda f: firmware_response(band_pass, np.atleast_1d(f))
        figure(curves, Path(args.figure))


if __name__ == "__main__":
    main()
