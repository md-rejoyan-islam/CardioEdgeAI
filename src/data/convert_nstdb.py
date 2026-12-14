"""MIT-BIH Noise Stress Test Database -> the noise bank and the stressed beats.

NSTDB holds no labelled beats of its own and stays out of the master
(data/raw/COMMON_FORMAT.md, section 6.2). It gives two files:

1. data/processed/nstdb_noise.npz — the noise bank. Three half-hour tapes at
   360 Hz with two channels each — bw (baseline wander), em (electrode motion
   artifact), ma (muscle and EMG noise) — in mV, given the same 0.5-40 Hz
   band-pass as the ECG: a noise added to a filtered window has to be
   filtered itself. `mix` adds a 360-sample cut of one channel to a beat
   window at a chosen SNR — the RMS of the noise is the RMS of the window
   divided by 10^(SNR / 20). Training code uses it on part of the fit set
   only, never on val or test beats.

2. data/processed/nstdb_stress.npz — the stressed beats. Twelve records: the
   clean MIT-BIH records 118 and 119 with em noise at a nominal SNR of -6, 0,
   6, 12, 18 or 24 dB. The noise lies in the two-minute segments that follow
   the first five minutes, a noisy and a clean one alternately.
   A stressed record is its clean record sample for sample, plus a DC level
   of its own in every segment and the noise — measured: in every clean
   segment of all twelve records the two differ by one constant, down to the
   last sample. Therefore
     - the R peaks and the labels are those of the clean record's expert
       annotation (data/raw/mitdb/<record>.atr). The .atr files of the
       stressed 119 records are an older revision of that annotation: same
       beats and symbols, 25 R peaks up to 31 samples away;
     - the DC level is removed segment by segment before the band-pass, which
       would otherwise turn each of its twelve steps into a transient;
     - every beat carries the SNR measured on its own window,
       20 log10(rms of the clean window / rms of the noise window).
   The windows are cut and normalised exactly as in the master, so a model
   reads them as it reads the master beats. `X_clean` holds the same beats
   from the clean record for a paired comparison, normalised as the stressed
   record is — with its mean and standard deviation, not those of the clean
   record. So X and X_clean are the same window wherever the stressed record
   is clean, and differ only by the noise where it is not.
   Records 118 and 119 are MIT-BIH fit-split records: this file measures how a
   model stands up to noise, not how it generalises, and is never a main score.

Usage: python -I src/data/convert_nstdb.py
"""
import re
import sys
from pathlib import Path

import numpy as np
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_PROCESSED_DIR, DATA_RAW_DIR, DATASET_DIRS  # noqa: E402
from src.config import SAMPLING_RATE_HZ  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402

NOISE_BANK_PATH = DATA_PROCESSED_DIR / "nstdb_noise.npz"
STRESS_PATH = DATA_PROCESSED_DIR / "nstdb_stress.npz"
CLEAN_LEAD = "MLII"            # the lead II of records 118 / 119, the master's lead
NOISE_FLOOR_MV2 = 1e-10        # a noise RMS of 10 uV: below it a window counts as clean
MINUTE = 60 * SAMPLING_RATE_HZ
TAPES = {"bw": "baseline wander", "em": "electrode motion artifact",
         "ma": "muscle and EMG noise"}
# (kind, first minute, minute after the last): the first five minutes are
# clean, then noisy and clean segments of two minutes alternate to the end
SEGMENTS = [("clean", 0, 5)] + [("noisy" if k % 2 == 0 else "clean", 5 + 2 * k, 7 + 2 * k)
                                for k in range(13)]


# ---------- the noise bank ----------
def build_noise_bank(root: Path) -> dict:
    """Both channels of the three tapes, band-passed, in mV."""
    names, signals = [], []
    for tape in TAPES:
        rec = wfdb.rdrecord(str(root / tape))
        if rec.fs != SAMPLING_RATE_HZ:
            raise ValueError(f"{tape} is sampled at {rec.fs} Hz, not {SAMPLING_RATE_HZ}")
        for channel, lead in enumerate(rec.sig_name):
            signal = rec.p_signal[:, channel].astype(np.float64)
            if not np.isfinite(signal).all():
                raise ValueError(f"non-finite samples in {tape}:{lead}")
            names.append(f"{tape}:{lead}")
            signals.append(bandpass(signal).astype(np.float32))
    noise = np.stack(signals)
    return {"names": np.array(names), "noise": noise,
            "rms_mv": np.sqrt((noise.astype(np.float64) ** 2).mean(axis=1)).astype(np.float32)}


def load_noise_bank(root: Path = None):
    """(noise (6, n) float32, names) of the bank; built first when it is missing."""
    if not NOISE_BANK_PATH.exists():
        write_noise_bank(root or DATASET_DIRS["nstdb"])
    with np.load(NOISE_BANK_PATH, allow_pickle=False) as data:
        return data["noise"], data["names"]


def cut(noise: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A random 360-sample piece of a random channel of the bank."""
    channel = int(rng.integers(len(noise)))
    start = int(rng.integers(0, noise.shape[1] - common.WINDOW + 1))
    return noise[channel, start:start + common.WINDOW]


def mix(window: np.ndarray, noise_cut: np.ndarray, snr_db: float) -> np.ndarray:
    """A beat window with a piece of noise added at `snr_db`: the RMS of the
    noise is the RMS of the window divided by 10^(SNR / 20)."""
    window = np.asarray(window, dtype=np.float32)
    level = _rms(window) / 10 ** (snr_db / 20)
    return window + noise_cut * (level / max(_rms(noise_cut), 1e-12))


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def write_noise_bank(root: Path) -> None:
    bank = build_noise_bank(root)
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(NOISE_BANK_PATH, **bank)
    for name, rms in zip(bank["names"], bank["rms_mv"]):
        print(f"  {name:10s} RMS {rms:.3f} mV after the band-pass")


# ---------- the stressed records ----------
def stress_records(root: Path) -> list:
    """(record, clean MIT-BIH record, noise tape, nominal SNR in dB) of every
    stressed record, from the header note made by the `nst` program."""
    out = []
    for path in sorted(root.glob("*.hea")):
        notes = " ".join(wfdb.rdheader(str(path.with_suffix(""))).comments)
        found = re.search(r"from records (\d+) and (\w+) \(SNR = (-?\d+) dB\)", notes)
        if found:
            out.append((path.stem, found.group(1), found.group(2), int(found.group(3))))
    return out


def stressed_record(root: Path, name: str, clean_id: str):
    """(stressed record, clean record, noise) of one record, each band-passed
    at 360 Hz in mV, plus the kind of segment every sample lies in."""
    header = wfdb.rdheader(str(root / name))
    stressed = wfdb.rdsamp(str(root / name), channels=[
        common.find_lead(header.sig_name, CLEAN_LEAD)])[0][:, 0].astype(np.float64)
    clean_rec = wfdb.rdrecord(str(DATA_RAW_DIR / clean_id))
    clean = clean_rec.p_signal[:, common.find_lead(clean_rec.sig_name, CLEAN_LEAD)].astype(np.float64)
    if len(stressed) != len(clean):
        raise ValueError(f"{name}: {len(stressed)} samples against {len(clean)} in record {clean_id}")
    if not (np.isfinite(stressed).all() and np.isfinite(clean).all()):
        raise ValueError(f"{name}: non-finite samples")

    # the DC level of every segment: the median of (stressed - clean) inside it
    minute = np.arange(len(clean)) // MINUTE
    level = np.zeros_like(clean)
    kind = np.full(len(clean), -1, dtype=np.int8)
    for index, (_, first, after) in enumerate(SEGMENTS):
        inside = (minute >= first) & (minute < after)
        level[inside] = np.median((stressed - clean)[inside])
        kind[inside] = SEGMENTS[index][0] == "noisy"
    clean_filtered = bandpass(clean)
    stressed_filtered = bandpass(stressed - level)
    return stressed_filtered, clean_filtered, stressed_filtered - clean_filtered, kind


def stressed_beats(root: Path) -> dict:
    """Every annotated beat of the twelve stressed records, with the SNR
    measured on its own window. X is the stressed record z-scored like a
    record of the master; X_clean is the clean record under the same mean
    and standard deviation, so the two are equal in a clean segment."""
    out = {key: [] for key in ("X", "X_clean", "r", "y", "beat_sym", "noisy", "snr_db",
                               "record", "clean_record", "nominal_snr")}
    for name, clean_id, tape, nominal in stress_records(root):
        if tape != "em":
            raise ValueError(f"{name}: noise from tape {tape!r}, not em")
        stressed, clean, noise, kind = stressed_record(root, name, clean_id)
        ann = wfdb.rdann(str(DATA_RAW_DIR / clean_id), "atr")
        group = np.array([SYMBOL_TO_GROUP.get(s, "") for s in ann.symbol])
        is_beat = group != ""
        r_idx = np.asarray(ann.sample, dtype=np.int64)[is_beat]
        mean, std = stressed.mean(), stressed.std()      # the stressed record's statistics
        X, r_kept, kept = common.cut_beats(common.zscore(stressed, mean, std), r_idx)
        if not len(X):
            raise ValueError(f"{name}: no complete beat window")
        starts = r_kept - common.BEFORE
        rows = starts[:, None] + np.arange(common.WINDOW)[None, :]
        clean_windows = common.zscore(clean, mean, std)[rows]   # z-scored like X
        noise_windows = noise[rows]
        signal_power = (clean[rows] ** 2).mean(axis=1)          # mV, for the SNR
        noise_power = (noise_windows ** 2).mean(axis=1)
        # in a clean segment the noise is zero up to floating-point rounding
        heard = noise_power > NOISE_FLOOR_MV2
        snr = np.full(len(X), np.nan)
        snr[heard] = 10 * np.log10(signal_power[heard] / noise_power[heard])
        noisy = kind[r_kept]
        overall = 10 * np.log10((clean[kind == 1] ** 2).mean() / (noise[kind == 1] ** 2).mean())
        in_noise = snr[(noisy == 1) & heard]
        low, middle, high = np.nanpercentile(in_noise, [10, 50, 90])
        edge = int(((noisy == 0) & heard).sum())    # clean-segment beats whose window reaches into the noise
        print(f"  {name:8s} nominal {nominal:>3d} dB, measured over the noisy segments {overall:6.1f} dB | "
              f"{len(X):,} beats, {int((noisy == 1).sum()):,} of them in noise, their SNR "
              f"p10 {low:.1f}, median {middle:.1f}, p90 {high:.1f} dB | {edge} clean-segment beats "
              f"with noise in their window")

        out["X"].append(X)
        out["X_clean"].append(clean_windows.astype(np.float32))
        out["r"].append(r_kept)
        out["y"].append(group[is_beat][kept])
        out["beat_sym"].append(np.asarray(ann.symbol)[is_beat][kept])
        out["noisy"].append(noisy)
        out["snr_db"].append(snr.astype(np.float32))
        out["record"].append(np.full(len(X), f"nstdb:{name}"))
        out["clean_record"].append(np.full(len(X), f"mitdb:{clean_id}"))
        out["nominal_snr"].append(np.full(len(X), nominal, dtype=np.int16))
    return {key: np.concatenate(value) for key, value in out.items()}


def main() -> None:
    root = DATASET_DIRS["nstdb"]
    print("the noise bank")
    write_noise_bank(root)
    print(f"wrote {NOISE_BANK_PATH.name}")
    print("the stressed records")
    beats = stressed_beats(root)
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    partial = STRESS_PATH.with_name(STRESS_PATH.name + ".part")
    with open(partial, "wb") as fh:
        np.savez_compressed(fh, **beats)
    partial.replace(STRESS_PATH)
    noisy = beats["noisy"] == 1
    print(f"wrote {STRESS_PATH.name}: {len(beats['r']):,} beats, {int(noisy.sum()):,} of them in noise; "
          f"per-beat SNR median {np.nanmedian(beats['snr_db'][noisy]):.1f} dB, "
          f"p10 {np.nanpercentile(beats['snr_db'][noisy], 10):.1f}, p90 {np.nanpercentile(beats['snr_db'][noisy], 90):.1f}")


if __name__ == "__main__":
    main()
