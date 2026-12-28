"""Training-time augmentation of the fit split.

Three changes a training beat may get while a model is trained. Each is
applied to a share of the training beats and never to a validation or test
beat (COMMON_FORMAT.md, sections 6.2, 7.2 and 10.3), and always to the same
beats for every model, so the comparison stays between architectures:

  polarity  the window is negated — the electrodes were swapped. A model
            trained on upright beats only calls the reversed ones S or V.
  rate      the window is taken down to 128 Hz and back, which is what a
            beat of SVDB looks like. Since most S beats come from SVDB, a
            model could learn "smooth = S"; with smooth beats of every class
            in the training set that shortcut is worth less.
  noise     a random 360-sample piece of the NSTDB noise bank
            (data/processed/nstdb_noise.npz, band-passed like the signal) is
            added at a random SNR: the piece is scaled so that its RMS is
            the window's RMS divided by 10^(SNR / 20), as in
            convert_nstdb.mix.

The master file is never touched: a training script augments its own copy of
the training windows once, before the first epoch, with a fixed seed.

    from src.models import augment
    chosen = augment.plan(len(x_fit), seed, {"noise": 0.5, "rate": 0.5, "polarity": 0.5})
    augment.apply(x_fit, chosen, seed)        # x_fit: (beats, ..., 360) float32
    augment.kinds("noise,rate")               # -> ["noise", "rate"]

`x_fit` may hold one window per beat or, for a sequence model, its five: a
row is then augmented as a whole — all five windows are flipped or smoothed
the same way, and each gets a piece of noise of its own.
"""
import sys
from pathlib import Path

import numpy as np
import scipy.signal as sps

sys.path.append(str(Path(__file__).resolve().parents[2]))

KINDS = ("polarity", "rate", "noise")
EXTRA_KINDS = ("shift",)
ALL_KINDS = KINDS + EXTRA_KINDS
DEFAULT_SNR_DB = (12.0, 24.0)   # the noise a quarter to a sixteenth of the signal
LOW_RATE = ((16, 45), (45, 16))  # 360 -> 128 -> 360 Hz, the rate of SVDB
MAX_SHIFT_SAMPLES = 20          # ±20 samples (~±55.6 ms @ 360 Hz: covers SVDB -16 & EDB +16 offsets)
CHUNK = 4_000 + 96              # rows augmented at a time, to keep memory flat


def kinds(text: str) -> list:
    """The augmentations a command line names: 'all' (polarity, rate, noise),
    or a comma-separated subset of KINDS / EXTRA_KINDS (e.g. 'all,shift');
    '' for none."""
    text = (text or "").strip().lower()
    if text in ("", "none"):
        return []
    if text == "all":
        return list(KINDS)
    out = []
    unknown = []
    for raw in text.split(","):
        item = raw.strip()
        if not item:
            continue
        if item == "all":
            for k in KINDS:
                if k not in out:
                    out.append(k)
        elif item in ALL_KINDS:
            if item not in out:
                out.append(item)
        else:
            unknown.append(item)
    if unknown:
        raise SystemExit(f"unknown augmentation(s): {', '.join(unknown)} — "
                         f"choose from {', '.join(ALL_KINDS)} or all")
    return out


def plan(rows: int, seed: int, share) -> dict:
    """{kind: positions} — the beats of a training set of `rows` that each
    augmentation is applied to. `share` maps a kind to the fraction of the
    beats that get it; the draws are independent, so a beat may get two or
    more."""
    rng = np.random.default_rng(seed)
    out = {}
    for kind in ALL_KINDS:
        fraction = float(share.get(kind, 0)) if hasattr(share, "get") else 0
        if fraction > 0 and rows:
            out[kind] = rng.permutation(rows)[:int(round(fraction * rows))]
    return out


def _rms(windows: np.ndarray) -> np.ndarray:
    return np.sqrt(np.mean(np.square(windows, dtype=np.float64), axis=-1))


def _smooth(windows: np.ndarray) -> np.ndarray:
    """Windows taken down to the lower rate and back up again."""
    down = sps.resample_poly(windows, *LOW_RATE[0], axis=-1, padtype="line")
    return sps.resample_poly(down, *LOW_RATE[1], axis=-1, padtype="line").astype(np.float32)


def _shift(windows: np.ndarray, rng: np.random.Generator,
           max_shift: int = MAX_SHIFT_SAMPLES) -> np.ndarray:
    """Random edge-padded temporal shift up to ±max_shift samples (±16.7 ms)."""
    flat = windows.reshape(-1, windows.shape[-1])
    wlen = flat.shape[1]
    choices = np.array([k for k in range(-max_shift, max_shift + 1) if k != 0])
    shifts = rng.choice(choices, size=len(flat))
    out = np.empty_like(flat)
    for k in choices:
        mask = shifts == k
        if not np.any(mask):
            continue
        sub = flat[mask]
        if k > 0:
            out[mask, k:] = sub[:, :wlen - k]
            out[mask, :k] = sub[:, :1]
        else:
            ak = -k
            out[mask, :wlen - ak] = sub[:, ak:]
            out[mask, wlen - ak:] = sub[:, -1:]
    return out.reshape(windows.shape)


def apply(windows: np.ndarray, chosen: dict, seed: int,
          snr_db=DEFAULT_SNR_DB, bank=None) -> dict:
    """Augment, in place, the rows of `windows` that `plan` chose and return
    {kind: rows changed}. `windows` is (beats, ..., 360) float32 — one window
    per beat, or the five of a sequence model — with an optional trailing
    axis of one channel, as the networks take them. `bank` is the NSTDB noise bank
    of convert_nstdb.load_noise_bank(); it is loaded when noise is asked for
    and not given."""
    windows = np.asarray(windows)
    if windows.shape[-1] == 1:                 # (beats, ..., 360, 1): the networks' input tensor
        windows = windows[..., 0]
    if windows.shape[-1] != 360:
        raise ValueError(f"the last axis of the windows must hold 360 samples, not {windows.shape[-1]}")
    rng = np.random.default_rng(seed + 1)
    done = {}

    rows = chosen.get("polarity")
    if rows is not None and len(rows):
        windows[rows] *= -1
        done["polarity"] = int(len(rows))

    rows = chosen.get("rate")
    if rows is not None and len(rows):
        for start in range(0, len(rows), CHUNK):
            piece = rows[start:start + CHUNK]
            windows[piece] = _smooth(windows[piece])
        done["rate"] = int(len(rows))

    rows = chosen.get("shift")
    if rows is not None and len(rows):
        for start in range(0, len(rows), CHUNK):
            piece = rows[start:start + CHUNK]
            windows[piece] = _shift(windows[piece], rng)
        done["shift"] = int(len(rows))

    rows = chosen.get("noise")
    if rows is not None and len(rows):
        if bank is None:
            from src.data import convert_nstdb  # noqa: E402
            bank = convert_nstdb.load_noise_bank()[0]
        bank = np.asarray(bank, dtype=np.float32)
        for start in range(0, len(rows), CHUNK):
            piece = windows[rows[start:start + CHUNK]]                # (rows, ..., 360), a copy
            flat = piece.reshape(-1, windows.shape[-1])               # (windows, 360)
            count = len(flat)
            channel = rng.integers(0, len(bank), count)
            offset = rng.integers(0, bank.shape[1] - windows.shape[-1] + 1, count)
            cuts = bank[channel[:, None], offset[:, None] + np.arange(windows.shape[-1])]  # (windows, 360)
            snr = rng.uniform(*snr_db, count)
            level = _rms(flat) / 10 ** (snr / 20)
            flat += cuts * (level / np.maximum(_rms(cuts), 1e-12))[:, None]
            windows[rows[start:start + CHUNK]] = flat.reshape(piece.shape)
        done["noise"] = int(len(rows))
    return done


def describe(chosen: dict, snr_db=DEFAULT_SNR_DB) -> dict:
    """What a training log keeps of an augmentation: the share of the beats
    that got each change, and the range of the SNR."""
    rows = max((len(v) for v in chosen.values()), default=0)
    return {kind: {"beats": int(len(part)), "of": int(rows)} for kind, part in chosen.items()} | {
        "snr_db": list(snr_db) if "noise" in chosen else None}
