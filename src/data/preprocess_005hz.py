"""MAX30003-mode (0.05 Hz HPF) preprocessing & PR/ST-T feature extraction.

Unlike AD8232's fixed 0.5 Hz analog high-pass filter—which differentiates and
distorts slow ST-segment elevations/depressions—MAX30003 supports a programmable
0.05 Hz digital high-pass filter that preserves diagnostic ST morphology and
low-frequency P-wave baseline. This module provides:
  - bandpass_005hz(): 0.05-40 Hz 4th-order zero-phase Butterworth @ 360 Hz
  - extract_pr_st_features(): deterministic per-record PR interval (for 1AVB > 200 ms),
    J-point / ST-deviation (J+40/60/80 ms relative to PR isoelectric baseline),
    ST slope, and T-wave polarity/amplitude features.
"""
import sys
from pathlib import Path

import numpy as np
import scipy.signal as sps

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import FILTER_HIGH_HZ, FILTER_ORDER, SAMPLING_RATE_HZ  # noqa: E402
from src.data import common  # noqa: E402

FEATURE_NAMES = (
    "pr_ms_median",
    "pr_ms_iqr",
    "pr_gt_200_frac",
    "hr_bpm",
    "st40_mv",
    "st60_mv",
    "st80_mv",
    "st_slope_mv_s",
    "t_amp_mv",
    "t_inv_frac",
    "st40_abs_mv",
    "st60_norm",
    "st80_norm",
    "t_qrs_ratio",
    "qrs_amp_mv",
)


def bandpass_005hz(signal: np.ndarray, fs: int = SAMPLING_RATE_HZ, low_hz: float = 0.05) -> np.ndarray:
    """Zero-phase 0.05-40 Hz Butterworth bandpass matching MAX30003 0.05 Hz HPF mode."""
    sos = sps.butter(FILTER_ORDER, [low_hz, FILTER_HIGH_HZ], btype="bandpass", fs=fs, output="sos")
    return sps.sosfiltfilt(sos, np.asarray(signal, dtype=np.float64))


def extract_pr_st_features(filtered_sig: np.ndarray, fs: int = SAMPLING_RATE_HZ) -> np.ndarray:
    """Extract 15 PR-interval (1AVB) and ST-T morphology (STTC) features from one strip."""
    import neurokit2 as nk

    sig = np.asarray(filtered_sig, dtype=np.float64)
    n = len(sig)
    if n < fs * 2:
        return np.zeros(len(FEATURE_NAMES), dtype=np.float32)

    try:
        _, info = nk.ecg_peaks(sig, sampling_rate=fs, method="neurokit")
        r_peaks = np.asarray(info.get("ECG_R_Peaks", []), dtype=np.int64)
    except Exception:
        r_peaks = np.array([], dtype=np.int64)

    if len(r_peaks) < 2:
        _, r_peaks, _ = common.detect_peaks(sig)

    r_peaks = r_peaks[(r_peaks >= int(0.32 * fs)) & (r_peaks + int(0.45 * fs) < n)]
    if len(r_peaks) < 2:
        return np.zeros(len(FEATURE_NAMES), dtype=np.float32)

    # Attempt P-wave peak/onset delineation for PR measurement, with deterministic fallback
    pr_vals = []
    try:
        _, waves = nk.ecg_delineate(sig, r_peaks, sampling_rate=fs, method="dwt")
        p_onsets = np.asarray(waves.get("ECG_P_Onsets", []), dtype=np.float64)
        q_onsets = np.asarray(waves.get("ECG_R_Onsets", []), dtype=np.float64)
        p_peaks = np.asarray(waves.get("ECG_P_Peaks", []), dtype=np.float64)
        for ri, r in enumerate(r_peaks):
            if ri < len(p_onsets) and np.isfinite(p_onsets[ri]):
                end_s = q_onsets[ri] if (ri < len(q_onsets) and np.isfinite(q_onsets[ri])) else float(r - int(0.035 * fs))
                ms = (end_s - p_onsets[ri]) * 1000.0 / fs
                if 70.0 <= ms <= 420.0:
                    pr_vals.append(ms)
            elif ri < len(p_peaks) and np.isfinite(p_peaks[ri]):
                ms = (float(r - int(0.025 * fs)) - p_peaks[ri]) * 1000.0 / fs + 40.0
                if 70.0 <= ms <= 420.0:
                    pr_vals.append(ms)
    except Exception:
        pass

    # Fallback deterministic P-peak search in [R-300 ms, R-65 ms]
    if not pr_vals:
        lo_off, hi_off = int(0.30 * fs), int(0.065 * fs)
        iso_lo, iso_hi = int(0.075 * fs), int(0.035 * fs)
        for r in r_peaks:
            base = float(np.median(sig[r - iso_lo: r - iso_hi]))
            p_win = np.abs(sig[r - lo_off: r - hi_off] - base)
            if len(p_win):
                p_idx = (r - lo_off) + int(np.argmax(p_win))
                ms = (r - p_idx) * 1000.0 / fs + 20.0
                if 70.0 <= ms <= 400.0:
                    pr_vals.append(ms)

    pr_arr = np.asarray(pr_vals, dtype=np.float64) if pr_vals else np.array([160.0])
    pr_med = float(np.median(pr_arr))
    pr_iqr = float(np.percentile(pr_arr, 75) - np.percentile(pr_arr, 25)) if len(pr_arr) > 1 else 0.0
    pr_gt200 = float(np.mean(pr_arr > 200.0))

    rr_s = np.diff(r_peaks) / float(fs)
    rr_med = float(np.median(rr_s)) if len(rr_s) else 0.85
    hr_bpm = 60.0 / max(rr_med, 0.25)

    # ST-T morphology measurements referenced to local isoelectric PR segment
    st40, st60, st80, slopes, t_amps, qrs_amps = [], [], [], [], [], []
    for r in r_peaks:
        q_start = r - int(0.04 * fs)
        iso = float(np.median(sig[r - int(0.11 * fs): q_start]))
        j = r + int(0.04 * fs)
        s40 = float(sig[j + int(0.04 * fs)] - iso)
        s60 = float(sig[j + int(0.06 * fs)] - iso)
        s80 = float(sig[j + int(0.08 * fs)] - iso)
        st40.append(s40)
        st60.append(s60)
        st80.append(s80)
        slopes.append((s80 - s40) / 0.04)

        t_seg = sig[r + int(0.12 * fs): r + int(0.42 * fs)] - iso
        t_amps.append(float(t_seg[int(np.argmax(np.abs(t_seg)))]) if len(t_seg) else 0.0)
        qrs_seg = sig[r - int(0.05 * fs): r + int(0.05 * fs)]
        qrs_amps.append(float(np.ptp(qrs_seg)))

    st40_m = float(np.median(st40))
    st60_m = float(np.median(st60))
    st80_m = float(np.median(st80))
    slope_m = float(np.median(slopes))
    t_m = float(np.median(t_amps))
    t_inv = float(np.mean(np.asarray(t_amps) < 0.0))
    qrs_m = max(float(np.median(qrs_amps)), 1e-4)

    return np.array([
        pr_med,
        pr_iqr,
        pr_gt200,
        hr_bpm,
        st40_m,
        st60_m,
        st80_m,
        slope_m,
        t_m,
        t_inv,
        abs(st40_m),
        st60_m / qrs_m,
        st80_m / qrs_m,
        t_m / qrs_m,
        qrs_m,
    ], dtype=np.float32)
