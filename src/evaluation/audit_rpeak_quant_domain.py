#!/usr/bin/env python3
"""Unified audit for R-peak detection, Float32->INT8 quantization drop, and dataset domain shift.

Covers three clinical/engineering audit items with REAL measured numbers:
  1. R-Peak Detection Error (Problem #6):
     Exact ESP32-S3 causal detector (CardioEdgeAI.ino lines 553-563) vs
     Offline 3-detector consensus (src.data.common.detect_peaks) across:
       - Normal baseline      (MIT-BIH 100, 112, 113)
       - Frequent PVC         (MIT-BIH 200, 208, 233)
       - Low-amp / drift QRS  (MIT-BIH 105, 108)
       - Irregular / AFib     (MIT-BIH 201, 202, 221, 222)
       - Electrode motion     (MIT-BIH 100 + real NSTDB 'em' @ 12 dB and 6 dB SNR)

  2. Quantization Accuracy Drop (Problem #7):
     Extracts Float32 vs INT8 Macro-F1 AND per-class F1 across all trained
     `aug` (beat), `rhythm_models/aug` (rhythm), and `beat7_aug` (beat7) models.

  3. Dataset Domain Shift & Resampling Loss (Problem #8):
     - Measures spectral energy loss of 360 Hz -> 128 Hz -> 360 Hz roundtrip
       (quantifying irreversible high-frequency loss when upsampling SVDB 128 Hz).
     - Measures held-out `test` performance of primary `10__aug` and `rhythm_10__aug`
       broken down by individual database and native sampling rate.

Outputs:
  models/calibration/rpeak_quant_domain_audit.json

Usage:
    py -3.14 -I src/evaluation/audit_rpeak_quant_domain.py
"""
from __future__ import annotations

import json
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import numpy as np
import scipy.signal as sps
import wfdb

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.config import DATA_PROCESSED_DIR, DATA_RAW_DIR, MODELS_DIR, SAMPLING_RATE_HZ, SEED  # noqa: E402
from src.data import common  # noqa: E402
from src.data.preprocess import SYMBOL_TO_GROUP, bandpass  # noqa: E402
from src.evaluation.firmware_parity import causal_firmware_filter  # noqa: E402
from src.evaluation.frequency_response import firmware_sections  # noqa: E402
from src.evaluation.threshold_calibration import (  # noqa: E402
    _build_ctx_indices,
    _group_records,
    _infer_tflite,
    _rr_features_fast,
)

OUT_JSON = MODELS_DIR / "calibration" / "rpeak_quant_domain_audit.json"
TOL_SAMPLES = int(0.150 * SAMPLING_RATE_HZ)  # ANSI/AAMI EC57 = 150 ms
REFRACT_SAMPLES = int(0.250 * SAMPLING_RATE_HZ)  # kRefractoryMs = 250 ms
NATIVE_FS = {
    "svdb": 128,
    "afdb": 250,
    "incartdb": 257,
    "challenge2017": 300,
    "mitdb": 360,
    "ptbxl": 500,
    "chapman": 500,
    "cpsc2018": 500,
    "nstdb": 360,
}


def esp32_causal_rpeaks(filtered: np.ndarray) -> np.ndarray:
    """Exact sample-by-sample mirror of CardioEdgeAI.ino lines 553-563."""
    warmup_n = 5 * SAMPLING_RATE_HZ
    last_val = 0.0
    deriv = 0.0
    noise_floor = 0.0
    last_r = -REFRACT_SAMPLES - 1
    peaks = []
    for i, val in enumerate(filtered):
        fv = float(val)
        d = abs(fv - last_val)
        last_val = fv
        if noise_floor == 0.0:
            noise_floor = d
        warmup_done = i >= warmup_n
        d_clamped = (4.0 * noise_floor) if (d > 4.0 * noise_floor and warmup_done) else d
        noise_floor = 0.985 * noise_floor + 0.015 * d_clamped
        deriv = 0.90 * deriv + 0.10 * d_clamped
        thr = max(3.2 * noise_floor, 2.2 * deriv)
        if d > thr and (i - last_r) > REFRACT_SAMPLES and warmup_done:
            peaks.append(i)
            last_r = i
    return np.asarray(peaks, dtype=np.int64)


def score_peaks(detected: np.ndarray, reference: np.ndarray, tol: int = TOL_SAMPLES) -> dict:
    """ANSI/AAMI EC57 greedy 1-to-1 matching -> Sens, PPV, F1, jitter ms, RR err %."""
    # Ignore first 5 s warmup region so causal & offline compare on identical beats
    ref = reference[reference >= 5 * SAMPLING_RATE_HZ]
    det = detected[detected >= 5 * SAMPLING_RATE_HZ]
    tp = 0
    errs = []
    if len(det) and len(ref):
        j_start = 0
        used_ref = set()
        for d in det:
            while j_start < len(ref) and ref[j_start] < d - tol:
                j_start += 1
            best_j = -1
            best_dist = tol + 1
            j = j_start
            while j < len(ref) and ref[j] <= d + tol:
                if j not in used_ref:
                    dist = abs(int(d) - int(ref[j]))
                    if dist < best_dist:
                        best_dist = dist
                        best_j = j
                j += 1
            if best_j >= 0:
                used_ref.add(best_j)
                tp += 1
                errs.append(best_dist)
    fp = int(len(det) - tp)
    fn = int(len(ref) - tp)
    sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    ppv = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    f1 = 2 * sens * ppv / (sens + ppv) if (sens + ppv) > 0 else 0.0
    jitter_ms = (float(np.mean(errs)) / SAMPLING_RATE_HZ * 1000.0) if errs else 0.0

    # Mean RR error (comparing median RR to handle occasional skipped beats fairly)
    rr_ref = np.median(np.diff(ref)) if len(ref) >= 2 else 0.0
    rr_det = np.median(np.diff(det)) if len(det) >= 2 else 0.0
    rr_err_pct = abs(rr_det - rr_ref) / rr_ref * 100.0 if rr_ref > 0 else 0.0

    return {
        "ref_beats": int(len(ref)),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "sensitivity": round(sens, 4),
        "ppv": round(ppv, 4),
        "f1": round(f1, 4),
        "mean_timing_err_ms": round(jitter_ms, 2),
        "median_rr_err_pct": round(float(rr_err_pct), 2),
    }


def _mix_noise(sig: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    if len(noise) < len(sig):
        reps = int(np.ceil(len(sig) / len(noise)))
        noise = np.tile(noise, reps)[: len(sig)]
    else:
        noise = noise[: len(sig)]
    p_sig = float(np.mean((sig - np.mean(sig)) ** 2))
    p_noi = float(np.mean((noise - np.mean(noise)) ** 2))
    if p_noi <= 1e-12:
        return sig
    scale = np.sqrt(p_sig / (p_noi * (10.0 ** (snr_db / 10.0))))
    return sig + scale * (noise - np.mean(noise))


def run_group_detector_check(label: str, items: list[tuple[np.ndarray, np.ndarray]], sections, out: dict):
    """Compare current ESP32 causal, improved causal MWI, and offline 3-detector consensus."""
    def causal_mwi_rpeaks(filtered: np.ndarray) -> np.ndarray:
        """Causal Pan-Tompkins-lite MWI v2 (k=0.36, 300 ms refr, decay + spike caps)."""
        warmup_n = 5 * SAMPLING_RATE_HZ
        win = int(0.08 * SAMPLING_RATE_HZ)  # 29 samples @ 360 Hz
        refr = int(0.30 * SAMPLING_RATE_HZ)  # 108 samples @ 360 Hz
        decay_gap = int(1.35 * SAMPLING_RATE_HZ)
        decay_cd = int(0.45 * SAMPLING_RATE_HZ)
        buf = np.zeros(win, dtype=np.float64)
        b_idx = 0
        msum = 0.0
        prev = 0.0
        spki = 0.0
        npki = 0.0
        last_r = -refr - 1
        last_decay = 0
        peaks = []
        search_peak = 0.0
        search_pos = -1
        armed = False
        peak_wait = int(0.05 * SAMPLING_RATE_HZ)
        for i, val in enumerate(filtered):
            fv = float(val)
            d = fv - prev
            prev = fv
            sq = d * d
            msum -= buf[b_idx]
            buf[b_idx] = sq
            msum += sq
            b_idx = (b_idx + 1) % win
            mwi = msum / win
            if i < warmup_n:
                if i > win:
                    if mwi > spki:
                        spki = mwi
                    npki = 0.995 * npki + 0.005 * mwi
                continue
            if i == warmup_n:
                spki = max(spki * 0.5, npki * 3.5)
            if (i - last_r) > decay_gap and (i - last_decay) > decay_cd:
                spki = max(spki * 0.80, npki * 3.5)
                last_decay = i
            if spki < npki * 3.5:
                spki = npki * 3.5
            thr = npki + 0.36 * (spki - npki)
            if not armed:
                if mwi > thr and (i - last_r) > refr:
                    armed = True
                    search_peak = mwi
                    search_pos = i
                else:
                    n_val = min(mwi, 2.5 * max(npki, 1e-8))
                    npki = 0.985 * npki + 0.015 * n_val
            else:
                if mwi > search_peak:
                    search_peak = mwi
                    search_pos = i
                if (i - search_pos) >= peak_wait or mwi < 0.5 * thr:
                    lo = max(0, search_pos - win)
                    hi = min(len(filtered), i + 1)
                    rp = lo + int(np.argmax(np.abs(filtered[lo:hi])))
                    if (rp - last_r) > refr:
                        peaks.append(rp)
                        last_r = rp
                    spki = 0.875 * spki + 0.125 * min(search_peak, 2.5 * spki)
                    armed = False
        return np.asarray(peaks, dtype=np.int64)

    names = ("esp32_causal", "esp32_causal_mwi", "offline_consensus")
    agg = {k: {"tp": 0, "fp": 0, "fn": 0, "jit": [], "rr_err": [], "ref": 0} for k in names}
    for raw, ref in items:
        fw_filt = causal_firmware_filter(raw, sections)
        off_filt = bandpass(raw, SAMPLING_RATE_HZ)
        pk_fw = esp32_causal_rpeaks(fw_filt)
        pk_mwi = causal_mwi_rpeaks(fw_filt)
        try:
            pk_off = common.detect_peaks(off_filt)[1]
        except Exception:
            pk_off = np.array([], dtype=np.int64)
        for name, pk in (("esp32_causal", pk_fw), ("esp32_causal_mwi", pk_mwi), ("offline_consensus", pk_off)):
            s = score_peaks(pk, ref)
            agg[name]["tp"] += s["tp"]
            agg[name]["fp"] += s["fp"]
            agg[name]["fn"] += s["fn"]
            agg[name]["ref"] += s["ref_beats"]
            agg[name]["jit"].append(s["mean_timing_err_ms"])
            agg[name]["rr_err"].append(s["median_rr_err_pct"])
    res = {}
    for name, a in agg.items():
        sens = a["tp"] / (a["tp"] + a["fn"]) if (a["tp"] + a["fn"]) > 0 else 0.0
        ppv = a["tp"] / (a["tp"] + a["fp"]) if (a["tp"] + a["fp"]) > 0 else 0.0
        f1 = 2 * sens * ppv / (sens + ppv) if (sens + ppv) > 0 else 0.0
        res[name] = {
            "ref_beats": a["ref"],
            "sensitivity": round(sens, 4),
            "ppv": round(ppv, 4),
            "f1": round(f1, 4),
            "fp": a["fp"],
            "fn": a["fn"],
            "mean_timing_err_ms": round(float(np.mean(a["jit"])), 2),
            "median_rr_err_pct": round(float(np.mean(a["rr_err"])), 2),
        }
    out[label] = res
    print(
        f"  [{label:<15}] "
        f"curESP32 F1={res['esp32_causal']['f1']:.3f} ({res['esp32_causal']['sensitivity']:.3f}/{res['esp32_causal']['ppv']:.3f} jit={res['esp32_causal']['mean_timing_err_ms']:.0f}ms) | "
        f"MWI F1={res['esp32_causal_mwi']['f1']:.3f} ({res['esp32_causal_mwi']['sensitivity']:.3f}/{res['esp32_causal_mwi']['ppv']:.3f} jit={res['esp32_causal_mwi']['mean_timing_err_ms']:.0f}ms) | "
        f"Off F1={res['offline_consensus']['f1']:.3f} ({res['offline_consensus']['sensitivity']:.3f}/{res['offline_consensus']['ppv']:.3f} jit={res['offline_consensus']['mean_timing_err_ms']:.0f}ms)",
        flush=True,
    )


def audit_rpeak() -> dict:
    print("=== 1. R-Peak Detection Audit (ESP32 Causal vs Causal-MWI vs Offline Consensus) ===", flush=True)
    sections = firmware_sections()
    groups = {
        "normal_baseline": ["100", "112", "113"],
        "frequent_pvc": ["200", "208", "233"],
        "low_amp_drift": ["105", "108"],
        "irregular_afib": ["201", "202", "221", "222"],
    }
    max_n = 180 * SAMPLING_RATE_HZ
    out: dict[str, dict] = {}

    for grp, recs in groups.items():
        items = []
        for rid in recs:
            rec = wfdb.rdrecord(str(DATA_RAW_DIR / rid))
            ann = wfdb.rdann(str(DATA_RAW_DIR / rid), "atr")
            ch = rec.sig_name.index("MLII") if "MLII" in rec.sig_name else 0
            raw = rec.p_signal[:max_n, ch].astype(np.float64)
            ref = np.array([s for s, y in zip(ann.sample, ann.symbol) if y in SYMBOL_TO_GROUP and s < max_n], dtype=np.int64)
            items.append((raw, ref))
        run_group_detector_check(grp, items, sections, out)

    # Electrode motion noise stress (MIT-BIH 100 + real NSTDB em)
    nst_path = DATA_PROCESSED_DIR / "nstdb_noise.npz"
    if nst_path.is_file():
        nst = np.load(nst_path, allow_pickle=True)
        n_names = [str(x).lower() for x in nst["names"]]
        em_idx = next((i for i, nm in enumerate(n_names) if "em" in nm), 0)
        em = nst["noise"][em_idx].astype(np.float64)
        print(f"  (Using NSTDB noise channel '{nst['names'][em_idx]}' for motion stress)", flush=True)
        rec100 = wfdb.rdrecord(str(DATA_RAW_DIR / "100"))
        ann100 = wfdb.rdann(str(DATA_RAW_DIR / "100"), "atr")
        ch = rec100.sig_name.index("MLII") if "MLII" in rec100.sig_name else 0
        raw100 = rec100.p_signal[:max_n, ch].astype(np.float64)
        ref100 = np.array([s for s, y in zip(ann100.sample, ann100.symbol) if y in SYMBOL_TO_GROUP and s < max_n], dtype=np.int64)
        for snr in (12.0, 6.0):
            noisy = _mix_noise(raw100, em, snr_db=snr)
            run_group_detector_check(f"motion_em_{int(snr)}dB", [(noisy, ref100)], sections, out)
    return out


def audit_quantization() -> dict:
    print("\n=== 2. Float32 vs INT8 Per-Class F1 Quantization Audit ===", flush=True)
    root = REPO / "models"
    out: dict[str, list[dict]] = {}
    for sub in ("trained_models/phase2", "rhythm_models/phase2", "trained_models/beat7_phase2"):
        rows = []
        for jp in sorted((root / sub).glob("*/*.json")):
            d = json.loads(jp.read_text(encoding="utf-8"))
            bt = d.get("before", {}).get("accuracy", {})
            at = d.get("after", {}).get("accuracy", {})
            if not bt or not at:
                continue
            tk = "mitbih" if "mitbih" in bt else list(bt.keys())[0]
            bm, am = bt[tk], at[tk]
            bf1 = float(bm.get("macro_f1", 0.0))
            af1 = float(am.get("macro_f1", 0.0))
            bpc = {k: round(float(v["f1"]), 3) for k, v in bm.get("per_class", {}).items()}
            apc = {k: round(float(v["f1"]), 3) for k, v in am.get("per_class", {}).items()}
            rows.append({
                "model": jp.parent.name,
                "test_set": tk,
                "float32_size_kb": round(d.get("before", {}).get("size_bytes", 0) / 1024.0, 1),
                "int8_size_kb": round(d.get("after", {}).get("size_bytes", 0) / 1024.0, 1),
                "float32_macro_f1": round(bf1, 3),
                "int8_macro_f1": round(af1, 3),
                "delta_macro_f1": round(af1 - bf1, 3),
                "float32_per_class_f1": bpc,
                "int8_per_class_f1": apc,
            })
            print(f"  [{sub:<24}] {jp.parent.name:<5} ({tk}): F32={bf1:.3f} -> INT8={af1:.3f} (d={af1 - bf1:+.3f}) | {apc}", flush=True)
        out[sub] = rows
    return out


def audit_resampling_loss() -> dict:
    print("\n=== 3a. 360 Hz -> 128 Hz -> 360 Hz Spectral Energy Loss (SVDB upsampling) ===", flush=True)
    bands = ((0.5, 15.0), (15.0, 25.0), (25.0, 40.0), (40.0, 64.0))
    totals = {f"{lo}-{hi}Hz": [] for lo, hi in bands}
    corrs = []
    for rid in ("100", "200", "209"):
        rec = wfdb.rdrecord(str(DATA_RAW_DIR / rid))
        ch = rec.sig_name.index("MLII") if "MLII" in rec.sig_name else 0
        sig = rec.p_signal[: 120 * SAMPLING_RATE_HZ, ch].astype(np.float64)
        # Roundtrip 360 -> 128 -> 360 (anti-aliased polyphase resampling)
        s128 = sps.resample_poly(sig, 128, 360)
        s360 = sps.resample_poly(s128, 360, 128)[: len(sig)]
        corrs.append(float(np.corrcoef(sig, s360)[0, 1]))
        f, p_orig = sps.welch(sig, fs=SAMPLING_RATE_HZ, nperseg=2048)
        _, p_rt = sps.welch(s360, fs=SAMPLING_RATE_HZ, nperseg=2048)
        for lo, hi in bands:
            m = (f >= lo) & (f < hi)
            e0 = float(np.trapezoid(p_orig[m], f[m]))
            e1 = float(np.trapezoid(p_rt[m], f[m]))
            loss_pct = (1.0 - e1 / e0) * 100.0 if e0 > 0 else 0.0
            totals[f"{lo}-{hi}Hz"].append(loss_pct)
    out = {
        "mean_waveform_corr": round(float(np.mean(corrs)), 5),
        "band_energy_loss_pct": {k: round(float(np.mean(v)), 2) for k, v in totals.items()},
    }
    print(f"  mean corr={out['mean_waveform_corr']} | band energy loss={out['band_energy_loss_pct']}", flush=True)
    return out


def audit_domain_shift() -> dict:
    print("\n=== 3b. Per-Database / Native-Fs Held-Out Test Audit ===", flush=True)
    mc = np.load(DATA_PROCESSED_DIR / "master_common.npz", allow_pickle=True)
    X_all, r_all, rec_all, sp_all = mc["X"], mc["r"], mc["record"], mc["split"]
    ds_all = mc["dataset"]
    y_all, y_vals = mc["y"], [str(v) for v in mc["y_values"]]
    rg_all, rg_vals = mc["rhythm_grp"], [str(v) for v in mc["rhythm_grp_values"]]
    rng = np.random.default_rng(SEED)

    out: dict[str, dict] = {"beat_10_aug": {}, "rhythm_10_aug": {}}

    # Beat 7__phase2 per-DB
    beat_model = REPO / "models/trained_models/phase2/7/float32.tflite"
    b_map = {y_vals.index(c): i for i, c in enumerate(("N", "S", "V"))}
    b_valid = (sp_all == "test") & np.isin(y_all, list(b_map.keys()))
    for db in sorted(set(str(x) for x in np.unique(ds_all[b_valid]))):
        idx = np.flatnonzero(b_valid & (ds_all == db))
        if len(idx) < 50:
            continue
        # Sample whole records up to 15,000 beats per DB
        recs = np.unique(rec_all[idx])
        rng.shuffle(recs)
        chosen, acc = [], 0
        for rc in recs:
            cnt = int(np.sum(rec_all[idx] == rc))
            chosen.append(rc)
            acc += cnt
            if acc >= 15000:
                break
        sub = idx[np.isin(rec_all[idx], chosen)]
        order, starts, ends = _group_records(rec_all[sub], r_all[sub])
        Xs = np.ascontiguousarray(X_all[sub][order], dtype=np.float32)
        rs = r_all[sub][order]
        ys = np.array([b_map[int(v)] for v in y_all[sub][order]], dtype=np.int32)
        rr = _rr_features_fast(rs, starts, ends)
        ctx = _build_ctx_indices(len(Xs), starts, ends, ctx=5)
        probs = _infer_tflite(beat_model, Xs, rr, ctx, batch_progress=f"beat:{db}")
        pred = np.argmax(probs, axis=1)
        recalls = {}
        for ci, cn in enumerate(("N", "S", "V")):
            pos = ys == ci
            if np.any(pos):
                recalls[cn] = round(float(np.mean(pred[pos] == ci)), 3)
        acc_val = round(float(np.mean(pred == ys)), 4)
        out["beat_10_aug"][db] = {"native_fs_hz": NATIVE_FS.get(db), "test_beats": int(len(ys)), "acc": acc_val, "recall": recalls}
        print(f"  Beat  [{db:<13} {NATIVE_FS.get(db, '?'):>3} Hz] n={len(ys):>6,} acc={acc_val:.3f} recall={recalls}", flush=True)

    # Rhythm rhythm_9__phase2 per-DB
    rhy_model = REPO / "models/rhythm_models/phase2/9/float32.tflite"
    r_map = {
        rg_vals.index("SR"): 0, rg_vals.index("BRADY"): 0, rg_vals.index("TACHY"): 0,
        rg_vals.index("AFIB"): 1, rg_vals.index("AFL"): 2, rg_vals.index("OTHER"): 3,
    }
    r_valid = (sp_all == "test") & np.isin(rg_all, list(r_map.keys()))
    for db in sorted(set(str(x) for x in np.unique(ds_all[r_valid]))):
        idx = np.flatnonzero(r_valid & (ds_all == db))
        if len(idx) < 50:
            continue
        recs = np.unique(rec_all[idx])
        rng.shuffle(recs)
        chosen, acc = [], 0
        for rc in recs:
            cnt = int(np.sum(rec_all[idx] == rc))
            chosen.append(rc)
            acc += cnt
            if acc >= 12000:
                break
        sub = idx[np.isin(rec_all[idx], chosen)]
        order, starts, ends = _group_records(rec_all[sub], r_all[sub])
        Xs = np.ascontiguousarray(X_all[sub][order], dtype=np.float32)
        rs = r_all[sub][order]
        ys = np.array([r_map[int(v)] for v in rg_all[sub][order]], dtype=np.int32)
        rr = _rr_features_fast(rs, starts, ends)
        ctx = _build_ctx_indices(len(Xs), starts, ends, ctx=5)
        probs = _infer_tflite(rhy_model, Xs, rr, ctx, batch_progress=f"rhythm:{db}")
        pred = np.argmax(probs, axis=1)
        recalls = {}
        for ci, cn in enumerate(("SR", "AFIB", "AFL", "OTHER")):
            pos = ys == ci
            if np.any(pos):
                recalls[cn] = round(float(np.mean(pred[pos] == ci)), 3)
        acc_val = round(float(np.mean(pred == ys)), 4)
        out["rhythm_10_aug"][db] = {"native_fs_hz": NATIVE_FS.get(db), "test_beats": int(len(ys)), "acc": acc_val, "recall": recalls}
        print(f"  Rhy   [{db:<13} {NATIVE_FS.get(db, '?'):>3} Hz] n={len(ys):>6,} acc={acc_val:.3f} recall={recalls}", flush=True)
    return out


def main() -> None:
    payload = {
        "schema_version": 1,
        "generated_by": "src/evaluation/audit_rpeak_quant_domain.py",
        "rpeak_validation": audit_rpeak(),
        "quantization_f32_vs_int8": audit_quantization(),
        "resampling_360_128_360_loss": audit_resampling_loss(),
        "domain_shift_by_database": audit_domain_shift(),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
