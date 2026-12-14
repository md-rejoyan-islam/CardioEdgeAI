"""The checks to run before a new database is mixed into the common one.

  lead      Is the lead that will be taken the kind the model was trained on?
            For every record: the share of its annotated normal beats whose
            largest deflection points up, per channel. A channel where most
            beats point down is not lead II.
  overlap   Could an SVDB record belong to a MIT-BIH patient? Both databases come
            from the same recording programme and SVDB's patient ids are
            unpublished. The mean normal beat of every SVDB record (ECG1) is
            correlated with the mean normal beat of every MIT-BIH record (MLII),
            both taken to 128 Hz. A pair of unrelated patients does not reach
            the correlation of one patient's two recordings.
  detectors Do the three R-peak detectors agree on signals they were not chosen
            on? They were chosen on MIT-BIH; here they run on Challenge 2017
            (N records, a handheld device) and on CPSC 2018 (Normal records).
  centring  Is the annotated beat the R peak? For every annotated N beat of
            MIT-BIH, SVDB and INCART: where the largest QRS deflection lies
            relative to the annotated sample. In MIT-BIH it is the annotated
            sample; where it is not, the windows of that database are cut a
            few samples beside the peak. src/evaluation/annotation_centring.py
            measures what that does to trained models.

    python -I src/evaluation/mixing_checks.py [--only lead overlap detectors centring] [--records N]
"""
import argparse
import json
import multiprocessing
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import scipy.signal as sps
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_RAW_DIR, DATASET_DIRS, REPO_ROOT  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import AAMI_N  # noqa: E402

RAW = REPO_ROOT / "data" / "raw"
OUT = REPO_ROOT / "docs" / "mixing_checks.json"
TEMPLATE_FS = 128


def bandpass_at(signal: np.ndarray, fs: float) -> np.ndarray:
    """The common 0.5-40 Hz band-pass, at whatever rate the signal has."""
    sos = sps.butter(4, [0.5, 40.0], btype="bandpass", fs=fs, output="sos")
    return sps.sosfiltfilt(sos, np.asarray(signal, dtype=np.float64))


# ---------- lead ----------
def polarity(path: Path, channel: int) -> dict:
    """Share of the annotated normal beats of one channel whose largest deflection is up."""
    rec, ann = wfdb.rdrecord(str(path)), wfdb.rdann(str(path), "atr")
    x = bandpass_at(rec.p_signal[:, channel], rec.fs)
    normal = np.flatnonzero(np.isin(ann.symbol, AAMI_N))
    w = int(0.1 * rec.fs)
    positive = position = 0
    for s in np.asarray(ann.sample)[normal]:
        if s < w or s + w + 1 > len(x):
            continue
        seg = x[s - w:s + w + 1]
        middle = np.median(seg)
        positive += (seg.max() - middle) > (middle - seg.min())
        position += abs(int(np.argmax(np.abs(seg - middle))) - w) <= max(1, int(0.025 * rec.fs))
    n = len(normal)
    return {"record": path.name, "channel": rec.sig_name[channel], "beats": int(n),
            "positive": positive / max(n, 1), "on_peak": position / max(n, 1)}


def check_lead() -> dict:
    out = {}
    for name, folder, pattern, channels in (
            ("svdb", RAW / "svdb", "*.hea", (0, 1)),
            ("incartdb", RAW / "incartdb", "I*.hea", (common.find_lead(
                wfdb.rdheader(str(RAW / "incartdb" / "I01")).sig_name, "II"),)),
            ("mitdb", DATA_RAW_DIR, "*.hea", (0,))):
        rows = []
        for path in sorted(folder.glob(pattern)):
            for channel in channels:
                rows.append(polarity(path.with_suffix(""), channel))
        out[name] = rows
        for channel in sorted({row["channel"] for row in rows}):
            own = [row for row in rows if row["channel"] == channel]
            beats = sum(row["beats"] for row in own)
            print(f"  {name:8s} {channel:5s}: largest deflection up in "
                  f"{sum(r['positive'] * r['beats'] for r in own) / beats:6.1%} of {beats:,} normal beats | "
                  f"within 25 ms of the annotated R in "
                  f"{sum(r['on_peak'] * r['beats'] for r in own) / beats:6.1%} | records mostly up: "
                  f"{sum(r['positive'] > 0.5 for r in own)}/{len(own)}")
            down = [r["record"] for r in own if r["positive"] <= 0.5]
            if down:
                print(f"           mostly down: {', '.join(down[:16])}{' …' if len(down) > 16 else ''}")
    return out


# ---------- overlap ----------
def template(path: Path, channel: int) -> np.ndarray:
    """Unit-length mean normal beat of one record at 128 Hz (-0.4 s .. +1.0 s)."""
    rec, ann = wfdb.rdrecord(str(path)), wfdb.rdann(str(path), "atr")
    ratio = Fraction(TEMPLATE_FS / rec.fs).limit_denominator(1000)
    signal = sps.resample_poly(rec.p_signal[:, channel].astype(np.float64), ratio.numerator,
                               ratio.denominator) if ratio != 1 else rec.p_signal[:, channel]
    x = common.zscore(bandpass_at(signal, TEMPLATE_FS))
    peaks = np.round(np.asarray(ann.sample)[np.isin(ann.symbol, AAMI_N)] * ratio.numerator
                     / ratio.denominator).astype(np.int64)
    before, after = int(0.4 * TEMPLATE_FS), int(1.0 * TEMPLATE_FS)
    peaks = peaks[(peaks >= before) & (peaks + after <= len(x))]
    if len(peaks) < 5:                                  # e.g. mitdb 107: every beat paced
        return np.full(before + after, np.nan)
    mean = x[peaks[:, None] + np.arange(-before, after)[None, :]].mean(axis=0)
    return mean / np.linalg.norm(mean)


def check_overlap() -> dict:
    svdb = sorted(path.with_suffix("") for path in (RAW / "svdb").glob("*.hea"))
    mitdb = sorted(path.with_suffix("") for path in DATA_RAW_DIR.glob("*.hea"))
    with multiprocessing.Pool(6) as pool:
        left = np.array(pool.starmap(template, [(path, 0) for path in svdb]))
        right = np.array(pool.starmap(template, [(path, 0) for path in mitdb]))
    usable = np.isfinite(right).all(axis=1)             # MIT-BIH records with normal beats to compare
    correlation = left @ right[usable].T               # (svdb records, usable mitdb records)
    names = np.array(mitdb)[usable]
    best = correlation.argmax(axis=1)
    top = correlation.max(axis=1)
    order = np.argsort(-top)
    pairs = [{"svdb": svdb[i].name, "mitdb": names[best[i]].name, "correlation": float(top[i])}
             for i in order]
    for pair in pairs[:12]:
        print(f"  svdb {pair['svdb']}  ~  mitdb {pair['mitdb']}   {pair['correlation']:.3f}")
    print(f"  best match per SVDB record: median {np.median(top):.3f}, "
          f"90th percentile {np.percentile(top, 90):.3f}, max {top.max():.3f}")
    # how far apart are one record's two best matches: a true pair stands alone
    second = np.sort(correlation, axis=1)[:, -2]
    print(f"  gap between the best and the second-best match: median {np.median(top - second):.3f}")
    return {"pairs": pairs, "median_best": float(np.median(top)),
            "p90_best": float(np.percentile(top, 90)), "max_best": float(top.max())}


# ---------- centring ----------
HALF_WINDOW = 90                    # ±250 ms around the annotated sample


def offsets_ms(path: Path, channel: int) -> list:
    """Offset in ms between every annotated N beat of a record and the largest
    deflection of its QRS complex — positive when the deflection comes after
    the annotated sample."""
    rec, ann = wfdb.rdrecord(str(path)), wfdb.rdann(str(path), "atr")
    ratio = Fraction(360 / rec.fs).limit_denominator(1000)
    signal = rec.p_signal[:, channel].astype(np.float64)
    if ratio != 1:
        signal = sps.resample_poly(signal, ratio.numerator, ratio.denominator)
    x = bandpass_at(signal, 360.0)
    is_normal = np.asarray(ann.symbol) == "N"
    r = np.round(np.asarray(ann.sample)[is_normal] * ratio.numerator / ratio.denominator).astype(np.int64)
    r = r[(r >= HALF_WINDOW) & (r + HALF_WINDOW + 1 <= len(x))]
    segment = x[r[:, None] + np.arange(-HALF_WINDOW, HALF_WINDOW + 1)[None, :]]
    middle = np.median(segment, axis=1, keepdims=True)
    return ((np.abs(segment - middle).argmax(axis=1) - HALF_WINDOW) * 1000.0 / 360.0).tolist()


def check_centring() -> dict:
    sources = {
        "mitdb": [(path.with_suffix(""), 0) for path in sorted(DATA_RAW_DIR.glob("*.hea"))],
        "svdb": [(path.with_suffix(""), 0) for path in sorted((RAW / "svdb").glob("*.atr"))],
        "incartdb": [(path.with_suffix(""), common.find_lead(
            wfdb.rdheader(str(path.with_suffix(""))).sig_name, "II"))
            for path in sorted((RAW / "incartdb").glob("I*.atr"))],
    }
    out = {}
    for name, items in sources.items():
        with multiprocessing.Pool(6) as pool:
            per_record = pool.starmap(offsets_ms, items)
        every = np.concatenate([np.asarray(v) for v in per_record if v])
        medians = np.array([np.median(v) for v in per_record if v])
        out[name] = {
            "beats": int(len(every)), "median_ms": float(np.median(every)),
            "p25_ms": float(np.percentile(every, 25)), "p75_ms": float(np.percentile(every, 75)),
            "records": int(len(medians)),
            "records_within_10_ms": float(np.mean(np.abs(medians) <= 10)),
            "record_median_min_ms": float(medians.min()),
            "record_median_max_ms": float(medians.max())}
        print(f"  {name:8s} {len(every):,} annotated N beats: largest QRS deflection p25 "
              f"{out[name]['p25_ms']:+.0f} ms, median {out[name]['median_ms']:+.0f} ms, "
              f"p75 {out[name]['p75_ms']:+.0f} ms after the annotation | per-record medians "
              f"within ±10 ms in {out[name]['records_within_10_ms']:.0%} of {len(medians)} records "
              f"(from {out[name]['record_median_min_ms']:+.0f} to "
              f"{out[name]['record_median_max_ms']:+.0f} ms)")
    return out


# ---------- detectors ----------
def agreement(path: Path, label: str, lead: str) -> dict:
    """The three detectors on one record without beat annotations."""
    import neurokit2 as nk

    header = wfdb.rdheader(str(path))
    signal, _ = wfdb.rdsamp(str(path), channels=[common.find_lead(header.sig_name, lead)])
    signal, _ = common.to_model_rate(signal[:, 0].astype(np.float64), header.fs)
    filtered = bandpass_at(signal, common.SAMPLING_RATE_HZ)
    found = {}
    for method in common.PEAK_METHODS:
        _, info = nk.ecg_peaks(filtered, sampling_rate=common.SAMPLING_RATE_HZ, method=method)
        found[method] = np.asarray(info["ECG_R_Peaks"], dtype=np.int64)
    peaks = common.combine_peaks(found)
    check = found[common.PEAK_CHECK]
    confirmed = float(np.mean([np.abs(check - p).min() <= common.PEAK_MATCH for p in peaks])) \
        if len(check) and len(peaks) else 0.0
    rr = np.diff(peaks) / common.SAMPLING_RATE_HZ
    return {"record": path.name, "label": label, "beats": int(len(peaks)),
            "beats_per_minute": float(len(peaks) / (len(filtered) / common.SAMPLING_RATE_HZ) * 60),
            "confirmed": confirmed,
            "rr_ok": bool(len(rr) >= 2 and rr.min() >= common.NORMAL_RR_S[0]
                          and rr.max() <= common.NORMAL_RR_S[1]),
            "normal_rhythm": common.normal_beat_positions(peaks, len(filtered), check),
            "finite": bool(np.isfinite(signal).all())}


def check_detectors(records: int) -> dict:
    out = {}
    with open(RAW / "challenge2017" / "REFERENCE-v3.csv") as fh:
        reference = dict(line.strip().split(",") for line in fh if line.strip())
    groups = {
        "challenge2017 N": [(RAW / "challenge2017" / "training2017" / name, "N", "ECG")
                            for name in sorted(reference) if reference[name] == "N"],
        "challenge2017 A": [(RAW / "challenge2017" / "training2017" / name, "A", "ECG")
                            for name in sorted(reference) if reference[name] == "A"],
        "challenge2017 ~": [(RAW / "challenge2017" / "training2017" / name, "~", "ECG")
                            for name in sorted(reference) if reference[name] == "~"],
        "cpsc2018 Normal": [(path.with_suffix(""), "N", "II") for path in
                            sorted((RAW / "cpsc2018" / "Training_WFDB").glob("*.hea"))
                            if "426783006" in path.with_suffix(".hea").read_text().split("Dx:")[-1]],
        "cpsc2018 AF": [(path.with_suffix(""), "A", "II") for path in
                        sorted((RAW / "cpsc2018" / "Training_WFDB").glob("*.hea"))
                        if "164889003" in path.with_suffix(".hea").read_text().split("Dx:")[-1]],
    }
    rng = np.random.default_rng(0)
    with multiprocessing.Pool(6) as pool:
        for name, items in groups.items():
            chosen = [items[i] for i in sorted(rng.choice(len(items), min(records, len(items)),
                                                          replace=False))]
            rows = pool.starmap(agreement, chosen)
            ok = [row for row in rows if row["finite"]]
            out[name] = {"records": len(rows), "median_confirmed": float(np.median([r["confirmed"] for r in ok])),
                         "confirmed_ge_90": float(np.mean([r["confirmed"] >= 0.9 for r in ok])),
                         "normal_rhythm": float(np.mean([r["normal_rhythm"] for r in ok])),
                         "median_bpm": float(np.median([r["beats_per_minute"] for r in ok]))}
            print(f"  {name:18s} {len(rows):4d} records | check detector confirms a median "
                  f"{out[name]['median_confirmed']:.1%} of leader peaks | on >= 90 % in "
                  f"{out[name]['confirmed_ge_90']:.1%} of records | passes the normal-rhythm rule "
                  f"{out[name]['normal_rhythm']:.1%} | median {out[name]['median_bpm']:.0f} bpm")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", choices=("lead", "overlap", "detectors", "centring"),
                        default=["lead", "overlap", "detectors", "centring"])
    parser.add_argument("--records", type=int, default=300, help="records per group for the detectors")
    args = parser.parse_args()

    results = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if "lead" in args.only:
        print("lead — largest deflection of annotated normal beats")
        results["lead"] = check_lead()
    if "overlap" in args.only:
        print("overlap — mean normal beat, SVDB ECG1 against MIT-BIH MLII")
        results["overlap"] = check_overlap()
    if "detectors" in args.only:
        print("detectors — agreement on signals they were not chosen on")
        results["detectors"] = check_detectors(args.records)
    if "centring" in args.only:
        print("centring — annotated N beat against the largest QRS deflection")
        results["centring"] = check_centring()
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
