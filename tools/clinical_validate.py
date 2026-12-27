"""External clinical validation tool — Bionet CardioTouch 3000 & ESP32-S3 agreement.

Evaluates anonymized recordings listed in `<captures>/subjects.csv` against
clinician-provided reference labels (BPM, rhythm, PVC/PAC presence) and optional
paired ESP32-S3 serial logs (`tools/esp32_serial_bench.py`).

Expected `subjects.csv` columns (no patient names, IDs, or DOBs):
    subject_code,export_file,clinician_bpm,clinician_rhythm,clinician_has_pvc,clinician_has_pac,esp32_log,age_group,sex

Metrics computed:
  - Heart-rate agreement: MAE, RMSE, Pearson r, Bland-Altman bias & 95% LoA
  - Screening metrics (PVC / PAC / Abnormal): Sensitivity, Specificity, Precision, F1, Cohen's Kappa
  - Optional wearable-vs-CardioTouch paired BPM & count agreement

Usage:
    .venv/bin/python tools/clinical_validate.py --captures captures/
"""
import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.append(str(REPO))

DEFAULT_OUT_JSON = REPO / "models" / "optimized_models" / "reports" / "clinical_validation.json"
DEFAULT_OUT_MD = REPO / "models" / "optimized_models" / "reports" / "clinical_validation.md"


def bland_altman(ref: list[float], pred: list[float]) -> dict:
    """Compute MAE, RMSE, Pearson r, and Bland-Altman bias / 95% limits of agreement."""
    if not ref or len(ref) != len(pred):
        return {"n": 0, "mae": None, "rmse": None, "pearson_r": None, "bias": None, "loa_low": None, "loa_high": None}
    r = np.asarray(ref, dtype=np.float64)
    p = np.asarray(pred, dtype=np.float64)
    diff = p - r
    bias = float(np.mean(diff))
    sd = float(np.std(diff, ddof=1)) if len(diff) > 1 else 0.0
    corr = float(np.corrcoef(r, p)[0, 1]) if len(diff) > 1 and np.std(r) > 0 and np.std(p) > 0 else None
    return {
        "n": int(len(diff)),
        "mae": round(float(np.mean(np.abs(diff))), 2),
        "rmse": round(float(np.sqrt(np.mean(diff ** 2))), 2),
        "pearson_r": round(corr, 4) if corr is not None and np.isfinite(corr) else None,
        "bias": round(bias, 2),
        "sd": round(sd, 2),
        "loa_low": round(bias - 1.96 * sd, 2),
        "loa_high": round(bias + 1.96 * sd, 2),
    }


def binary_metrics(y_true: list[int], y_pred: list[int]) -> dict:
    """Compute TP/TN/FP/FN, Sensitivity, Specificity, Precision, F1, and Cohen's Kappa."""
    if not y_true or len(y_true) != len(y_pred):
        return {"n": 0}
    t = np.asarray(y_true, dtype=np.int32)
    p = np.asarray(y_pred, dtype=np.int32)
    tp = int(np.sum((t == 1) & (p == 1)))
    tn = int(np.sum((t == 0) & (p == 0)))
    fp = int(np.sum((t == 0) & (p == 1)))
    fn = int(np.sum((t == 1) & (p == 0)))
    n = len(t)
    sens = tp / (tp + fn) if (tp + fn) else None
    spec = tn / (tn + fp) if (tn + fp) else None
    prec = tp / (tp + fp) if (tp + fp) else None
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    po = (tp + tn) / n
    pe = (((tp + fp) * (tp + fn)) + ((tn + fn) * (tn + fp))) / (n * n)
    kappa = (po - pe) / (1.0 - pe) if abs(1.0 - pe) > 1e-9 else None
    return {
        "n": n,
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "sensitivity": round(sens, 4) if sens is not None else None,
        "specificity": round(spec, 4) if spec is not None else None,
        "precision": round(prec, 4) if prec is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
        "cohens_kappa": round(kappa, 4) if kappa is not None else None,
    }


def _to_bool01(val: str | None) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    s = str(val).strip().lower()
    if s in ("1", "true", "yes", "y"):
        return 1
    if s in ("0", "false", "no", "n"):
        return 0
    return None


def validate_cohort(captures_dir: Path, classifier_fn=None) -> dict:
    """Evaluate all subjects listed in `<captures_dir>/subjects.csv`."""
    manifest = captures_dir / "subjects.csv"
    if not manifest.is_file():
        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "captures_dir": str(captures_dir),
            "status": "NO_DATA",
            "message": f"{manifest} not found — collect anonymized CardioTouch 3000 exports first.",
            "subjects_evaluated": 0,
        }

    if classifier_fn is None:
        from src.data.cardiotouch import classify_recording
        classifier_fn = lambda p: classify_recording(p, verbose=False)

    from tools.esp32_serial_bench import parse_log_text, summarize_bench

    rows_out = []
    ref_bpm, pred_bpm = [], []
    esp_ref_bpm, esp_bpm = [], []
    pvc_t, pvc_p = [], []
    pac_t, pac_p = [], []

    with open(manifest, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            code = (row.get("subject_code") or "").strip()
            exp_name = (row.get("export_file") or "").strip()
            if not code or not exp_name:
                continue
            exp_path = captures_dir / exp_name
            if not exp_path.is_file():
                rows_out.append({"subject_code": code, "export_file": exp_name, "error": "file_missing"})
                continue

            res = classifier_fn(exp_path)
            dist = res.get("distribution", {})
            model_bpm = float(res.get("bpm", 0.0))
            entry = {
                "subject_code": code,
                "export_file": exp_name,
                "model_bpm": round(model_bpm, 2),
                "model_beats": int(res.get("n_beats", 0)),
                "model_distribution": dist,
            }

            cbpm = (row.get("clinician_bpm") or "").strip()
            if cbpm:
                cbpm_f = float(cbpm)
                entry["clinician_bpm"] = cbpm_f
                ref_bpm.append(cbpm_f)
                pred_bpm.append(model_bpm)

            cpvc = _to_bool01(row.get("clinician_has_pvc"))
            if cpvc is not None:
                mpvc = int(dist.get("V", 0) > 0)
                pvc_t.append(cpvc)
                pvc_p.append(mpvc)
                entry["pvc_match"] = (cpvc == mpvc)

            cpac = _to_bool01(row.get("clinician_has_pac"))
            if cpac is not None:
                mpac = int(dist.get("S", 0) > 0)
                pac_t.append(cpac)
                pac_p.append(mpac)
                entry["pac_match"] = (cpac == mpac)

            esp_name = (row.get("esp32_log") or "").strip()
            if esp_name and (captures_dir / esp_name).is_file():
                esp_sum = summarize_bench(
                    parse_log_text((captures_dir / esp_name).read_text(encoding="utf-8", errors="replace")),
                    source=esp_name,
                )
                entry["esp32_summary"] = {
                    "total_beats": esp_sum["total_beats"],
                    "bpm_mean": esp_sum["bpm"]["mean"],
                    "latency_median_ms": esp_sum["latency_ms"]["median"],
                    "sqi_reject_pct": esp_sum["sqi_reject_pct"],
                }
                if esp_sum["bpm"]["mean"] is not None:
                    esp_ref_bpm.append(float(cbpm) if cbpm else model_bpm)
                    esp_bpm.append(float(esp_sum["bpm"]["mean"]))

            rows_out.append(entry)

    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "captures_dir": str(captures_dir),
        "status": "OK" if rows_out else "EMPTY_MANIFEST",
        "subjects_evaluated": len(rows_out),
        "bpm_agreement_ct_vs_clinician": bland_altman(ref_bpm, pred_bpm),
        "bpm_agreement_esp32_vs_ref": bland_altman(esp_ref_bpm, esp_bpm),
        "pvc_screening": binary_metrics(pvc_t, pvc_p),
        "pac_screening": binary_metrics(pac_t, pac_p),
        "subjects": rows_out,
    }


def render_markdown(report: dict) -> str:
    """Format clinical validation JSON into a thesis-ready Markdown table."""
    lines = [
        "# CardioEdgeAI External Clinical Validation Report",
        "",
        f"- **Generated:** {report['timestamp']}",
        f"- **Status:** `{report['status']}`",
        f"- **Subjects evaluated:** `{report['subjects_evaluated']}`",
        "",
    ]
    if report["status"] != "OK":
        lines.append(report.get("message", "No anonymized clinical recordings found."))
        return "\n".join(lines) + "\n"

    ba = report["bpm_agreement_ct_vs_clinician"]
    pvc = report["pvc_screening"]
    pac = report["pac_screening"]
    lines += [
        "## Agreement Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| BPM MAE (CardioTouch vs Clinician) | `{ba['mae']}` BPM (n={ba['n']}) |",
        f"| Bland-Altman Bias (95% LoA) | `{ba['bias']}` (`{ba['loa_low']}` to `{ba['loa_high']}`) |",
        f"| PVC Screening F1 / Kappa | `{pvc.get('f1')}` / `{pvc.get('cohens_kappa')}` (n={pvc.get('n', 0)}) |",
        f"| PAC Screening F1 / Kappa | `{pac.get('f1')}` / `{pac.get('cohens_kappa')}` (n={pac.get('n', 0)}) |",
    ]
    esp_ba = report["bpm_agreement_esp32_vs_ref"]
    if esp_ba["n"]:
        lines.append(f"| ESP32-S3 BPM MAE vs Reference | `{esp_ba['mae']}` BPM (n={esp_ba['n']}) |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=REPO / "captures")
    parser.add_argument("--out-json", type=Path, default=DEFAULT_OUT_JSON)
    parser.add_argument("--out-md", type=Path, default=DEFAULT_OUT_MD)
    args = parser.parse_args()

    report = validate_cohort(args.captures)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    args.out_md.write_text(render_markdown(report), encoding="utf-8")
    print(f"clinical validation ({report['status']}, n={report['subjects_evaluated']}) -> {args.out_json}")
    if report["status"] == "NO_DATA":
        print(report["message"])


if __name__ == "__main__":
    main()
