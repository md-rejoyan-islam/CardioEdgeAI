"""Real-time / upload ECG file parser and multi-model INT8 inference engine.

Parses uploaded ECG recordings (.dat+.hea WFDB, .csv, .txt, .mat, .edf, .wav, .zip),
preprocesses them with the exact training pipeline (resample -> 360 Hz, 0.5-40 Hz
bandpass, NeuroKit2 R-peak detection, per-record z-score, 360-sample windows,
4 normalized RR features), and runs every available trained TFLite model from
models/optimized_models/ and models/trained_models/.
"""
from __future__ import annotations

import json
import os
import re
import struct
import sys
import tempfile
import time
import zipfile
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
import scipy.io as sio
import scipy.signal as sps
import wfdb

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.config import SAMPLING_RATE_HZ  # noqa: E402
from src.data import common  # noqa: E402
from src.data.cardiotouch import ScpNotDecodedError, read_scp_info  # noqa: E402
from src.data.preprocess import bandpass, detect_r_peaks  # noqa: E402
from src.models.cnn import RR_MEAN_S, RR_STD_S, rr_feature_matrix  # noqa: E402

CLASSES_3 = ("N", "S", "V")
CLASSES_5 = ("N", "S", "V", "F", "Q")
CLASSES_7 = ("N", "L", "R", "S", "V", "F", "Q")
CLASSES = CLASSES_3
RHYTHM_CLASSES = ("SR", "AFIB", "AFL", "OTHER")
LEGACY_RHYTHM_CLASSES = ("SR", "AFIB", "AFL", "BRADY", "TACHY", "OTHER")
PREVIEW_FS = 200
PREVIEW_MAX_SEC = 30
RR_HIGH_S = 2.5
RR_PAUSE_MS = 2500.0
RR_BORDERLINE_MS = 2000.0
DEFAULT_STAGE = "before"  # float32.tflite on CPU server; falls back to int8.tflite if absent

BEAT_LABELS = {
    "N": "Normal Sinus (N)",
    "L": "LBBB (L)",
    "R": "RBBB (R)",
    "S": "PAC / Supraventricular (S)",
    "V": "PVC / Ventricular (V)",
    "F": "Fusion Beat (F)",
    "Q": "Paced / Unknown (Q)",
}

RHYTHM_LABELS = {
    "SR":    "Sinus Rhythm",
    "AFIB":  "Atrial Fibrillation (AFib)",
    "AFL":   "Atrial Flutter",
    "OTHER": "SVT / Other Rhythm",
}

CATEGORIES = [
    {"id": "nsr",              "name": "Normal Sinus Rhythm",        "level": "Beat",    "layer": "Beat Model"},
    {"id": "lbbb",             "name": "LBBB (Left Bundle Block)",   "level": "Beat",    "layer": "Beat Model"},
    {"id": "rbbb",             "name": "RBBB (Right Bundle Block)",  "level": "Beat",    "layer": "Beat Model"},
    {"id": "pac",              "name": "PAC / Supraventricular",     "level": "Beat",    "layer": "Beat Model"},
    {"id": "pvc",              "name": "PVC / Ventricular",          "level": "Beat",    "layer": "Beat Model"},
    {"id": "fusion",           "name": "Fusion Beat (F)",            "level": "Beat",    "layer": "Beat Model"},
    {"id": "paced",            "name": "Paced / Unknown (Q)",        "level": "Beat",    "layer": "Beat Model"},
    {"id": "afib",             "name": "Atrial Fibrillation",        "level": "Rhythm",  "layer": "Rhythm Layer"},
    {"id": "afl",              "name": "Atrial Flutter",             "level": "Rhythm",  "layer": "Rhythm Layer"},
    {"id": "brady",            "name": "Sinus Bradycardia",          "level": "Rate",    "layer": "Rhythm Layer"},
    {"id": "tachy",            "name": "Sinus Tachycardia",          "level": "Rate",    "layer": "Rhythm Layer"},
    {"id": "svt_other",        "name": "SVT / Other Rhythm",         "level": "Rhythm",  "layer": "Rhythm Layer"},
    {"id": "vt",               "name": "Ventricular Tachycardia (VT)", "level": "Pattern", "layer": "Pattern Rule"},
    {"id": "bigeminy_couplet", "name": "Ventricular Bigeminy / Couplet", "level": "Pattern", "layer": "Pattern Rule"},
    {"id": "sinus_pause",      "name": "Sinus Pause / Arrest",       "level": "Pattern", "layer": "Pattern Rule"},
    {"id": "bbb",              "name": "Wide QRS / Conduction Delay", "level": "Conduction", "layer": "QRS Rule"},
]

MODEL_NAMES = {
    "5": "1D-CNN (Morphology-Only)",
    "6": "Two-Branch 1D-CNN + RR",
    "7": "Depthwise-Separable CNN + RR",
    "8": "Tiny ResNet-1D + RR",
    "9": "1D-CNN + Unrolled GRU",
    "10": "Tiny Transformer (5-Beat)",
    "10kd": "Distilled Student (CNN + RR)",
    "11": "Tiny Dilated TCN + RR",
}


def _read_text_signal(path: Path, fs_override: float | None = None) -> tuple[np.ndarray, float]:
    """Read 1-column (mV) or >=2-column (time_s/index, mV) CSV/TXT exports."""
    rows_2: list[tuple[float, float]] = []
    rows_1: list[float] = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = [p.strip() for p in re.split(r"[,;\t ]+", s) if p.strip()]
            nums: list[float] = []
            for p in parts[:3]:
                try:
                    nums.append(float(p))
                except ValueError:
                    break
            if len(nums) >= 2 and len(nums) == min(len(parts), 3):
                rows_2.append((nums[0], nums[1]))
            elif len(nums) == 1 and len(parts) == 1:
                rows_1.append(nums[0])

    if len(rows_2) >= 20:
        arr = np.asarray(rows_2, dtype=np.float64)
        col0, col1 = arr[:, 0], arr[:, 1]
        diffs = np.diff(col0)
        med = float(np.median(diffs)) if len(diffs) else 0.0
        if fs_override:
            return col1, float(fs_override)
        # Heuristic: monotonic seconds yield 10..5000 Hz; integer sample indices give dt >= 1
        if med > 0 and 10.0 <= (1.0 / med) <= 5000.0 and not np.allclose(diffs, 1.0):
            return col1, float(1.0 / med)
        return col1, float(SAMPLING_RATE_HZ)

    if len(rows_1) >= 20:
        return np.asarray(rows_1, dtype=np.float64), float(fs_override or SAMPLING_RATE_HZ)

    raise ValueError(f"Could not parse numeric ECG samples from {path.name}")


def _read_edf(path: Path) -> tuple[np.ndarray, float, str]:
    """Minimal standard-library EDF/EDF+ reader returning (signal_mv, fs, channel_label)."""
    with open(path, "rb") as fh:
        hdr = fh.read(256)
        if len(hdr) < 256:
            raise ValueError(f"{path.name}: truncated EDF header")
        num_records = int(hdr[236:244].decode("ascii", "replace").strip() or "-1")
        rec_dur = float(hdr[244:252].decode("ascii", "replace").strip() or "1")
        ns = int(hdr[252:256].decode("ascii", "replace").strip() or "0")
        if ns <= 0 or rec_dur <= 0:
            raise ValueError(f"{path.name}: invalid EDF signal count/duration")
        sh = fh.read(ns * 256)
        if len(sh) < ns * 256:
            raise ValueError(f"{path.name}: truncated EDF signal header")

        def field(offset: int, width: int) -> list[str]:
            base = offset * ns
            return [sh[base + i * width: base + (i + 1) * width].decode("ascii", "replace").strip()
                    for i in range(ns)]

        labels = field(0, 16)
        # offsets in signal header table: label(16), transducer(80), phys_dim(8),
        # phys_min(8), phys_max(8), dig_min(8), dig_max(8), prefilter(80), n_samp(8), reserved(32)
        phys_dims = field(16 + 80, 8)
        phys_min = [float(x) for x in field(16 + 80 + 8, 8)]
        phys_max = [float(x) for x in field(16 + 80 + 16, 8)]
        dig_min = [float(x) for x in field(16 + 80 + 24, 8)]
        dig_max = [float(x) for x in field(16 + 80 + 32, 8)]
        n_samp = [int(x) for x in field(16 + 80 + 40 + 80, 8)]

        ch = 0
        for idx, lbl in enumerate(labels):
            up = lbl.upper()
            if any(k in up for k in ("MLII", "ECG", "II", "V5", "LEAD")):
                ch = idx
                break

        raw_bytes = fh.read()

    rec_samples = sum(n_samp)
    if rec_samples <= 0:
        raise ValueError(f"{path.name}: zero samples per EDF record")
    avail_records = len(raw_bytes) // (rec_samples * 2)
    if num_records > 0:
        avail_records = min(avail_records, num_records)
    if avail_records <= 0:
        raise ValueError(f"{path.name}: no data records found")

    all_i16 = np.frombuffer(raw_bytes[: avail_records * rec_samples * 2], dtype="<i2")
    blocks = all_i16.reshape(avail_records, rec_samples)
    off = sum(n_samp[:ch])
    sig_dig = blocks[:, off: off + n_samp[ch]].reshape(-1).astype(np.float64)
    scale = (phys_max[ch] - phys_min[ch]) / ((dig_max[ch] - dig_min[ch]) or 1.0)
    sig = (sig_dig - dig_min[ch]) * scale + phys_min[ch]
    if phys_dims[ch].lower() in ("uv", "µv"):
        sig = sig / 1000.0
    fs = n_samp[ch] / rec_dur
    return sig, float(fs), labels[ch]


def _read_mat(path: Path, fs_override: float | None = None) -> tuple[np.ndarray, float]:
    """Load 1D/2D ECG signal from a MATLAB .mat file (CPSC 2018 / MIT-BIH style)."""
    mat = sio.loadmat(str(path), squeeze_me=True, struct_as_record=False)
    fs = float(fs_override) if fs_override else None
    for k in ("fs", "Fs", "FS", "sampling_rate", "sample_rate"):
        if k in mat and np.isscalar(mat[k]):
            fs = float(mat[k])
            break

    sig_arr = None
    if "ECG" in mat and hasattr(mat["ECG"], "data"):
        sig_arr = np.asarray(mat["ECG"].data, dtype=np.float64)
        if fs is None:
            fs = 500.0  # CPSC 2018 standard rate
    else:
        candidates = []
        for k, v in mat.items():
            if k.startswith("__"):
                continue
            if isinstance(v, np.ndarray) and np.issubdtype(v.dtype, np.number) and v.size >= 100:
                candidates.append((v.size, k, v))
        if not candidates:
            raise ValueError(f"{path.name}: no numeric ECG array found inside .mat")
        candidates.sort(reverse=True)
        _, name, best = candidates[0]
        sig_arr = np.asarray(best, dtype=np.float64)
        if fs is None:
            # 12-lead CPSC / Chapman .mat recordings default to 500 Hz; MIT-BIH val to 360 Hz
            fs = 500.0 if (sig_arr.ndim == 2 and min(sig_arr.shape) == 12) else float(SAMPLING_RATE_HZ)

    if sig_arr.ndim == 2:
        # Shape (channels, samples) or (samples, channels); lead II is index 1 in 12-lead
        if sig_arr.shape[0] <= 16 and sig_arr.shape[1] > sig_arr.shape[0]:
            ch = 1 if sig_arr.shape[0] >= 12 else 0
            sig = sig_arr[ch, :]
        else:
            ch = 1 if sig_arr.shape[1] >= 12 else 0
            sig = sig_arr[:, ch]
    else:
        sig = sig_arr.reshape(-1)
    return sig.astype(np.float64), float(fs)


def _read_wfdb(hea_path: Path) -> tuple[np.ndarray, float, str]:
    rec = wfdb.rdrecord(str(hea_path.with_suffix("")))
    names = list(rec.sig_name or [])
    ch = 0
    for cand in ("MLII", "II", "ML2", "ECG", "V5"):
        if cand in names:
            ch = common.find_lead(names, cand)
            break
    sig = rec.p_signal[:, ch].astype(np.float64)
    lead_name = names[ch] if names else f"ch{ch}"
    return sig, float(rec.fs), lead_name


def _extract_safe_zip(zip_path: Path, dst_dir: Path) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            target = (dst_dir / Path(member.filename).name).resolve()
            if not str(target).startswith(str(dst_dir.resolve())):
                continue
            target.write_bytes(zf.read(member.filename))


def load_uploaded_ecg(
    files: list[tuple[str, bytes]], fs_override: float | None = None
) -> dict:
    """Save uploaded file(s) safely to a temp dir and decode the ECG signal."""
    if not files:
        raise ValueError("No files uploaded.")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        saved: list[Path] = []
        for raw_name, blob in files:
            clean_name = Path(raw_name).name
            if not clean_name:
                continue
            p = tmp_dir / clean_name
            p.write_bytes(blob)
            saved.append(p)

        for p in list(saved):
            if p.suffix.lower() == ".zip":
                _extract_safe_zip(p, tmp_dir)

        all_files = sorted(tmp_dir.iterdir(), key=lambda x: x.name)
        hea_files = [p for p in all_files if p.suffix.lower() == ".hea"]
        dat_files = [p for p in all_files if p.suffix.lower() == ".dat"]

        for hea in hea_files:
            if (
                hea.with_suffix(".dat").exists()
                or hea.with_suffix(".mat").exists()
                or any(d.stem == hea.stem for d in dat_files)
            ):
                sig, fs, lead = _read_wfdb(hea)
                return {"signal": sig, "fs": fs, "label": hea.name, "format": f"WFDB ({lead})"}

        if dat_files and not hea_files:
            raise ValueError(
                f"WFDB file '{dat_files[0].name}' needs its matching '.hea' header file. "
                "Select both .dat and .hea together (or upload a .zip containing both)."
            )

        for p in all_files:
            suf = p.suffix.lower()
            if suf in (".scp", ".ecg") or p.read_bytes()[:6] == b"SCPECG":
                info = read_scp_info(p)
                raise ScpNotDecodedError(
                    f"{p.name} is an SCP-ECG file ({info['sections']} sections) — export CSV or WFDB."
                )
            if suf == ".edf":
                sig, fs, ch = _read_edf(p)
                return {"signal": sig, "fs": fs, "label": p.name, "format": f"EDF ({ch})"}
            if suf == ".mat":
                sig, fs = _read_mat(p, fs_override)
                return {"signal": sig, "fs": fs, "label": p.name, "format": "MATLAB .mat"}
            if suf == ".wav":
                from scipy.io import wavfile
                fs_w, data = wavfile.read(p)
                arr = data.astype(np.float64)
                if arr.ndim > 1:
                    arr = arr[:, 0]
                peak = np.abs(arr).max() or 1.0
                return {"signal": arr / peak * 2.0, "fs": float(fs_override or fs_w),
                        "label": p.name, "format": "WAV audio"}
            if suf in (".csv", ".txt"):
                sig, fs = _read_text_signal(p, fs_override)
                return {"signal": sig, "fs": fs, "label": p.name, "format": suf.upper().lstrip(".")}

        raise ValueError(
            "Unsupported file set. Upload .dat + .hea, .csv, .mat, .edf, .txt, .wav, or .zip."
        )


def _resolve_model_classes(n_out: int, explicit=None, task: str = "beat") -> tuple[str, ...]:
    """Resolve output class tuple dynamically for 3/5/7-class beat models or 6-class rhythm models."""
    if isinstance(explicit, (list, tuple)) and len(explicit) == n_out:
        return tuple(str(x) for x in explicit)
    if task == "rhythm":
        if n_out == len(RHYTHM_CLASSES):
            return RHYTHM_CLASSES
        if n_out == len(LEGACY_RHYTHM_CLASSES):
            return LEGACY_RHYTHM_CLASSES
        return tuple(f"R{i}" for i in range(n_out))
    if n_out == 7:
        return CLASSES_7
    if n_out == 5:
        return CLASSES_5
    if n_out == 3:
        return CLASSES_3
    return tuple(f"C{i}" for i in range(n_out))


def _scan_tflite_models(stage: str = "after", want_task: str = "beat") -> list[dict]:
    """Discover trained TFLite models for `beat` (3/5/7 classes) or `rhythm` (6 classes)."""
    found: dict[tuple[str, str], dict] = {}
    search_roots = [REPO / "models" / "trained_models"]
    if want_task == "rhythm":
        search_roots.append(REPO / "models" / "rhythm_models")
    opt_dir = REPO / "models" / "optimized_models" / "models"

    for root in search_roots:
        if not root.is_dir():
            continue
        for jpath in sorted(root.rglob("*.json")):
            try:
                meta = json.loads(jpath.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(meta, dict):
                continue
            stem = jpath.stem
            task = str(meta.get("task") or "").lower()
            is_rhythm = (
                task == "rhythm"
                or root.name == "rhythm_models"
                or stem.startswith("rhythm")
                or meta.get("classes") in (list(RHYTHM_CLASSES), list(LEGACY_RHYTHM_CLASSES))
            )
            if (want_task == "rhythm") != is_rhythm:
                continue

            tag = "plain"
            key = stem
            for cand in ("beat7_phase2", "beat7_aug", "beat7_deploy", "beat7", "deploynoaug", "deploy", "phase2", "aug"):
                if stem.endswith(f"_{cand}"):
                    key = stem[: -len(cand) - 1]
                    tag = cand
                    break
            if want_task == "beat" and key not in MODEL_NAMES:
                continue
            # the folder tools/optimize_models.py keeps the INT8 copy of this run in
            opt_tag = ("rhythm" if tag == "plain" else f"rhythm_{tag}") if is_rhythm else tag

            mdir = jpath.parent
            opt_int8 = opt_dir / opt_tag / key / "int8.tflite"
            loc_int8 = mdir / "int8.tflite"
            loc_f32 = mdir / "float32.tflite"
            int8_path = opt_int8 if opt_int8.is_file() else (loc_int8 if loc_int8.is_file() else None)
            f32_path = loc_f32 if loc_f32.is_file() else None

            tflite_path = (f32_path or int8_path) if stage == "before" else (int8_path or f32_path)
            if not tflite_path or not tflite_path.is_file():
                continue

            # Use a stage-independent reference score (float32 preferred, else after)
            # so `before` and `after` ALWAYS rank and select the exact same model UID.
            ref_before = ((meta.get("before") or {}).get("accuracy") or {}).get("mitbih") or {}
            ref_after = ((meta.get("after") or {}).get("accuracy") or {}).get("mitbih") or {}
            ref_f1 = float(ref_before.get("macro_f1") or ref_after.get("macro_f1") or 0.0)
            stage_metrics = ((meta.get(stage) or meta.get("before") or meta.get("after") or {}).get("accuracy") or {}).get("mitbih") or {}
            found[(key, tag)] = {
                "uid": f"{key}__{tag}",
                "key": key,
                "tag": tag,
                "task": "rhythm" if is_rhythm else "beat",
                "name": meta.get("name") or MODEL_NAMES.get(key, f"Model {key}"),
                "classes": meta.get("classes"),
                "path": tflite_path,
                "int8_path": int8_path,
                "float32_path": f32_path,
                "quantized": tflite_path.name == "int8.tflite",
                "mitbih_f1": float(stage_metrics.get("macro_f1") or ref_f1),
                "sort_f1": ref_f1,
                "sequence": bool(meta.get("sequence", False)),
            }

    deployed_src = ""
    hdr = REPO / "deploy" / "esp32" / "CardioEdgeAI" / "model.h"
    if hdr.is_file():
        for line in hdr.read_text(encoding="utf-8", errors="replace").splitlines()[:6]:
            if line.startswith("// source:"):
                deployed_src = line.split(":", 1)[1].strip()
                break

    items = list(found.values())
    for it in items:
        k, t = it["key"], it["tag"]
        it["is_deployed"] = bool(deployed_src) and (
            f"optimized_models/models/{t}/{k}/" in deployed_src
            or (t == "plain" and f"trained_models/{k}/" in deployed_src)
            or (t != "plain" and f"/{t}/{k}/" in deployed_src)
        )
    if want_task == "rhythm":
        # Prefer multi-beat sequence models (9, 10) over 1.0 s single-beat CNNs for rhythm
        items.sort(key=lambda x: (
            not (x["sequence"] or x["key"].endswith(("9", "10"))),
            not x["is_deployed"], x["tag"] != "plain", -x["sort_f1"], x["key"],
        ))
    else:
        items.sort(key=lambda x: (not x["is_deployed"], x["tag"] != "plain", -x["sort_f1"], x["key"]))
    return items


def _discover_runnable_models(stage: str = DEFAULT_STAGE) -> list[dict]:
    """Find every trained Beat TFLite model (3/5/7 classes)."""
    return _scan_tflite_models(stage=stage, want_task="beat")


def _discover_rhythm_models(stage: str = DEFAULT_STAGE) -> list[dict]:
    """Find every trained Rhythm TFLite model (4 classes: SR/AFIB/AFL/OTHER; prefers multi-beat sequence models)."""
    return _scan_tflite_models(stage=stage, want_task="rhythm")


def _quantize_for_tensor(details: dict, arr: np.ndarray) -> np.ndarray:
    dtype = details["dtype"]
    if dtype == np.int8:
        scale, zp = details["quantization"]
        scale = scale or 1.0
        return np.clip(np.round(arr / scale) + zp, -128, 127).astype(np.int8)
    if dtype == np.uint8:
        scale, zp = details["quantization"]
        scale = scale or 1.0
        return np.clip(np.round(arr / scale) + zp, 0, 255).astype(np.uint8)
    return arr.astype(np.float32)


def _dequantize_output(details: dict, raw: np.ndarray) -> np.ndarray:
    if details["dtype"] in (np.int8, np.uint8):
        scale, zp = details["quantization"]
        probs = (raw.astype(np.float32) - zp) * (scale or 1.0)
    else:
        probs = raw.astype(np.float32)
    probs = np.nan_to_num(probs, nan=0.0, posinf=1.0, neginf=0.0)
    probs = np.clip(probs, 0.0, None)
    row_sums = probs.sum(axis=-1, keepdims=True)
    bad = ~np.isfinite(row_sums[:, 0]) | (row_sums[:, 0] <= 1e-8)
    if np.any(bad):
        clean_raw = np.nan_to_num(raw[bad].astype(np.float32), nan=0.0, posinf=10.0, neginf=-10.0)
        ex = np.exp(clean_raw - np.max(clean_raw, axis=-1, keepdims=True))
        probs[bad] = ex / np.maximum(np.sum(ex, axis=-1, keepdims=True), 1e-8)
        row_sums = probs.sum(axis=-1, keepdims=True)
    return probs / np.maximum(row_sums, 1e-8)


def _prepare_model_inputs(inputs: list[dict], X: np.ndarray, RR: np.ndarray) -> list[tuple[dict, np.ndarray]]:
    """Bind every input tensor (single-beat, multi-beat beat_0..beat_4, or 4D sequence + RR)."""
    n = len(X)
    beat_tags = {}
    for d in inputs:
        m = re.search(r"beat_(\d+)", d.get("name", ""))
        if m:
            beat_tags[d["index"]] = int(m.group(1))
    max_slot = max(beat_tags.values(), default=0)

    bound: list[tuple[dict, np.ndarray]] = []
    for d in inputs:
        shp = tuple(int(s) for s in d["shape"])
        if d["index"] in beat_tags:
            slot = beat_tags[d["index"]]
            idx = np.clip(np.arange(n) - (max_slot - slot), 0, n - 1)
            arr = X[idx, :, None]
        elif len(shp) == 4:
            ctx = shp[1]
            seq_idx = np.clip(np.arange(n)[:, None] - np.arange(ctx - 1, -1, -1), 0, n - 1)
            arr = X[seq_idx, :, None]
        elif len(shp) == 3 and shp[2] == 4:
            ctx = shp[1]
            seq_idx = np.clip(np.arange(n)[:, None] - np.arange(ctx - 1, -1, -1), 0, n - 1)
            arr = RR[seq_idx]
        elif shp[1:] == (4,):
            arr = RR
        else:
            arr = X[:, :, None]
        bound.append((d, arr))
    return bound


def _rhythm_episode_stats(probs: np.ndarray, cls_tuple: tuple[str, ...]) -> dict:
    """Sliding-window rhythm episode aggregation (20-beat window, 10-beat stride).

    Prevents paroxysmal arrhythmias (AFib / AFL / SVT) in long 30-120 min Holter
    recordings from being averaged away by long stretches of Sinus Rhythm.
    """
    n = len(probs)
    if n == 0:
        return {}
    # Collapse legacy 6-class BRADY/TACHY outputs into SR for clean 4-class stats
    p4 = np.zeros((n, len(RHYTHM_CLASSES)), dtype=np.float32)
    for ci, cls in enumerate(cls_tuple):
        if cls in ("BRADY", "TACHY", "SR"):
            p4[:, 0] += probs[:, ci]
        elif cls in RHYTHM_CLASSES:
            p4[:, RHYTHM_CLASSES.index(cls)] += probs[:, ci]

    win_len = min(20, n)
    stride = 10 if n >= 30 else win_len
    starts = list(range(0, max(1, n - win_len + 1), stride))
    if starts[-1] + win_len < n:
        starts.append(n - win_len)

    win_means = np.array([np.mean(p4[s:s + win_len], axis=0) for s in starts], dtype=np.float32)
    win_top = np.argmax(win_means, axis=1)
    n_win = len(win_means)

    stats: dict[str, dict] = {}
    for ci, code in enumerate(RHYTHM_CLASSES):
        col = win_means[:, ci]
        hit_mask = (win_top == ci) & (col >= 0.45)
        # Count contiguous episode runs across sliding windows
        ep_count = 0
        in_ep = False
        for h in hit_mask:
            if h and not in_ep:
                ep_count += 1
                in_ep = True
            elif not h:
                in_ep = False
        stats[code] = {
            "window_pct": round(100.0 * float(np.sum(hit_mask)) / max(n_win, 1), 1),
            "peak_prob": round(float(np.max(col)) * 100.0, 1),
            "episodes": int(ep_count),
            "n_windows": int(n_win),
        }
    return stats


def _run_tflite_on_beats(model_info: dict, X: np.ndarray, RR: np.ndarray) -> dict:
    """Run one TFLite model (3/5/7-class beat OR 4-class rhythm) over beats in the recording."""
    import tensorflow as tf

    interpreter = tf.lite.Interpreter(model_path=str(model_info["path"]), num_threads=2)
    interpreter.allocate_tensors()
    inputs = interpreter.get_input_details()
    out_det = interpreter.get_output_details()[0]
    bound = _prepare_model_inputs(inputs, X, RR)

    task = model_info.get("task", "beat")
    n_out = int(out_det["shape"][-1])
    cls_tuple = _resolve_model_classes(n_out, model_info.get("classes"), task=task)

    n = len(X)
    probs = np.zeros((n, n_out), dtype=np.float32)
    t0 = time.perf_counter()
    for i in range(n):
        for det, arr in bound:
            interpreter.set_tensor(det["index"], _quantize_for_tensor(det, arr[i:i + 1]))
        interpreter.invoke()
        probs[i] = _dequantize_output(out_det, interpreter.get_tensor(out_det["index"]))[0]
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # Apply validation-tuned SVEB (S/PAC)-aware calibration if saved (P085_2026)
    calib_applied = False
    if task == "beat" and n_out == 3:
        w = _load_sveb_weights(model_info["uid"])
        if w is not None:
            probs = probs * w[None, :]
            probs = probs / np.maximum(probs.sum(axis=1, keepdims=True), 1e-8)
            calib_applied = True

    pred_idx = np.argmax(probs, axis=1)
    confs = probs[np.arange(n), pred_idx]
    raw_counts = {cls: int((pred_idx == ci).sum()) for ci, cls in enumerate(cls_tuple)}
    all_keys = RHYTHM_CLASSES if task == "rhythm" else CLASSES_7
    counts = {cls: int(raw_counts.get(cls, 0)) for cls in all_keys}
    mean_probs = {cls: round(float(np.mean(probs[:, ci])) * 100.0, 2) for ci, cls in enumerate(cls_tuple)}
    ep_stats = _rhythm_episode_stats(probs, cls_tuple) if task == "rhythm" else None
    return {
        "uid": model_info["uid"],
        "key": model_info["key"],
        "tag": model_info["tag"],
        "task": task,
        "name": model_info["name"],
        "is_deployed": model_info["is_deployed"],
        "quantized": model_info["quantized"],
        "sveb_calibrated": calib_applied,
        "supported_classes": list(cls_tuple),
        "per_beat": [cls_tuple[i] for i in pred_idx],
        "beat_conf": [round(float(c), 4) for c in confs],
        "counts": counts,
        "mean_probs": mean_probs,
        "episode_stats": ep_stats,
        "mean_conf": round(float(np.mean(confs)) * 100.0, 1),
        "total_ms": round(elapsed_ms, 2),
        "ms_per_beat": round(elapsed_ms / max(n, 1), 3),
    }


_SVEB_CALIB_CACHE: dict | None = None


def _load_sveb_weights(uid: str) -> np.ndarray | None:
    """Load optional validation-selected SVEB calibration weights (P085_2026)."""
    global _SVEB_CALIB_CACHE
    cpath = REPO / "models" / "calibration" / "sveb_calib.json"
    if _SVEB_CALIB_CACHE is None:
        try:
            _SVEB_CALIB_CACHE = json.loads(cpath.read_text(encoding="utf-8")) if cpath.is_file() else {}
        except Exception:
            _SVEB_CALIB_CACHE = {}
    entry = (_SVEB_CALIB_CACHE or {}).get(uid) or {}
    if not entry.get("active"):
        return None
    w = entry.get("weights")
    if isinstance(w, list) and len(w) == 3:
        return np.asarray(w, dtype=np.float32)
    return None


_THRESHOLD_CALIB_CACHE: dict | None = None


def _load_threshold_calibration(uid: str) -> dict | None:
    """Load validation-calibrated per-class thresholds & test Sens/Spec/FA/h metrics."""
    global _THRESHOLD_CALIB_CACHE
    cpath = REPO / "models" / "calibration" / "per_class_thresholds.json"
    if _THRESHOLD_CALIB_CACHE is None:
        try:
            raw = json.loads(cpath.read_text(encoding="utf-8")) if cpath.is_file() else {}
            _THRESHOLD_CALIB_CACHE = raw.get("models") if isinstance(raw, dict) else {}
        except Exception:
            _THRESHOLD_CALIB_CACHE = {}
    return (_THRESHOLD_CALIB_CACHE or {}).get(uid)


def _calibration_summary(uid: str | None, mean_probs_pct: dict[str, float] | None) -> dict | None:
    """Summarize measured test Sensitivity/Specificity/FA/h and calibrated threshold checks."""
    if not uid:
        return None
    entry = _load_threshold_calibration(uid)
    if not entry:
        return None
    per_cls = entry.get("per_class") or {}
    probs_01 = {k: float(v) * 0.01 for k, v in (mean_probs_pct or {}).items()}
    classes_out: dict[str, dict] = {}
    bal_alerts: list[str] = []
    hs_alerts: list[str] = []
    for cls, info in per_cls.items():
        if info.get("is_normal"):
            continue
        vt = info.get("val_thresholds") or {}
        bal_t = float((vt.get("balanced") or {}).get("threshold", 0.5))
        hs_t = float((vt.get("high_sensitivity") or {}).get("threshold", 0.5))
        lfa_t = float((vt.get("low_false_alarm") or {}).get("threshold", 0.5))
        ta = info.get("test_argmax") or {}
        tb = info.get("test_balanced") or {}
        p_val = probs_01.get(cls, 0.0)
        if p_val >= bal_t:
            bal_alerts.append(cls)
        if p_val >= hs_t:
            hs_alerts.append(cls)
        classes_out[cls] = {
            "thresholds": {"balanced": bal_t, "high_sensitivity": hs_t, "low_false_alarm": lfa_t},
            "test_argmax": {
                "auroc": ta.get("auroc"),
                "sensitivity": ta.get("sensitivity"),
                "specificity": ta.get("specificity"),
                "f1": ta.get("f1"),
                "raw_fa_per_hour": ta.get("raw_fa_per_hour"),
                "debounced_fa_per_hour": ta.get("debounced_fa_per_hour"),
            },
            "test_balanced": {
                "sensitivity": tb.get("sensitivity"),
                "specificity": tb.get("specificity"),
                "f1": tb.get("f1"),
                "debounced_fa_per_hour": tb.get("debounced_fa_per_hour"),
            },
        }
    return {
        "uid": uid,
        "test_hours": entry.get("test_hours"),
        "test_beats": entry.get("test_beats"),
        "classes": classes_out,
        "balanced_mean_prob_alerts": bal_alerts,
        "high_sens_mean_prob_alerts": hs_alerts,
    }


_FUSION_AFIB_CACHE: dict | None = None


def _compute_fusion_afib(
    rhythm_layer: dict | None,
    rr_biomarkers: dict | None,
    beat_windows: np.ndarray | None = None,
) -> dict | None:
    """Compute validated 20-beat CNN + RR + P-wave AFib fusion probability (AUROC 0.9582)."""
    global _FUSION_AFIB_CACHE
    cpath = REPO / "models" / "calibration" / "afib_fusion_episode_audit.json"
    if _FUSION_AFIB_CACHE is None:
        try:
            raw = json.loads(cpath.read_text(encoding="utf-8")) if cpath.is_file() else {}
            comp = raw.get("episode_comparison") or {}
            # Prefer 12-feature CNN+RR+P-wave fusion when available & windows are supplied
            _FUSION_AFIB_CACHE = comp.get("fusion_cnn_rr_pwave") or comp.get("fusion_cnn_plus_rr") or {}
        except Exception:
            _FUSION_AFIB_CACHE = {}
    info = _FUSION_AFIB_CACHE or {}
    if not info or not rhythm_layer or rhythm_layer.get("source") != "ai_model" or not rr_biomarkers:
        return None
    mu = np.asarray(info.get("scaler_mean", []), dtype=np.float64)
    sd = np.asarray(info.get("scaler_std", []), dtype=np.float64)
    coef = np.asarray(info.get("coef", []), dtype=np.float64)
    if len(mu) not in (9, 12) or len(sd) != len(mu) or len(coef) != len(mu):
        return None
    mp = rhythm_layer.get("mean_probs") or rhythm_layer.get("scores") or {}
    ep_af = (rhythm_layer.get("episodes") or {}).get("AFIB") or {}
    cnn_af = float(mp.get("AFIB", 0.0)) * 0.01
    cnn_p80 = max(cnn_af, float(ep_af.get("peak_prob", 0.0)) * 0.008)
    base = [
        cnn_af,
        cnn_p80,
        float(mp.get("SR", 0.0)) * 0.01,
        float(mp.get("AFL", 0.0)) * 0.01,
        float(mp.get("OTHER", 0.0)) * 0.01,
        float(rr_biomarkers.get("rr_cv", 0.0)),
        float(rr_biomarkers.get("pnn50_pct", 0.0)) * 0.01,
        float(rr_biomarkers.get("shannon_entropy", 0.0)),
        float(rr_biomarkers.get("turning_point_ratio", 0.0)),
    ]
    if len(mu) == 12:
        if beat_windows is None or len(beat_windows) < 4:
            return None
        pw = np.asarray(beat_windows[:, 65:125], dtype=np.float64)
        p_energy = float(np.mean(pw * pw))
        p_peak = float(np.mean(np.max(np.abs(pw), axis=1)))
        tmpl = np.median(pw, axis=0)
        tm_c = tmpl - tmpl.mean()
        tm_n = float(np.linalg.norm(tm_c))
        if tm_n < 1e-6:
            p_corr = 0.0
        else:
            pw_c = pw - pw.mean(axis=1, keepdims=True)
            norms = np.linalg.norm(pw_c, axis=1)
            ok = norms > 1e-6
            corrs = np.zeros(len(pw), dtype=np.float64)
            corrs[ok] = (pw_c[ok] @ tm_c) / (norms[ok] * tm_n)
            p_corr = float(np.mean(corrs))
        base.extend([p_energy, p_peak, p_corr])

    vec = np.asarray(base, dtype=np.float64)
    z = float(np.dot((vec - mu) / np.maximum(sd, 1e-6), coef) + float(info.get("intercept", 0.0)))
    prob = float(1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0))))
    thr = float((info.get("test_metrics") or {}).get("threshold", 0.5))
    return {
        "prob_pct": round(prob * 100.0, 1),
        "threshold_pct": round(thr * 100.0, 1),
        "flag": prob >= thr,
        "auroc": (info.get("test_metrics") or {}).get("auroc"),
        "n_features": int(len(mu)),
        "note": "CNN + RR + P-wave absence fusion (val-calibrated; reduces AFDB AFIB->AFL & false alarms)",
    }


def _compute_rr_biomarkers(rr_valid: np.ndarray) -> dict:
    """Dedicated RR-interval irregularity biomarkers for AFib screening
    (inspired by MDPI Sensors 2025 MAX30003 & ESWA 2023 edge co-inference)."""
    if len(rr_valid) < 4:
        return {
            "rr_cv": 0.0,
            "pnn50_pct": 0.0,
            "shannon_entropy": 0.0,
            "turning_point_ratio": 0.0,
            "afib_rr_hint": False,
        }
    mean_rr = float(np.mean(rr_valid))
    sd_rr = float(np.std(rr_valid))
    rr_cv = sd_rr / max(mean_rr, 1.0)
    diffs = np.abs(np.diff(rr_valid))
    pnn50 = 100.0 * float(np.mean(diffs > 50.0))

    # Normalized Shannon entropy over 16 bins of successive RR deltas
    d_signed = np.diff(rr_valid)
    hist, _ = np.histogram(d_signed, bins=16)
    p = hist[hist > 0].astype(np.float64) / max(float(hist.sum()), 1.0)
    sh_ent = float(-np.sum(p * np.log2(p)) / np.log2(16.0)) if len(p) else 0.0

    # Turning Point Ratio (Dash/Chon AFib detector): random AFib ~ 0.66
    s1 = rr_valid[:-2]
    s2 = rr_valid[1:-1]
    s3 = rr_valid[2:]
    tp = np.sum(((s2 > s1) & (s2 > s3)) | ((s2 < s1) & (s2 < s3)))
    tpr = float(tp) / max(len(s2), 1)

    return {
        "rr_cv": round(rr_cv, 3),
        "pnn50_pct": round(pnn50, 1),
        "shannon_entropy": round(sh_ent, 3),
        "turning_point_ratio": round(tpr, 3),
        "afib_rr_hint": bool(rr_cv >= 0.14 and sh_ent >= 0.65 and 0.54 <= tpr <= 0.77),
    }


def _compute_beat_xai(
    model_info: dict,
    X: np.ndarray,
    RR: np.ndarray,
    per_beat: list[str],
    beat_conf: list[float],
    r_kept: np.ndarray,
) -> dict | None:
    """Fast model-agnostic 1D occlusion saliency map (inspired by ArrhythmiaVision 2025,
    CLARITY-AI 2.0 2026 & QRSAN 2026). Highlights which segment of the beat (P-wave,
    QRS complex, or ST/T-wave) drove the model's prediction."""
    if len(X) == 0 or not model_info.get("path"):
        return None
    try:
        import tensorflow as tf

        # Pick most informative beat: highest-confidence abnormal (V or S), else representative beat
        target_idx = 0
        abn = [i for i, c in enumerate(per_beat) if c in ("V", "S", "L", "R", "F", "Q")]
        if abn:
            target_idx = max(abn, key=lambda i: beat_conf[i])
        elif len(X) > 2:
            target_idx = int(np.argmax(beat_conf))

        interp = tf.lite.Interpreter(model_path=str(model_info["path"]), num_threads=2)
        interp.allocate_tensors()
        inputs = interp.get_input_details()
        out_det = interp.get_output_details()[0]
        n_out = int(out_det["shape"][-1])
        cls_tuple = _resolve_model_classes(n_out, model_info.get("classes"), task="beat")

        def run_one(win_arr: np.ndarray) -> np.ndarray:
            X_tmp = X.copy()
            X_tmp[target_idx] = win_arr
            bound = _prepare_model_inputs(inputs, X_tmp, RR)
            for det, arr in bound:
                interp.set_tensor(det["index"], _quantize_for_tensor(det, arr[target_idx:target_idx + 1]))
            interp.invoke()
            return _dequantize_output(out_det, interp.get_tensor(out_det["index"]))[0]

        orig_win = X[target_idx].astype(np.float32)
        base_probs = run_one(orig_win)
        cls_i = int(np.argmax(base_probs))
        base_p = float(base_probs[cls_i])

        # 12 overlapping 30-sample (~83 ms) windows across 360 samples
        win_sz, stride = 30, 30
        raw_imp = np.zeros(360, dtype=np.float32)
        for s in range(0, 360, stride):
            occ = orig_win.copy()
            occ[s:s + win_sz] = 0.0
            drop = max(0.0, base_p - float(run_one(occ)[cls_i]))
            raw_imp[s:s + win_sz] = drop

        mx = float(np.max(raw_imp))
        if mx > 1e-6:
            norm_imp = raw_imp / mx
        else:
            norm_imp = np.zeros(360, dtype=np.float32)

        peak_pos = int(np.argmax(norm_imp))
        if peak_pos < 115:
            region = "P-wave / PR segment (0–320 ms)"
        elif peak_pos < 185:
            region = "QRS complex (320–515 ms)"
        else:
            region = "ST-segment / T-wave (515–1000 ms)"

        return {
            "beat_index": int(target_idx),
            "beat_t_s": round(float(r_kept[target_idx]) / SAMPLING_RATE_HZ, 3),
            "beat_cls": cls_tuple[cls_i],
            "beat_conf": round(base_p * 100.0, 1),
            "top_region": region,
            "waveform": [round(float(v), 4) for v in orig_win],
            "importance": [round(float(v), 3) for v in norm_imp],
        }
    except Exception:
        return None


def _estimate_qrs_ms(X: np.ndarray) -> float:
    """Physiological median QRS width (ms) around R-peak (sample 144 at 360 Hz).

    Estimates local isoelectric baseline from pre-QRS and post-T quiet segments,
    then walks outward from the QRS peak (and any secondary multiphasic deflection
    >= 35% of peak within +-47 ms) to the 15% amplitude crossing to avoid P/T
    shoulder bleeding. Normal QRS ~70-110 ms; widened >= 130 ms.
    """
    if len(X) == 0:
        return 90.0
    widths = []
    center = 144
    lo, hi = max(0, center - 40), min(X.shape[1], center + 40)
    c_off = center - lo
    step_ms = 1000.0 / SAMPLING_RATE_HZ
    for w in X:
        bl_l = w[max(0, center - 92):max(1, center - 56)]
        bl_r = w[min(len(w) - 1, center + 56):min(len(w), center + 92)]
        baseline = float(np.median(np.concatenate([bl_l, bl_r]))) if (len(bl_l) + len(bl_r)) else 0.0
        seg = np.abs(w[lo:hi] - baseline)
        pk_lo, pk_hi = max(0, c_off - 16), min(len(seg), c_off + 17)
        pk_rel = int(np.argmax(seg[pk_lo:pk_hi])) + pk_lo
        peak = float(seg[pk_rel])
        if peak <= 1e-6:
            continue
        thr = 0.15 * peak
        left = pk_rel
        while left > 0 and seg[left] >= thr:
            left -= 1
        right = pk_rel
        while right < len(seg) - 1 and seg[right] >= thr:
            right += 1
        # Extend across strong multiphasic Q-R-S deflections (>= 35% peak within +-47 ms)
        m_lo, m_hi = max(0, c_off - 17), min(len(seg), c_off + 18)
        above_35 = np.flatnonzero(seg[m_lo:m_hi] >= 0.35 * peak)
        if len(above_35) >= 2:
            l2 = int(above_35[0]) + m_lo
            r2 = int(above_35[-1]) + m_lo
            while l2 > 0 and seg[l2] >= thr:
                l2 -= 1
            while r2 < len(seg) - 1 and seg[r2] >= thr:
                r2 += 1
            left, right = min(left, l2), max(right, r2)
        dur_ms = (right - left) * step_ms
        if 45.0 <= dur_ms <= 220.0:
            widths.append(dur_ms)
    return float(np.median(widths)) if widths else 90.0


def _assess_signal_quality(
    sig_norm: np.ndarray,
    r_peaks: np.ndarray,
    beat_windows: np.ndarray | None = None,
) -> dict:
    """Lightweight SQI check (clipping, high-freq noise, flatline) to suppress artifact alerts."""
    n = len(sig_norm)
    if n < 360:
        return {"score": 1.0, "is_poor": False, "clip_frac": 0.0, "flat_frac": 0.0, "hf_ratio": 0.0, "reasons": []}
    s = np.asarray(sig_norm, dtype=np.float64)
    clip_frac = float(np.mean(np.abs(s) > 6.5))
    blk = 180
    n_blk = n // blk
    if n_blk >= 1:
        stds = np.std(s[:n_blk * blk].reshape(n_blk, blk), axis=1)
        flat_frac = float(np.mean(stds < 0.08))
    else:
        flat_frac = 0.0
    d2 = np.diff(s, n=2)
    sig_std = max(float(np.std(s)), 1e-6)
    hf_ratio = float(np.std(d2) / sig_std)
    art_beat_frac = 0.0
    if beat_windows is not None and len(beat_windows) > 0:
        bw = np.asarray(beat_windows, dtype=np.float64)
        bw_max = np.max(np.abs(bw), axis=1)
        bw_std = np.std(bw, axis=1)
        art_beat_frac = float(np.mean((bw_max > 7.5) | (bw_std < 0.08)))

    penalty = 0.0
    reasons = []
    if clip_frac > 0.03:
        penalty += min(0.55, clip_frac * 6.0)
        reasons.append(f"extreme spikes/clipping ({clip_frac * 100:.1f}%)")
    if flat_frac > 0.15:
        penalty += min(0.55, flat_frac * 1.5)
        reasons.append(f"flatline ({flat_frac * 100:.1f}%)")
    if hf_ratio > 0.65:
        penalty += min(0.55, (hf_ratio - 0.65) * 1.1)
        reasons.append(f"high-frequency noise (hf={hf_ratio:.2f})")
    if art_beat_frac > 0.20:
        penalty += min(0.35, art_beat_frac * 0.8)
        reasons.append(f"noisy beats ({art_beat_frac * 100:.0f}%)")

    score = max(0.0, min(1.0, 1.0 - penalty))
    return {
        "score": round(score, 3),
        "is_poor": score < 0.45,
        "clip_frac": round(clip_frac, 4),
        "flat_frac": round(flat_frac, 4),
        "hf_ratio": round(hf_ratio, 3),
        "art_beat_frac": round(art_beat_frac, 3),
        "reasons": reasons,
    }


def _detect_r_peaks_robust(filtered: np.ndarray) -> tuple[np.ndarray, str]:
    """Use 3-detector consensus (common.detect_peaks) to prevent false pause dropouts."""
    try:
        _, peaks, _ = common.detect_peaks(filtered)
        peaks = np.asarray(peaks, dtype=np.int64)
        if len(peaks) >= 2:
            return peaks, "3-detector consensus (khamis2016 + neurokit + pantompkins1985)"
    except Exception:
        pass
    peaks = np.asarray(detect_r_peaks(filtered, SAMPLING_RATE_HZ), dtype=np.int64)
    return peaks, "neurokit (fallback)"


def _validate_pause_gaps(
    sig_norm: np.ndarray | None,
    r_peaks: np.ndarray | None,
    rr_ms: np.ndarray,
    pause_ms: float = RR_PAUSE_MS,
) -> tuple[int, float, int, int]:
    """Separate true physiological pauses (>2.5 s) from missed-beat / artifact / flatline gaps.

    Returns: (verified_count, max_verified_s, artifact_skipped_count, borderline_2s_count).
    """
    if len(rr_ms) == 0:
        return 0, 0.0, 0, 0
    borderline = int(np.sum((rr_ms > RR_BORDERLINE_MS) & (rr_ms <= pause_ms)))
    cand_idx = np.flatnonzero(rr_ms > pause_ms)
    if len(cand_idx) == 0:
        return 0, 0.0, 0, borderline
    if sig_norm is None or r_peaks is None or len(r_peaks) != len(rr_ms) + 1:
        return int(len(cand_idx)), round(float(np.max(rr_ms[cand_idx])) / 1000.0, 2), 0, borderline

    abs_sig = np.abs(sig_norm)
    valid_r = r_peaks[(r_peaks >= 0) & (r_peaks < len(abs_sig))]
    med_r_amp = float(np.median(abs_sig[valid_r])) if len(valid_r) else 1.0
    med_r_amp = max(med_r_amp, 0.5)
    g_min, g_max = float(np.min(sig_norm)), float(np.max(sig_norm))
    rail_tol = max(1e-6, 1e-3 * (g_max - g_min))
    margin = int(0.18 * SAMPLING_RATE_HZ)  # skip QRS tail/onset around gap endpoints

    verified_rr: list[float] = []
    artifact_count = 0
    for k in cand_idx:
        a = int(r_peaks[k]) + margin
        b = int(r_peaks[k + 1]) - margin
        if b - a < int(0.5 * SAMPLING_RATE_HZ):
            verified_rr.append(float(rr_ms[k]))
            continue
        seg = sig_norm[a:b]
        aseg = abs_sig[a:b]
        dur_s = len(seg) / SAMPLING_RATE_HZ
        seg_std = float(np.std(seg))
        seg_ptp = float(np.ptp(seg))
        rail_frac = float(np.mean((seg <= g_min + rail_tol) | (seg >= g_max - rail_tol)))
        # High-rate zero crossings indicate noise/EMG/VF oscillation rather than quiet sinus pause
        zc_rate = float(np.sum(np.diff(np.signbit(seg - np.median(seg))))) / max(dur_s, 0.1)
        is_flatline = seg_std < 0.06 or seg_ptp < 0.22
        is_clipped = rail_frac > 0.20
        has_missed_qrs = float(np.max(aseg)) >= 0.45 * med_r_amp and float(np.percentile(aseg, 99)) >= 0.30 * med_r_amp
        is_noisy_vf = seg_std >= 0.40 * med_r_amp and zc_rate > 12.0
        if is_flatline or is_clipped or has_missed_qrs or is_noisy_vf:
            artifact_count += 1
        else:
            verified_rr.append(float(rr_ms[k]))

    max_ver_s = round(max(verified_rr) / 1000.0, 2) if verified_rr else 0.0
    return len(verified_rr), max_ver_s, artifact_count, borderline


def _detect_beat_patterns(
    per_beat: list[str],
    r_kept: np.ndarray,
    rr_ms: np.ndarray,
    sig_norm: np.ndarray | None = None,
    r_peaks_all: np.ndarray | None = None,
    beat_conf: list[float] | None = None,
    beat_windows: np.ndarray | None = None,
) -> dict:
    """Layer 3 burden-aware, noise-safe pattern rules on beat sequence + RR intervals.

    - 3+ consecutive V beats with rate >= 100 bpm (or >= 5 clean high-conf beats),
      excluding noisy/clipped/low-conf artifact runs -> Ventricular Tachycardia (VT)
    - Slow (< 100 bpm) 3-4 beat V runs -> slow_v_runs (consecutive PVCs / AIVR, not VT)
    - N-V-N-V alternating (4+ beats) OR 2 consecutive V beats -> Bigeminy / Couplet
      (isolated single couplet in a long record stays a secondary finding, not dominant)
    - Verified RR > 2.5 sec (excluding flatline/clipping/missed-QRS artifact gaps) -> Sinus Pause
    - 3+ consecutive S beats -> PAC Run / SVT Trigger
    """
    n = len(per_beat)
    vt_episodes = 0
    vt_artifact_suppressed = 0
    slow_v_runs = 0
    max_v_run = 0
    total_v_in_vt = 0
    vt_conf_sum = 0.0
    couplet_count = 0
    svt_episodes = 0
    max_s_run = 0
    c_v = sum(1 for b in per_beat if b == "V")
    v_burden_pct = 100.0 * c_v / max(n, 1)

    i = 0
    while i < n:
        lbl = per_beat[i]
        j = i + 1
        while j < n and per_beat[j] == lbl:
            j += 1
        run_len = j - i
        if lbl == "V":
            max_v_run = max(max_v_run, run_len)
            if run_len >= 3:
                if beat_conf is not None and len(beat_conf) >= j:
                    avg_conf = float(np.mean(beat_conf[i:j]))
                else:
                    avg_conf = 0.85
                if len(r_kept) >= j and run_len >= 2:
                    run_rr_s = np.diff(r_kept[i:j]) / float(SAMPLING_RATE_HZ)
                    run_rr_valid = run_rr_s[(run_rr_s >= 0.15) & (run_rr_s <= 3.0)]
                    run_hr = (60.0 / float(np.median(run_rr_valid))) if len(run_rr_valid) else 0.0
                else:
                    run_hr = 110.0
                run_noisy = False
                if beat_windows is not None and len(beat_windows) >= j:
                    rw = np.asarray(beat_windows[i:j], dtype=np.float64)
                    rw_std = np.std(rw, axis=1)
                    rw_max = np.max(np.abs(rw), axis=1)
                    d2 = np.diff(rw, n=2, axis=1)
                    hf = np.std(d2, axis=1) / np.maximum(rw_std, 1e-6)
                    if (
                        float(np.mean(rw_max > 7.5)) > 0.30
                        or float(np.mean(rw_std < 0.08)) > 0.30
                        or float(np.median(hf)) > 0.65
                    ):
                        run_noisy = True

                if run_noisy or avg_conf < 0.65:
                    vt_artifact_suppressed += 1
                elif run_hr >= 100.0 or (run_len >= 5 and avg_conf >= 0.78):
                    vt_episodes += 1
                    total_v_in_vt += run_len
                    vt_conf_sum += avg_conf
                else:
                    slow_v_runs += 1
            elif run_len == 2:
                couplet_count += 1
        elif lbl == "S":
            max_s_run = max(max_s_run, run_len)
            if run_len >= 3:
                svt_episodes += 1
        i = j

    # Bigeminy: alternating non-V supraventricular beat (N/L/R) and V: e.g. N-V-N-V (>= 4 beats)
    base_n = {"N", "L", "R"}
    bigeminy_episodes = 0
    max_bigeminy_beats = 0
    idx = 0
    while idx + 3 < n:
        if per_beat[idx] in base_n and per_beat[idx + 1] == "V":
            end = idx + 2
            while end + 1 < n and per_beat[end] in base_n and per_beat[end + 1] == "V":
                end += 2
            alt_len = end - idx
            if alt_len >= 4:
                bigeminy_episodes += 1
                max_bigeminy_beats = max(max_bigeminy_beats, alt_len)
                idx = end
                continue
        idx += 1

    # Gap-validated Sinus Pause / Arrest: RR > 2.5 s excluding flatline/clipped/missed-QRS gaps
    ver_pauses, max_ver_s, artifact_gaps, borderline_2s = _validate_pause_gaps(
        sig_norm, r_peaks_all, rr_ms, pause_ms=RR_PAUSE_MS
    )
    max_rr_s = round(float(np.max(rr_ms)) / 1000.0, 2) if len(rr_ms) else 0.0

    if vt_episodes == 0:
        if slow_v_runs > 0:
            vt_score = 32.0
            vt_severity = "slow_v_run"
        else:
            vt_score = 18.0 if couplet_count > 0 else 1.0
            vt_severity = "none"
    elif vt_episodes == 1 and max_v_run <= 4 and n >= 200:
        mean_vt_conf = vt_conf_sum / vt_episodes
        vt_score = round(min(62.0, 48.0 + mean_vt_conf * 14.0), 1)
        vt_severity = "isolated_nsvt"
    else:
        mean_vt_conf = vt_conf_sum / vt_episodes
        raw_vt = min(97.0, 68.0 + vt_episodes * 5.0 + max_v_run * 2.2)
        if mean_vt_conf < 0.78:
            raw_vt *= max(0.75, mean_vt_conf / 0.78)
        vt_score = round(raw_vt, 1)
        vt_severity = "recurrent_or_sustained"

    if bigeminy_episodes == 0 and couplet_count == 0 and slow_v_runs == 0:
        big_score = 1.0
        big_burden = "none"
    elif bigeminy_episodes == 0 and couplet_count == 1 and slow_v_runs == 0 and v_burden_pct < 2.0 and n >= 100:
        big_score = 36.0
        big_burden = "isolated_couplet"
    elif bigeminy_episodes >= 2 or max_bigeminy_beats >= 8 or couplet_count >= 3 or slow_v_runs >= 2 or v_burden_pct >= 5.0:
        big_score = min(94.0, 56.0 + bigeminy_episodes * 7.0 + couplet_count * 4.0 + slow_v_runs * 6.0 + v_burden_pct * 0.8)
        big_burden = "frequent"
    else:
        big_score = min(60.0, 42.0 + bigeminy_episodes * 8.0 + couplet_count * 5.0 + slow_v_runs * 8.0 + v_burden_pct * 0.6)
        big_burden = "occasional"

    # Verified pause scoring
    pause_score = (
        min(96.0, 58.0 + ver_pauses * 10.0 + min(20.0, max(0.0, (max_ver_s - 2.5) * 6.0)))
        if ver_pauses > 0
        else (18.0 if borderline_2s > 0 else 1.0)
    )

    pause_parts = []
    if ver_pauses > 0:
        pause_parts.append(f"{ver_pauses} verified pause(s) > 2.5 s (longest {max_ver_s:.2f} s)")
    else:
        pause_parts.append(f"No verified pause > 2.5 s (max RR {max_rr_s:.2f} s)")
    if artifact_gaps > 0:
        pause_parts.append(f"{artifact_gaps} gap(s) ignored as artifact/missed-beat")
    if borderline_2s > 0:
        pause_parts.append(f"{borderline_2s} borderline 2.0–2.5 s")

    vt_detail_parts = []
    if vt_episodes > 0:
        vt_detail_parts.append(f"{vt_episodes} episode(s), max {max_v_run} consecutive V beats")
        if vt_severity == "isolated_nsvt":
            vt_detail_parts.append("(isolated NSVT)")
    else:
        vt_detail_parts.append("No verified VT run (>=100 bpm or >=5 clean V beats)")
    if slow_v_runs > 0:
        vt_detail_parts.append(f"{slow_v_runs} slow (<100 bpm) V run(s) reclassified as PVC/AIVR")
    if vt_artifact_suppressed > 0:
        vt_detail_parts.append(f"{vt_artifact_suppressed} noisy/low-conf V run(s) suppressed")

    return {
        "vt": {
            "detected": vt_episodes > 0,
            "severity": vt_severity,
            "episodes": vt_episodes,
            "slow_v_runs": slow_v_runs,
            "artifact_suppressed": vt_artifact_suppressed,
            "max_run": max_v_run,
            "v_beats_in_vt": total_v_in_vt,
            "score": round(float(vt_score), 1),
            "rule": "3+ consecutive V beats, rate >= 100 bpm (or >= 5 clean high-conf), SQI & conf gated",
            "detail": "; ".join(vt_detail_parts),
        },
        "bigeminy_couplet": {
            "detected": bigeminy_episodes > 0 or couplet_count > 0 or slow_v_runs > 0,
            "burden": big_burden,
            "bigeminy_episodes": bigeminy_episodes,
            "max_bigeminy_beats": max_bigeminy_beats,
            "couplet_count": couplet_count,
            "slow_v_runs": slow_v_runs,
            "v_burden_pct": round(v_burden_pct, 1),
            "score": round(float(big_score), 1),
            "rule": "N-V-N-V alternating, V-V couplets, or slow (<100 bpm) V runs",
            "detail": (
                ", ".join(
                    p for p in (
                        f"{bigeminy_episodes} bigeminy episode(s)" if bigeminy_episodes else "",
                        f"{couplet_count} V couplet(s)" if couplet_count else "",
                        f"{slow_v_runs} slow V run(s)" if slow_v_runs else "",
                    ) if p
                ) + (f" · PVC {v_burden_pct:.1f}%" if big_burden != "none" else "")
                or "No bigeminy or V couplet pattern"
            ),
        },
        "sinus_pause": {
            "detected": ver_pauses > 0,
            "count": ver_pauses,
            "artifact_gaps_skipped": artifact_gaps,
            "borderline_2s_count": borderline_2s,
            "max_rr_s": max_ver_s if ver_pauses > 0 else max_rr_s,
            "score": round(float(pause_score), 1),
            "rule": "Verified RR > 2.5 s (artifact/missed-beat filtered)",
            "detail": "; ".join(pause_parts),
        },
        "svt_run": {
            "detected": svt_episodes > 0,
            "episodes": svt_episodes,
            "max_run": max_s_run,
            "detail": (f"{svt_episodes} atrial run(s), max {max_s_run} consecutive S beats"
                       if svt_episodes > 0 else "No 3+ consecutive S run"),
        },
    }


def _evaluate_rhythm_layer(
    rhythm_out: dict | None,
    rhythm_meta: dict | None,
    counts: dict[str, int],
    n_beats: int,
    hr_mean: float,
    rr_sd_ms: float,
    rmssd_ms: float,
    mean_conf: float,
    patterns: dict,
) -> dict:
    """Layer 2: 4-class Rhythm AI (global mean + sliding-window episodes) + Rate Engine."""
    brady_score = min(97.0, 75.0 + (60.0 - hr_mean) * 1.1) if hr_mean < 60.0 else max(1.0, 20.0 - (hr_mean - 60.0) * 0.5)
    tachy_score = min(97.0, 75.0 + (hr_mean - 100.0) * 0.9) if hr_mean > 100.0 else max(1.0, 20.0 - (100.0 - hr_mean) * 0.5)
    rate_status = "Bradycardia (<60 BPM)" if hr_mean < 60.0 else ("Tachycardia (>100 BPM)" if hr_mean > 100.0 else "Normal Rate (60–100 BPM)")
    rate_scores = {"BRADY": round(brady_score, 1), "TACHY": round(tachy_score, 1)}

    if rhythm_out is not None and rhythm_meta is not None:
        raw_probs = rhythm_out["mean_probs"]
        probs = {r: float(raw_probs.get(r, 0.0)) for r in RHYTHM_CLASSES}
        # Collapse legacy 6-class BRADY/TACHY outputs cleanly into Sinus Rhythm (SR)
        probs["SR"] += float(raw_probs.get("BRADY", 0.0)) + float(raw_probs.get("TACHY", 0.0))

        # Sliding-window paroxysmal episode promotion so brief AFib/AFL/SVT runs are not washed out
        # Require >= 20% dominated windows with >= 70% peak confidence to avoid boosting noisy sinus segments
        ep_stats = rhythm_out.get("episode_stats") or {}
        effective = dict(probs)
        paroxysmal: dict[str, bool] = {}
        for code in ("AFIB", "AFL", "OTHER"):
            es = ep_stats.get(code) or {}
            win_pct = float(es.get("window_pct") or 0.0)
            peak_p = float(es.get("peak_prob") or 0.0)
            if win_pct >= 20.0 and peak_p >= 70.0:
                boosted = min(92.0, 48.0 + win_pct * 0.75 + (peak_p - 70.0) * 0.35)
                if boosted > effective[code]:
                    effective[code] = boosted
                    paroxysmal[code] = True
                else:
                    paroxysmal[code] = False
            else:
                paroxysmal[code] = False

        top_code = max(RHYTHM_CLASSES, key=lambda k: effective[k])
        return {
            "source": "ai_model",
            "model_available": True,
            "model_name": rhythm_meta["name"],
            "model_uid": rhythm_meta["uid"],
            "quantized": rhythm_meta["quantized"],
            "ms_per_beat": rhythm_out["ms_per_beat"],
            "primary_code": top_code,
            "primary_name": RHYTHM_LABELS[top_code],
            "rate_status": rate_status,
            "rate_scores": rate_scores,
            "scores": {r: round(effective[r], 1) for r in RHYTHM_CLASSES},
            "mean_probs": {r: round(probs[r], 1) for r in RHYTHM_CLASSES},
            "episodes": ep_stats,
            "paroxysmal": paroxysmal,
        }

    pct_n = 100.0 * (counts.get("N", 0) + counts.get("L", 0) + counts.get("R", 0)) / max(n_beats, 1)
    pct_s = 100.0 * counts.get("S", 0) / max(n_beats, 1)
    pct_v = 100.0 * counts.get("V", 0) / max(n_beats, 1)

    afib_score = 0.0
    if rr_sd_ms > 90 and rmssd_ms > 70 and pct_v < 25:
        afib_score = min(96.0, 45.0 + (rr_sd_ms - 80.0) * 0.4 + (rmssd_ms - 60.0) * 0.25)
    elif rr_sd_ms > 55:
        afib_score = min(45.0, (rr_sd_ms - 45.0) * 0.8)

    afl_score = min(88.0, 35.0 + (hr_mean - 115.0) * 0.8) if (125.0 <= hr_mean <= 170.0 and rr_sd_ms < 25.0 and pct_n > 65.0) else 2.0

    svt_run = patterns.get("svt_run", {})
    svt_other_score = (
        min(93.0, 62.0 + svt_run.get("episodes", 0) * 8.0 + (hr_mean > 100.0) * 12.0)
        if svt_run.get("detected")
        else min(68.0, 22.0 + pct_s * 1.4) if (hr_mean > 110.0 and pct_s >= 10.0) else 2.0
    )

    ab_max = max(afib_score, afl_score, svt_other_score)
    sr_score = max(4.0, min(98.5, pct_n * 0.98))
    if ab_max >= 55.0:
        sr_score = min(sr_score, max(5.0, 100.0 - ab_max * 0.8))
    elif pct_s < 5.0 and pct_v < 5.0 and rr_sd_ms < 85.0:
        sr_score = max(sr_score, min(98.0, mean_conf))

    scores = {
        "SR": round(sr_score, 1),
        "AFIB": round(afib_score, 1),
        "AFL": round(afl_score, 1),
        "OTHER": round(svt_other_score, 1),
    }
    top_code = max(RHYTHM_CLASSES, key=lambda k: scores[k])
    return {
        "source": "rr_screening",
        "model_available": False,
        "model_name": None,
        "model_uid": None,
        "quantized": None,
        "ms_per_beat": None,
        "primary_code": top_code,
        "primary_name": RHYTHM_LABELS[top_code],
        "rate_status": rate_status,
        "rate_scores": rate_scores,
        "scores": scores,
    }


def _score_categories(
    counts: dict[str, int],
    n_beats: int,
    hr_mean: float,
    rr_sd_ms: float,
    rmssd_ms: float,
    qrs_ms: float,
    mean_conf: float,
    supported_classes: list[str] | tuple[str, ...] = CLASSES_3,
    patterns: dict | None = None,
    rhythm_layer: dict | None = None,
    fusion_afib: dict | None = None,
    rr_biomarkers: dict | None = None,
    sqi_info: dict | None = None,
) -> tuple[dict, list[dict], str]:
    """Combine all 3 layers (Beat Model, Rhythm Layer, Pattern Rules) into category scores."""
    patterns = patterns or _detect_beat_patterns(["N"] * n_beats, np.arange(n_beats), np.array([], dtype=np.float64))
    rhythm_layer = rhythm_layer or _evaluate_rhythm_layer(
        None, None, counts, n_beats, hr_mean, rr_sd_ms, rmssd_ms, mean_conf, patterns
    )
    has_7 = set(supported_classes) >= {"L", "R", "F", "Q"}
    has_fq = set(supported_classes) >= {"F", "Q"}

    c_n = counts.get("N", 0)
    c_l = counts.get("L", 0)
    c_r = counts.get("R", 0)
    c_s = counts.get("S", 0)
    c_v = counts.get("V", 0)
    c_f = counts.get("F", 0)
    c_q = counts.get("Q", 0)

    pct_n = 100.0 * c_n / max(n_beats, 1)
    pct_l = 100.0 * c_l / max(n_beats, 1)
    pct_r = 100.0 * c_r / max(n_beats, 1)
    pct_s = 100.0 * c_s / max(n_beats, 1)
    pct_v = 100.0 * c_v / max(n_beats, 1)
    pct_f = 100.0 * c_f / max(n_beats, 1)
    pct_q = 100.0 * c_q / max(n_beats, 1)

    # Clinical ectopy burden scoring: >= 2% with >= 5 beats surfaces cleanly as detected
    # (prevents hiding real PAC/PVC burdens like svdb/829's 63/80 PACs = 3.2% below 45.0).
    if c_s >= 5 and pct_s >= 2.0:
        pac_score = min(96.0, max(48.0, 42.0 + pct_s * 2.0))
    elif c_s > 0:
        pac_score = min(41.0, pct_s * 2.2 + (22.0 if c_s >= 2 else 0.0))
    else:
        pac_score = 1.5
    if c_v >= 5 and pct_v >= 2.0:
        pvc_score = min(96.0, max(48.0, 42.0 + pct_v * 2.0))
    elif c_v > 0:
        pvc_score = min(41.0, pct_v * 2.2 + (24.0 if c_v >= 2 else 0.0))
    else:
        pvc_score = 1.5
    # Beat7 LBBB (L) and RBBB (R) alerts are SUPPRESSED until retrained & validated on master_beat7_diverse.npz
    # (current MIT-BIH-heavy beat7 measured L Sens=0.000, R Sens=0.001 on diverse cohort; Guide 30/32)
    enable_experimental_bbb = False
    lbbb_score = (
        (min(96.0, pct_l * 2.2 + (22.0 if c_l >= 2 else 0.0)) if c_l > 0 else 1.0)
        if (has_7 and enable_experimental_bbb) else 0.0
    )
    rbbb_score = (
        (min(96.0, pct_r * 2.2 + (22.0 if c_r >= 2 else 0.0)) if c_r > 0 else 1.0)
        if (has_7 and enable_experimental_bbb) else 0.0
    )
    fusion_score = (min(94.0, pct_f * 2.5 + (20.0 if c_f >= 2 else 0.0)) if c_f > 0 else 1.0) if has_fq else 0.0
    paced_score = (min(95.0, pct_q * 2.2 + (22.0 if c_q >= 2 else 0.0)) if c_q > 0 else 1.0) if has_fq else 0.0

    r_scores = rhythm_layer["scores"]
    rate_scores = rhythm_layer.get("rate_scores") or {}
    afib_score = r_scores["AFIB"]
    afl_score = r_scores["AFL"]
    # Wire 12-feature CNN+RR+P-wave AFib fusion into the headline selector
    if fusion_afib and rhythm_layer.get("source") == "ai_model":
        f_prob = float(fusion_afib.get("prob_pct", 0.0))
        rr_cv = float((rr_biomarkers or {}).get("rr_cv", 0.0))
        pnn50 = float((rr_biomarkers or {}).get("pnn50_pct", 0.0))
        if fusion_afib.get("flag") and (rr_cv >= 0.08 or pnn50 >= 20.0):
            afib_score = max(afib_score, round(f_prob, 1))
        elif f_prob < 25.0 and rr_cv < 0.06:
            afib_score = min(afib_score, 35.0)
    brady_score = rate_scores.get("BRADY", 97.0 if hr_mean < 60.0 else 5.0)
    tachy_score = rate_scores.get("TACHY", 97.0 if hr_mean > 100.0 else 5.0)
    svt_other_score = r_scores["OTHER"]

    vt_score = patterns["vt"]["score"]
    big_score = patterns["bigeminy_couplet"]["score"]
    pause_score = patterns["sinus_pause"]["score"]
    # Single-lead QRS duration heuristic: keep as secondary conduction note (capped at 52.0)
    # so it never hijacks Normal Sinus Rhythm, AFIB, VT, PAC, or PVC headlines.
    bbb_score = (
        min(52.0, 46.0 + (qrs_ms - 130.0) * 0.25)
        if (qrs_ms >= 130.0 and pct_v < 30.0)
        else max(1.0, (qrs_ms - 100.0) * 0.35)
    )
    # Suppress extreme false-positive malignant alerts when recording SQI is severely poor
    if sqi_info and sqi_info.get("is_poor"):
        vt_score = min(vt_score, 42.0)
        afib_score = min(afib_score, 42.0)
        afl_score = min(afl_score, 42.0)

    abnormal_max = max(
        pac_score, pvc_score, lbbb_score, rbbb_score, fusion_score, paced_score,
        afib_score, afl_score, brady_score, tachy_score, svt_other_score,
        vt_score, big_score, pause_score, bbb_score,
    )
    nsr_base = max(pct_n, r_scores.get("SR", pct_n) if rhythm_layer["source"] == "ai_model" else pct_n)
    nsr_score = max(3.0, min(98.5, nsr_base * 0.98))
    if abnormal_max >= 55.0:
        nsr_score = min(nsr_score, max(5.0, 100.0 - abnormal_max * 0.8))
    elif 60.0 <= hr_mean <= 100.0 and pct_s < 5.0 and pct_v < 5.0 and rr_sd_ms < 85.0:
        nsr_score = max(nsr_score, min(98.0, mean_conf))

    raw_scores = {
        "nsr": nsr_score,
        "lbbb": lbbb_score,
        "rbbb": rbbb_score,
        "pac": pac_score,
        "pvc": pvc_score,
        "fusion": fusion_score,
        "paced": paced_score,
        "afib": afib_score,
        "afl": afl_score,
        "brady": brady_score,
        "tachy": tachy_score,
        "svt_other": svt_other_score,
        "vt": vt_score,
        "bigeminy_couplet": big_score,
        "sinus_pause": pause_score,
        "bbb": bbb_score,
    }

    def _status(cid: str) -> str:
        if cid in ("lbbb", "rbbb") and not has_7:
            return "needs_7class"
        if cid in ("fusion", "paced") and not has_fq:
            return "needs_7class"
        if cid == "vt":
            return "detected" if patterns["vt"]["detected"] else "clear"
        if cid == "bigeminy_couplet":
            return "detected" if patterns["bigeminy_couplet"]["detected"] else "clear"
        if cid == "sinus_pause":
            return "detected" if patterns["sinus_pause"]["detected"] else "clear"
        return "detected" if raw_scores[cid] >= 45.0 else "clear"

    risk_list = sorted(
        [
            {
                "id": c["id"],
                "name": c["name"],
                "level": c["level"],
                "layer": (
                    "Rhythm AI" if (c["layer"] == "Rhythm Layer" and rhythm_layer["source"] == "ai_model")
                    else ("RR Screening" if c["layer"] == "Rhythm Layer" else c["layer"])
                ),
                "status": _status(c["id"]),
                "score": round(float(raw_scores[c["id"]]), 1),
            }
            for c in CATEGORIES
        ],
        key=lambda x: (-x["score"], x["status"] == "needs_7class"),
    )
    top = risk_list[0]
    cat_id = top["id"]

    if cat_id == "vt":
        note = f"Pattern Rule alert — {patterns['vt']['detail']} (PVC {c_v}/{n_beats}, mean HR {hr_mean:.0f} BPM)."
    elif cat_id == "sinus_pause":
        note = f"Pattern Rule alert — {patterns['sinus_pause']['detail']} across {n_beats} beats."
    elif cat_id == "bigeminy_couplet":
        note = f"Pattern Rule alert — {patterns['bigeminy_couplet']['detail']} (PVC {c_v}/{n_beats}, mean HR {hr_mean:.0f} BPM)."
    elif cat_id == "nsr":
        note = (
            f"Classified {c_n} of {n_beats} beats ({pct_n:.1f}%) as normal sinus (N) "
            f"with regular RR intervals (mean HR {hr_mean:.0f} BPM, SDNN {rr_sd_ms:.0f} ms)."
        )
    elif cat_id == "pac":
        note = (
            f"Detected {c_s} supraventricular/PAC beats ({pct_s:.1f}%) among {n_beats} beats "
            f"with {c_n} normal and {c_v} ventricular beats (mean HR {hr_mean:.0f} BPM)."
        )
    elif cat_id == "pvc":
        note = (
            f"Detected {c_v} ventricular/PVC beats ({pct_v:.1f}%) among {n_beats} beats "
            f"(mean HR {hr_mean:.0f} BPM, SDNN {rr_sd_ms:.0f} ms)."
        )
    elif cat_id in ("lbbb", "rbbb"):
        lbl = "LBBB" if cat_id == "lbbb" else "RBBB"
        cnt = c_l if cat_id == "lbbb" else c_r
        note = f"Beat Model detected {cnt} {lbl} beats ({(100.0 * cnt / max(n_beats, 1)):.1f}%) among {n_beats} beats at {hr_mean:.0f} BPM."
    elif cat_id in ("fusion", "paced"):
        lbl = "Fusion (F)" if cat_id == "fusion" else "Paced/Unknown (Q)"
        cnt = c_f if cat_id == "fusion" else c_q
        note = f"Beat Model detected {cnt} {lbl} beats ({(100.0 * cnt / max(n_beats, 1)):.1f}%) among {n_beats} beats."
    elif cat_id == "afib":
        af_ep = (rhythm_layer.get("episodes") or {}).get("AFIB") or {}
        ep_note = (
            f" ({af_ep['window_pct']:.0f}% of 20-beat windows, peak {af_ep['peak_prob']:.0f}%)"
            if af_ep.get("window_pct", 0) >= 10 else ""
        )
        note = (
            f"Atrial fibrillation detected{ep_note} — SDNN {rr_sd_ms:.0f} ms, RMSSD {rmssd_ms:.0f} ms "
            f"across {n_beats} beats."
        )
    elif cat_id == "brady":
        note = (
            f"Mean resting heart rate is {hr_mean:.0f} BPM (below 60 BPM bradycardia threshold); "
            f"beat distribution: N {pct_n:.1f}%, S {pct_s:.1f}%, V {pct_v:.1f}%."
        )
    elif cat_id == "tachy":
        note = (
            f"Mean heart rate is {hr_mean:.0f} BPM (above 100 BPM tachycardia threshold); "
            f"beat distribution: N {pct_n:.1f}%, S {pct_s:.1f}%, V {pct_v:.1f}%."
        )
    elif cat_id == "bbb":
        note = (
            f"Estimated QRS width is widened (~{qrs_ms:.0f} ms >= 120 ms) across {n_beats} beats "
            f"at {hr_mean:.0f} BPM — suggestive of conduction delay / bundle branch block."
        )
    else:
        note = (
            f"Primary rhythm assessment: {top['name']} (HR {hr_mean:.0f} BPM, SDNN {rr_sd_ms:.0f} ms) "
            f"across {n_beats} beats."
        )

    return top, risk_list, note


def analyze_uploaded_ecg(
    files: list[tuple[str, bytes]],
    primary_uid: str | None = None,
    fs_override: float | None = None,
    stage: str = DEFAULT_STAGE,
    patient_age: float | None = None,
    compare_all: bool = False,
) -> dict:
    """Full end-to-end real ECG analysis using the trained models on disk.

    Uses `float32` (`stage='before'`) by default on CPU/web servers to avoid
    INT8 PTQ accuracy collapse on sequence/rhythm models, while keeping `int8`
    (`stage='after'`) available for ESP32-S3 parity checks.
    """
    stage = "after" if stage == "after" else "before"
    models = _discover_runnable_models(stage=stage)
    if not models:
        raise RuntimeError(
            "No trained TFLite models found in models/trained_models/ or models/optimized_models/."
        )

    loaded = load_uploaded_ecg(files, fs_override=fs_override)
    raw_sig = np.asarray(loaded["signal"], dtype=np.float64)
    src_fs = float(loaded["fs"])
    if len(raw_sig) < int(src_fs * 1.5):
        raise ValueError("Recording is too short (< 1.5 seconds) for beat classification.")
    if not np.all(np.isfinite(raw_sig)):
        raw_sig = np.nan_to_num(raw_sig, nan=float(np.nanmedian(raw_sig)), posinf=0.0, neginf=0.0)
    if float(np.ptp(raw_sig)) < 1e-6:
        raise ValueError("Recording appears flat (zero signal amplitude) — check electrode contact or file data.")

    sig_360, _ = common.to_model_rate(raw_sig, src_fs)
    filtered = bandpass(sig_360, SAMPLING_RATE_HZ)
    if float(np.std(filtered)) < 1e-6:
        raise ValueError("Filtered signal has near-zero variance — check ECG lead signal quality.")
    norm = common.zscore(filtered)
    r_peaks, peak_method = _detect_r_peaks_robust(filtered)
    if len(r_peaks) < 2:
        raise ValueError(
            "Fewer than 2 R peaks detected — check ECG signal quality, units, or sampling rate."
        )

    X, r_kept, _ = common.cut_beats(norm, r_peaks)
    if len(X) < 1:
        raise ValueError("No complete 1.0 s beat windows inside recording bounds.")

    RR = rr_feature_matrix(r_kept, np.array(["upload"] * len(r_kept)))

    # Pick primary model (explicit -> deployed -> highest stage-independent F1)
    primary = None
    if primary_uid:
        for m in models:
            if m["uid"] == primary_uid:
                primary = m
                break
    if primary is None:
        primary = models[0]

    model_results: list[dict] = []
    primary_out = None
    primary_before_out = None
    primary_after_out = None
    for m in models:
        is_primary = m["uid"] == primary["uid"]
        run_both = compare_all or is_primary
        before_res = None
        after_res = None
        if run_both or stage == "before":
            before_res = (
                _run_tflite_on_beats({**m, "path": m["float32_path"], "quantized": False}, X, RR)
                if m.get("float32_path") else None
            )
        if run_both or stage == "after":
            after_res = (
                _run_tflite_on_beats({**m, "path": m["int8_path"], "quantized": True}, X, RR)
                if m.get("int8_path") else None
            )
        # Ensure we always have a result if the requested stage file isn't present on disk
        if before_res is None and after_res is None:
            fallback_p = m.get("float32_path") or m.get("int8_path")
            if fallback_p is None:
                continue
            is_q = fallback_p.name == "int8.tflite"
            fb = _run_tflite_on_beats({**m, "path": fallback_p, "quantized": is_q}, X, RR)
            if is_q:
                after_res = fb
            else:
                before_res = fb

        res = (before_res or after_res) if stage == "before" else (after_res or before_res)
        res["before_out"] = before_res
        res["after_out"] = after_res
        res["model_meta"] = m
        model_results.append(res)
        if is_primary:
            primary_out = res
            primary_before_out = before_res
            primary_after_out = after_res

    assert primary_out is not None
    before_out = primary_before_out
    after_out = primary_after_out

    n_beats = len(X)
    # Build preview strip (first PREVIEW_MAX_SEC seconds at PREVIEW_FS Hz)
    total_sec = len(norm) / SAMPLING_RATE_HZ
    preview_sec = min(total_sec, float(PREVIEW_MAX_SEC))
    n_360_preview = min(len(norm), int(round(preview_sec * SAMPLING_RATE_HZ)))
    preview_samples = int(round(preview_sec * PREVIEW_FS))
    sig_preview = sps.resample(norm[:n_360_preview], max(preview_samples, 2)).astype(np.float32)

    beat_markers = []
    for r_idx, cls, conf in zip(r_kept, primary_out["per_beat"], primary_out["beat_conf"]):
        t_s = float(r_idx) / SAMPLING_RATE_HZ
        if t_s <= preview_sec:
            beat_markers.append({"t": round(t_s, 4), "cls": cls, "conf": conf})

    # Real heart-rate and RR statistics over all detected R peaks
    rr_ms = np.diff(r_peaks) * (1000.0 / SAMPLING_RATE_HZ)
    rr_valid = rr_ms[(rr_ms >= 240.0) & (rr_ms <= 2500.0)]
    if len(rr_valid) == 0:
        rr_valid = rr_ms
    rr_mean = float(np.mean(rr_valid))
    rr_sd = float(np.std(rr_valid))
    rmssd = float(np.sqrt(np.mean(np.diff(rr_valid) ** 2))) if len(rr_valid) >= 2 else 0.0
    hrs = 60000.0 / np.maximum(rr_valid, 200.0)
    hr_mean = 60000.0 / max(rr_mean, 200.0)
    qrs_ms = _estimate_qrs_ms(X)
    rr_biomarkers = _compute_rr_biomarkers(rr_valid)
    sqi_info = _assess_signal_quality(norm, r_peaks, beat_windows=X)

    # Self-baseline morphological personalization check (P081_2022 / ArrythML_2026)
    from src.evaluation.personalize import build_patient_template, score_against_template
    n_mask = np.array([
        (c == "N" and cf >= 0.85)
        for c, cf in zip(primary_out["per_beat"], primary_out["beat_conf"])
    ], dtype=bool)
    p_tpl = build_patient_template(X, n_mask)
    personalization = score_against_template(X, p_tpl)

    # Fast 1D occlusion XAI explanation on the most informative beat (ArrhythmiaVision / QRSAN)
    xai_result = _compute_beat_xai(
        {**primary, "path": primary.get("float32_path") or primary.get("int8_path")},
        X, RR, primary_out["per_beat"], primary_out["beat_conf"], r_kept,
    )

    rhythm_models = _discover_rhythm_models(stage=stage)
    rhythm_meta = rhythm_models[0] if rhythm_models else None
    rhythm_out = _run_tflite_on_beats(rhythm_meta, X, RR) if rhythm_meta else None

    def score_for(out_dict: dict):
        pat = _detect_beat_patterns(
            out_dict["per_beat"], r_kept, rr_ms,
            sig_norm=norm, r_peaks_all=r_peaks,
            beat_conf=out_dict.get("beat_conf"),
            beat_windows=X,
        )
        rhy = _evaluate_rhythm_layer(
            rhythm_out, rhythm_meta, out_dict["counts"], n_beats,
            hr_mean, rr_sd, rmssd, out_dict["mean_conf"], pat,
        )
        fus_af = _compute_fusion_afib(rhy, rr_biomarkers, beat_windows=X)
        sup = out_dict.get("supported_classes") or list(CLASSES_3)
        top, rlist, note = _score_categories(
            out_dict["counts"], n_beats, hr_mean, rr_sd, rmssd, qrs_ms,
            out_dict["mean_conf"], supported_classes=sup, patterns=pat,
            rhythm_layer=rhy, fusion_afib=fus_af, rr_biomarkers=rr_biomarkers,
            sqi_info=sqi_info,
        )
        return top, rlist, note, pat, rhy, sup, fus_af

    counts = primary_out["counts"]
    finding, risk_list, interp_text, primary_patterns, primary_rhythm, supported_classes, primary_fusion_afib = score_for(primary_out)

    # Multi-label secondary findings (other detected abnormal categories with score >= 30)
    secondary_findings = [
        {
            "id": r["id"],
            "name": r["name"],
            "level": r["level"],
            "layer": r["layer"],
            "score": r["score"],
        }
        for r in risk_list[1:]
        if r["status"] == "detected" and r["id"] != "nsr" and r["score"] >= 30.0
    ][:5]
    if secondary_findings:
        sec_str = ", ".join(f"{s['name']} ({s['score']:.0f}%)" for s in secondary_findings)
        interp_text = f"{interp_text} Also detected: {sec_str}."

    stage_compare = {}
    if before_out:
        b_find, _, _, b_pat, _, b_sup, _ = score_for(before_out)
        stage_compare["before"] = {
            "label": "Unoptimized (float32)",
            "finding_name": b_find["name"],
            "counts": before_out["counts"],
            "supported_classes": b_sup,
            "patterns": b_pat,
            "mean_conf": before_out["mean_conf"],
            "ms_per_beat": before_out["ms_per_beat"],
            "size_kb": round(primary["float32_path"].stat().st_size / 1024.0, 1) if primary.get("float32_path") else None,
        }
    if after_out:
        a_find, _, _, a_pat, _, a_sup, _ = score_for(after_out)
        stage_compare["after"] = {
            "label": "Optimized (INT8)",
            "finding_name": a_find["name"],
            "counts": after_out["counts"],
            "supported_classes": a_sup,
            "patterns": a_pat,
            "mean_conf": after_out["mean_conf"],
            "ms_per_beat": after_out["ms_per_beat"],
            "size_kb": round(primary["int8_path"].stat().st_size / 1024.0, 1) if primary.get("int8_path") else None,
        }
    if before_out and after_out and len(before_out["per_beat"]) == len(after_out["per_beat"]):
        agree = sum(a == b for a, b in zip(before_out["per_beat"], after_out["per_beat"]))
        stage_compare["agreement_pct"] = round(100.0 * agree / len(before_out["per_beat"]), 1)

    per_model_verdicts = []
    for mr in model_results:
        c = mr["counts"]
        meta_m = mr["model_meta"]
        m_find, _, _, m_pat, _, m_sup, _ = score_for(mr)
        b_o = mr.get("before_out")
        a_o = mr.get("after_out")
        b_find = score_for(b_o)[0] if b_o else None
        a_find = score_for(a_o)[0] if a_o else None
        agree_pct = None
        if b_o and a_o and len(b_o["per_beat"]) == len(a_o["per_beat"]):
            agree_pct = round(100.0 * sum(x == y for x, y in zip(b_o["per_beat"], a_o["per_beat"])) / len(b_o["per_beat"]), 1)
        f32_kb = round(meta_m["float32_path"].stat().st_size / 1024.0, 1) if meta_m.get("float32_path") else None
        i8_kb = round(meta_m["int8_path"].stat().st_size / 1024.0, 1) if meta_m.get("int8_path") else None
        summary_counts = " ".join(f"{cls}:{c.get(cls, 0)}" for cls in m_sup)
        per_model_verdicts.append({
            "uid": mr["uid"],
            "key": mr["key"],
            "tag": mr["tag"],
            "name": mr["name"],
            "is_deployed": bool(meta_m.get("is_deployed")),
            "supported_classes": m_sup,
            "finding_name": m_find["name"],
            "counts": c,
            "patterns": m_pat,
            "mean_conf": mr["mean_conf"],
            "ms_per_beat": mr["ms_per_beat"],
            "total_ms": mr["total_ms"],
            "before": {
                "finding_name": b_find["name"],
                "counts": b_o["counts"],
                "supported_classes": b_o.get("supported_classes") or m_sup,
                "mean_conf": b_o["mean_conf"],
                "ms_per_beat": b_o["ms_per_beat"],
                "size_kb": f32_kb,
            } if b_o else None,
            "after": {
                "finding_name": a_find["name"],
                "counts": a_o["counts"],
                "supported_classes": a_o.get("supported_classes") or m_sup,
                "mean_conf": a_o["mean_conf"],
                "ms_per_beat": a_o["ms_per_beat"],
                "size_kb": i8_kb,
            } if a_o else None,
            "agreement_pct": agree_pct,
            "verdict": f"{m_find['name']} · {summary_counts} ({mr['mean_conf']:.1f}%)",
        })

    same_finding = sum(1 for mv in per_model_verdicts if mv["finding_name"] == finding["name"])
    consensus = {"agree": same_finding, "total": len(per_model_verdicts), "finding": finding["name"]}

    warnings: list[str] = []
    if total_sec < 10.0:
        warnings.append(
            f"Short clip ({total_sec:.1f} s < 10 s): single-beat classification works, "
            "but multi-beat Rhythm (AFib/AFL/Brady/Tachy) confidence is limited."
        )
    r_min, r_max = float(np.min(raw_sig)), float(np.max(raw_sig))
    tol = max(1e-6, 1e-4 * (r_max - r_min))
    rail_frac = float(np.mean((raw_sig <= r_min + tol) | (raw_sig >= r_max - tol)))
    if rail_frac > 0.05:
        warnings.append(
            f"Possible signal clipping/plateau ({rail_frac * 100:.1f}% of samples pinned at rail) — verify sensor gain."
        )
    if patient_age is not None and 0 < patient_age < 12:
        warnings.append(
            f"Pediatric age ({patient_age:g} yrs): <60 / >100 BPM rate thresholds target adults; "
            "children normally have higher resting heart rates."
        )
    if sqi_info.get("is_poor"):
        warnings.append(
            f"Poor signal quality (SQI {sqi_info['score']:.2f}: {', '.join(sqi_info['reasons'])}): "
            "high-severity arrhythmia alerts were damped to avoid artifact false alarms."
        )
    low_confidence = (float(finding["score"]) < 50.0) or (float(primary_out["mean_conf"]) < 65.0)
    if low_confidence:
        warnings.append(
            f"Low confidence / uncertain result (finding {finding['score']:.1f}%, beat avg {primary_out['mean_conf']:.1f}%): "
            "verify lead placement/signal quality or consult a clinician."
        )
    if warnings:
        interp_text = f"{interp_text} Notes: {' '.join(warnings)}"

    return {
        "real_inference": True,
        "warnings": warnings,
        "file_label": loaded["label"],
        "format": loaded["format"],
        "source_fs": round(src_fs, 2),
        "duration_s": round(total_sec, 2),
        "preview_fs": PREVIEW_FS,
        "preview_sec": round(preview_sec, 2),
        "signal": [round(float(v), 4) for v in sig_preview],
        "beats": beat_markers,
        "n_beats": n_beats,
        "n_r_peaks": int(len(r_peaks)),
        "peak_method": peak_method,
        "supported_beat_classes": supported_classes,
        "primary_model": {
            "uid": primary["uid"],
            "key": primary["key"],
            "tag": primary["tag"],
            "name": primary["name"],
            "stage": "after" if primary_out.get("quantized") else "before",
            "quantized": bool(primary_out.get("quantized")),
            "is_deployed": primary["is_deployed"],
            "ms_per_beat": primary_out["ms_per_beat"],
            "supported_classes": supported_classes,
        },
        "stage_compare": stage_compare,
        "distribution": {
            cls: {
                "label": BEAT_LABELS[cls],
                "count": counts[cls],
                "pct": round(100.0 * counts[cls] / n_beats, 1),
                "supported": cls in supported_classes,
            }
            for cls in CLASSES_7
        },
        "layers": {
            "beat": {
                "model_name": primary["name"],
                "supported_classes": supported_classes,
                "is_7class": len(supported_classes) >= 7,
                "classes": {
                    cls: {
                        "label": BEAT_LABELS[cls],
                        "count": counts[cls],
                        "pct": round(100.0 * counts[cls] / n_beats, 1),
                        "supported": cls in supported_classes,
                    }
                    for cls in CLASSES_7
                },
            },
            "rhythm": {
                **primary_rhythm,
                "rr_biomarkers": rr_biomarkers,
                "fusion_afib": primary_fusion_afib,
                "labels": RHYTHM_LABELS,
            },
            "patterns": primary_patterns,
        },
        "experimental_suppressed": ["L", "R"] if len(supported_classes) >= 7 else [],
        "xai": xai_result,
        "personalization": personalization,
        "sveb_calibrated": bool(primary_out.get("sveb_calibrated")),
        "calibration": {
            "beat": _calibration_summary(primary_out.get("uid"), primary_out.get("mean_probs")),
            "rhythm": _calibration_summary(
                rhythm_out.get("uid") if rhythm_out else None,
                rhythm_out.get("mean_probs") if rhythm_out else None,
            ),
        },
        "stats": {
            "hr_mean": round(hr_mean, 1),
            "hr_min": round(float(np.min(hrs)), 1),
            "hr_max": round(float(np.max(hrs)), 1),
            "rr_mean_ms": round(rr_mean, 1),
            "rr_sd_ms": round(rr_sd, 1),
            "rmssd_ms": round(rmssd, 1),
            "qrs_ms": round(qrs_ms, 1),
        },
        "finding": {
            "id": finding["id"],
            "name": finding["name"],
            "level": finding["level"],
            "layer": finding.get("layer", "Beat Model"),
            "confidence": round(float(finding["score"]), 1),
            "beat_mean_conf": round(primary_out["mean_conf"], 1),
        },
        "secondary_findings": secondary_findings,
        "risk": risk_list,
        "interpretation": interp_text,
        "consensus": consensus,
        "model_verdicts": per_model_verdicts,
    }


REAL_SAMPLE_DEFS = [
    ("mitdb/100", "MIT-BIH 100 · Normal Sinus (360 Hz)",
     ("data/raw/mitdb/100.hea", "data/raw/mitdb/100.dat")),
    ("mitdb/200", "MIT-BIH 200 · PVC / Ventricular (360 Hz)",
     ("data/raw/mitdb/200.hea", "data/raw/mitdb/200.dat")),
    ("mitdb/209", "MIT-BIH 209 · PAC / Supraventricular (360 Hz)",
     ("data/raw/mitdb/209.hea", "data/raw/mitdb/209.dat")),
    ("mitdb/221", "MIT-BIH 221 · Atrial Fibrillation (360 Hz)",
     ("data/raw/mitdb/221.hea", "data/raw/mitdb/221.dat")),
    ("svdb/800", "SVDB 800 · Supraventricular / AF (128 Hz)",
     ("data/raw/svdb/800.hea", "data/raw/svdb/800.dat")),
    ("cpsc2018/A0001", "CPSC 2018 A0001 · Tachycardia (500 Hz)",
     ("data/raw/cpsc2018/Training_WFDB/A0001.hea", "data/raw/cpsc2018/Training_WFDB/A0001.mat")),
    ("challenge2017/A00001", "Challenge 2017 A00001 · Handheld (300 Hz)",
     ("data/raw/challenge2017/training2017/A00001.hea", "data/raw/challenge2017/training2017/A00001.mat")),
    ("ptbxl/08037_hr", "PTB-XL 08037_hr · Clinical Lead II (500 Hz)",
     ("data/raw/ptbxl/records500/08000/08037_hr.hea", "data/raw/ptbxl/records500/08000/08037_hr.dat")),
]


def list_real_samples() -> list[dict]:
    """Return real dataset recordings currently available in data/raw/."""
    out = []
    for sid, label, rel_paths in REAL_SAMPLE_DEFS:
        if all((REPO / p).is_file() for p in rel_paths):
            out.append({"id": sid, "label": label, "files": [Path(p).name for p in rel_paths]})
    return out


def analyze_real_sample(
    sample_id: str,
    primary_uid: str | None = None,
    fs_override: float | None = None,
    stage: str = DEFAULT_STAGE,
    patient_age: float | None = None,
    compare_all: bool = False,
) -> dict:
    """Load one real recording from data/raw/ and run the full live inference pipeline."""
    for sid, _, rel_paths in REAL_SAMPLE_DEFS:
        if sid == sample_id:
            files = [(Path(p).name, (REPO / p).read_bytes()) for p in rel_paths]
            return analyze_uploaded_ecg(
                files, primary_uid=primary_uid, fs_override=fs_override,
                stage=stage, patient_age=patient_age, compare_all=compare_all,
            )
    raise ValueError(f"Unknown dataset sample ID: {sample_id}")
