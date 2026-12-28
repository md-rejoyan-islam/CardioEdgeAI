"""Patient-specific baseline beat template & morphological anomaly check.

References:
  - P081_2022: "A Personalized Zero-Shot ECG Arrhythmia Monitoring System From
    Sparse Representations"
  - ArrythML (arXiv 2026): on-device autoencoder anomaly screening on ESP32-S3.

Computes a robust median template from a patient's own resting normal ('N')
beats (either an uploaded resting baseline or high-confidence 'N' beats inside
the same recording), then scores every beat's morphological deviation via
Pearson correlation and MAD-scaled distance.
"""
from __future__ import annotations

import numpy as np


def build_patient_template(beats_x: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray | None:
    """Compute a robust median normal-beat template (360 samples)."""
    if len(beats_x) == 0:
        return None
    subset = beats_x[mask] if (mask is not None and np.any(mask)) else beats_x
    if len(subset) < 3:
        return None
    return np.median(subset, axis=0).astype(np.float32)


def score_against_template(beats_x: np.ndarray, template: np.ndarray | None) -> dict:
    """Return correlation & robust MAD anomaly statistics against a patient template."""
    n = len(beats_x)
    if n == 0 or template is None:
        return {"available": False, "outlier_count": 0, "outlier_pct": 0.0, "median_corr": None}

    t = template.astype(np.float64)
    t_c = t - np.mean(t)
    t_norm = float(np.linalg.norm(t_c)) + 1e-9

    corrs = np.empty(n, dtype=np.float64)
    l2s = np.empty(n, dtype=np.float64)
    for i, w in enumerate(beats_x):
        wd = w.astype(np.float64)
        wc = wd - np.mean(wd)
        denom = (float(np.linalg.norm(wc)) + 1e-9) * t_norm
        corrs[i] = float(np.dot(wc, t_c) / denom)
        l2s[i] = float(np.sqrt(np.mean((wd - t) ** 2)))

    med_l2 = float(np.median(l2s))
    mad_l2 = float(np.median(np.abs(l2s - med_l2))) * 1.4826 + 1e-6
    z_l2 = (l2s - med_l2) / mad_l2
    outlier_mask = (corrs < 0.72) | (z_l2 > 3.5)
    out_cnt = int(np.sum(outlier_mask))
    return {
        "available": True,
        "outlier_count": out_cnt,
        "outlier_pct": round(100.0 * out_cnt / n, 1),
        "median_corr": round(float(np.median(corrs)), 3),
        "outlier_indices": np.flatnonzero(outlier_mask).tolist()[:20],
    }
