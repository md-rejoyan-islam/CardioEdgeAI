"""Offline vs ESP32-S3 firmware preprocessing parity evaluation on MIT-BIH DS2 (Test A).

Compares INT8 TFLite inference on identical post-warmup N/S/V Test A beats across:
  1. offline_dataset : zero-phase 0.5-40 Hz Butterworth (sosfiltfilt) + full-record Z-score
  2. firmware_at_r   : causal biquads (g_hp -> g_lp -> g_notch from CardioEdgeAI.ino)
                       + 10 s causal rolling Z-score after 5 s warm-up, cut at expert R
  3. firmware_aligned: same causal biquad + 10 s rolling Z-score path with windows centered
                       at the causal filter's QRS group delay (mirroring how the firmware's
                       real-time R-detector triggers on the causal-filtered QRS)

Also verifies exact scalar parity of `rr_feature_matrix()` against `CardioEdgeAI.ino`'s
`(pre / local - 1.0f) / kRrStd` formula.

Usage:
    python -I src/evaluation/firmware_parity.py
    python -I src/evaluation/firmware_parity.py --models 6,7,8 --tag plain
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import scipy.signal as sps
import wfdb

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import (CLASSES, DATA_RAW_DIR, MITDB_DS2, MODELS_DIR,  # noqa: E402
                        SAMPLING_RATE_HZ, WINDOW_AFTER_S, WINDOW_BEFORE_S)
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402
from src.evaluation import common_bench  # noqa: E402
from src.evaluation.frequency_response import firmware_sections  # noqa: E402
from src.models.cnn import RR_MEAN_S, RR_STD_S, rr_feature_matrix  # noqa: E402

BEFORE = int(WINDOW_BEFORE_S * SAMPLING_RATE_HZ)     # 144 samples
AFTER = int(WINDOW_AFTER_S * SAMPLING_RATE_HZ)       # 216 samples
ZSCORE_WINDOW = 10 * SAMPLING_RATE_HZ                # kZscoreLen = 3600 (10 s)
WARMUP_SAMPLES = 5 * SAMPLING_RATE_HZ                # kWarmupSamples = 1800 (5 s)
DEFAULT_OUT = MODELS_DIR / "optimized_models" / "reports" / "firmware_parity.json"
CLS_LOOKUP = {c: i for i, c in enumerate(CLASSES)}


def causal_firmware_filter(raw_signal: np.ndarray, sections: list) -> np.ndarray:
    """Apply the exact single-pass biquad cascade (g_hp -> g_lp -> g_notch) from CardioEdgeAI.ino."""
    y = np.asarray(raw_signal, dtype=np.float64)
    for _, b, a in sections:
        y = sps.lfilter(b, a, y)
    return y


def causal_group_delay_samples(sections: list, freq_hz: float = 12.0) -> int:
    """Rounded group delay (samples) of the firmware biquad chain at QRS center frequency."""
    total_gd = 0.0
    for _, b, a in sections:
        _, gd = sps.group_delay((b, a), w=[freq_hz], fs=SAMPLING_RATE_HZ)
        total_gd += float(gd[0])
    return int(round(max(0.0, total_gd)))


def rolling_mean_sd(signal: np.ndarray, window: int = ZSCORE_WINDOW) -> tuple[np.ndarray, np.ndarray]:
    """Exact causal rolling mean & population SD matching g_hist in CardioEdgeAI.ino."""
    x = np.asarray(signal, dtype=np.float64)
    cs = np.concatenate(([0.0], np.cumsum(x)))
    cs2 = np.concatenate(([0.0], np.cumsum(x * x)))
    idx = np.arange(len(x))
    start = np.maximum(0, idx - window + 1)
    count = (idx - start + 1).astype(np.float64)
    mean = (cs[idx + 1] - cs[start]) / count
    var = np.maximum(0.0, (cs2[idx + 1] - cs2[start]) / count - mean * mean)
    return mean, np.sqrt(var)


def _cut_with_rolling_zscore(signal: np.ndarray, mean: np.ndarray, sd: np.ndarray,
                             r_idx: np.ndarray, eval_offset: int) -> np.ndarray:
    """Slice 360-sample beat windows and normalize each using rolling (mean, sd) at window end."""
    out = np.empty((len(r_idx), BEFORE + AFTER), dtype=np.float32)
    n = len(signal)
    for i, r in enumerate(r_idx):
        eval_pos = min(n - 1, int(r) + eval_offset)
        denom = max(float(sd[eval_pos]), 1e-4)
        out[i] = ((signal[int(r) - BEFORE: int(r) + AFTER] - mean[eval_pos]) / denom).astype(np.float32)
    return out


def load_ds2_parity_arrays(sections: list) -> dict:
    """Build aligned Offline vs Firmware-Causal X/RR arrays over post-warmup MIT-BIH DS2 beats."""
    delay = causal_group_delay_samples(sections)
    x_off, x_fw_r, x_fw_al, rr_all, y_all = [], [], [], [], []
    skipped_warmup = 0

    for rec_id in MITDB_DS2:
        rec = wfdb.rdrecord(str(DATA_RAW_DIR / rec_id))
        ann = wfdb.rdann(str(DATA_RAW_DIR / rec_id), "atr")
        lead = rec.sig_name.index("MLII") if "MLII" in rec.sig_name else 0
        raw = rec.p_signal[:, lead].astype(np.float64)

        group = np.array([SYMBOL_TO_GROUP.get(sym, "") for sym in ann.symbol])
        nsv_mask = np.isin(group, CLASSES)
        r_nsv = np.asarray(ann.sample, dtype=np.int64)[nsv_mask]
        y_nsv = np.array([CLS_LOOKUP[g] for g in group[nsv_mask]], dtype=np.int64)

        in_bounds = (
            (r_nsv >= BEFORE)
            & (r_nsv + AFTER + delay <= len(raw))
        )
        post_warmup = (r_nsv + AFTER) >= WARMUP_SAMPLES
        skipped_warmup += int(np.sum(in_bounds & ~post_warmup))
        keep = in_bounds & post_warmup
        r_kept = r_nsv[keep]
        y_kept = y_nsv[keep]

        # 1) Offline path (dataset exact: sosfiltfilt + full-record Z-score)
        off_norm = common.zscore(bandpass(raw))
        off_wins, _, _ = common.cut_beats(off_norm, r_kept)

        # 2) Firmware causal path (biquad cascade + 10 s rolling Z-score)
        fw_sig = causal_firmware_filter(raw, sections)
        fw_mean, fw_sd = rolling_mean_sd(fw_sig, window=ZSCORE_WINDOW)
        fw_wins_r = _cut_with_rolling_zscore(fw_sig, fw_mean, fw_sd, r_kept, eval_offset=AFTER)
        fw_wins_al = _cut_with_rolling_zscore(fw_sig, fw_mean, fw_sd, r_kept + delay, eval_offset=AFTER)

        # Exact RR features matching CardioEdgeAI.ino (pre, post, local, pre/local ratio)
        rec_tags = np.full(len(r_kept), rec_id)
        rr = rr_feature_matrix(r_kept, rec_tags).astype(np.float32)

        x_off.append(off_wins.astype(np.float32))
        x_fw_r.append(fw_wins_r)
        x_fw_al.append(fw_wins_al)
        rr_all.append(rr)
        y_all.append(y_kept)

    return {
        "delay_samples": delay,
        "skipped_warmup_beats": skipped_warmup,
        "y": np.concatenate(y_all),
        "rr": np.vstack(rr_all),
        "offline": np.vstack(x_off),
        "firmware_at_r": np.vstack(x_fw_r),
        "firmware_aligned": np.vstack(x_fw_al),
    }


def verify_rr_formula_parity() -> dict:
    """Verify exact scalar parity between src.models.cnn.rr_feature_matrix and CardioEdgeAI.ino."""
    r = np.array([360, 720, 1080, 1368, 1728], dtype=np.int64)
    mat = rr_feature_matrix(r, np.array(["200"] * len(r)))
    # Beat index 3: pre=0.80s, post=1.00s, local=mean([1.0,1.0,0.8])? Let's match C++ loop explicitly
    pre = (r[3] - r[2]) / SAMPLING_RATE_HZ
    post = (r[4] - r[3]) / SAMPLING_RATE_HZ
    local = np.mean(np.diff(r[:4]) / SAMPLING_RATE_HZ)
    ino_rr = np.array([
        (pre - RR_MEAN_S) / RR_STD_S,
        (post - RR_MEAN_S) / RR_STD_S,
        (local - RR_MEAN_S) / RR_STD_S,
        (pre / local - 1.0) / RR_STD_S,
    ], dtype=np.float32)
    max_abs_diff = float(np.max(np.abs(mat[3] - ino_rr)))
    return {
        "formula": "[(pre-0.8)/0.3, (post-0.8)/0.3, (local-0.8)/0.3, (pre/local - 1.0)/0.3]",
        "max_abs_diff": max_abs_diff,
        "parity_exact": max_abs_diff < 1e-6,
    }


def evaluate_model(blob: bytes, arrays: dict) -> dict:
    """Evaluate one INT8 TFLite model across Offline, Firmware@R, and Firmware-Aligned."""
    out = {}
    rr = arrays["rr"]
    y = arrays["y"]
    for mode in ("offline", "firmware_at_r", "firmware_aligned"):
        pred = common_bench.predict(blob, {"window": arrays[mode][:, :, None], "rr": rr})
        m = common_bench.metrics(y, pred, classes=CLASSES)
        out[mode] = {
            "accuracy": round(m["accuracy"], 4),
            "macro_f1": round(m["macro_f1"], 4),
            "per_class_f1": {c: round(m["per_class"][c]["f1"], 4) for c in CLASSES},
            "per_class_recall": {c: round(m["per_class"][c]["recall"], 4) for c in CLASSES},
        }
    out["delta_macro_f1_at_r"] = round(out["firmware_at_r"]["macro_f1"] - out["offline"]["macro_f1"], 4)
    out["delta_macro_f1_aligned"] = round(out["firmware_aligned"]["macro_f1"] - out["offline"]["macro_f1"], 4)
    return out


def parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--models", default="6,7,8", help="Single-beat model keys to test (default: 6,7,8)")
    p.add_argument("--tag", default="plain", help="Tag under models/optimized_models/models/<tag>/ (default: plain)")
    p.add_argument("--out", default=str(DEFAULT_OUT), help=f"JSON output path (default: {DEFAULT_OUT})")
    return p.parse_args()


def main() -> None:
    args = parse()
    sections = firmware_sections()
    rr_parity = verify_rr_formula_parity()
    print(f"Loaded {len(sections)} firmware biquads from CardioEdgeAI.ino: "
          + ", ".join(name for name, _, _ in sections))
    print(f"RR parity check: exact={rr_parity['parity_exact']} (max_diff={rr_parity['max_abs_diff']:.2e})")

    arrays = load_ds2_parity_arrays(sections)
    print(f"Test A (MIT-BIH DS2 post-warmup): {len(arrays['y']):,} beats "
          f"(skipped {arrays['skipped_warmup_beats']} in 5 s warm-up), "
          f"causal QRS group delay={arrays['delay_samples']} samples (~{arrays['delay_samples'] * 1000 / SAMPLING_RATE_HZ:.1f} ms)")

    report = {
        "dataset": "mitdb_ds2_post_warmup",
        "beats_evaluated": int(len(arrays["y"])),
        "skipped_warmup_beats": arrays["skipped_warmup_beats"],
        "causal_biquads": [name for name, _, _ in sections],
        "causal_qrs_group_delay_samples": arrays["delay_samples"],
        "rr_parity": rr_parity,
        "tag": args.tag,
        "models": {},
    }

    for key in [k.strip() for k in args.models.split(",") if k.strip()]:
        tflite_path = MODELS_DIR / "optimized_models" / "models" / args.tag / key / "int8.tflite"
        if not tflite_path.is_file():
            print(f"  model {key}: skipped ({tflite_path} not found)")
            continue
        res = evaluate_model(tflite_path.read_bytes(), arrays)
        report["models"][key] = res
        print(
            f"  model {key} ({args.tag}/int8): "
            f"offline macro-F1 {res['offline']['macro_f1']:.4f} | "
            f"fw@R {res['firmware_at_r']['macro_f1']:.4f} ({res['delta_macro_f1_at_r']:+.4f}) | "
            f"fw_aligned {res['firmware_aligned']['macro_f1']:.4f} ({res['delta_macro_f1_aligned']:+.4f})"
        )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
