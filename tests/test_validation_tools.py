"""Unit tests for Phase 5 hardware bench & clinical validation automation tools:
  - tools/esp32_serial_bench.py (log parsing, latency_ms, SQI reject %, mW power)
  - tools/clinical_validate.py (Bland-Altman, Cohen's Kappa, binary metrics, cohort CLI)

Uses temporary directories only — never writes synthetic data into captures/.
Run: .venv/bin/python tests/test_validation_tools.py
"""
import csv
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.append(str(REPO))

from tools import clinical_validate as cv  # noqa: E402
from tools import esp32_serial_bench as bench  # noqa: E402


def test_esp32_serial_bench() -> None:
    sample_log = "\n".join([
        "WARMUP buffering ECG...",
        "WARMUP complete (5 s) — classifying beats",
        "BEAT N conf=0.96 rhy=SR hr=72 state=NORM rr_pre=0.83s rr_post=0.84s bat=88% lat_us=4120",
        "BEAT S conf=0.71 rhy=SR hr=75 state=PAC! rr_pre=0.62s rr_post=0.95s bat=88% lat_us=4250",
        "BEAT V conf=0.94 rhy=AFIB hr=78 state=PVC! rr_pre=0.55s rr_post=1.05s bat=87% lat_us=4390",
        "SIGNAL_POOR clipped=42/360",
        "SIGNAL_POOR flat_or_leadoff",
    ])
    parsed = bench.parse_log_text(sample_log)
    assert len(parsed["beats"]) == 3
    assert parsed["signal_poor_events"] == 2
    assert parsed["lead_off_events"] == 1
    assert parsed["warmup_lines"] == 2

    summary = bench.summarize_bench(parsed, voltage_v=5.0, current_ma=90.0, source="test")
    assert summary["total_beats"] == 3
    assert summary["beat_distribution"] == {"N": 1, "S": 1, "V": 1}
    assert summary["rhythm_distribution"] == {"SR": 2, "AFIB": 1}
    assert summary["sqi_reject_pct"] == 40.0
    assert summary["latency_ms"]["median"] == 4.25
    assert summary["battery_pct"] == {"start": 88, "end": 87}
    assert summary["power"]["power_mw"] == 450.0
    assert summary["power"]["est_hours_1500mah_lipo"] > 10.0
    print("PASS test_esp32_serial_bench")


def test_clinical_validate() -> None:
    ba = cv.bland_altman([70, 80, 90], [72, 79, 91])
    assert ba["n"] == 3 and ba["mae"] == 1.33 and ba["pearson_r"] > 0.98

    bm = cv.binary_metrics([1, 1, 0, 0], [1, 0, 0, 0])
    assert bm["tp"] == 1 and bm["fn"] == 1 and bm["tn"] == 2 and bm["fp"] == 0
    assert bm["sensitivity"] == 0.5 and bm["specificity"] == 1.0
    assert bm["cohens_kappa"] == 0.5

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        # Missing manifest returns clean NO_DATA
        empty = cv.validate_cohort(d)
        assert empty["status"] == "NO_DATA"

        # Cohort with synthetic exports + paired ESP32 log inside temp dir
        (d / "ct_001.csv").write_text("0,0\n", encoding="utf-8")
        (d / "ct_002.csv").write_text("0,0\n", encoding="utf-8")
        (d / "esp_001.log").write_text(
            "BEAT N conf=0.95 rhy=SR hr=71 state=NORM rr_pre=0.84s rr_post=0.85s bat=90% lat_us=4100\n",
            encoding="utf-8",
        )
        with open(d / "subjects.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow([
                "subject_code", "export_file", "clinician_bpm", "clinician_rhythm",
                "clinician_has_pvc", "clinician_has_pac", "esp32_log", "age_group", "sex",
            ])
            w.writerow(["ct_001", "ct_001.csv", "72", "SR", "0", "0", "esp_001.log", "20-29", "M"])
            w.writerow(["ct_002", "ct_002.csv", "84", "PVC", "1", "0", "", "50-59", "F"])

        fake_preds = {
            "ct_001.csv": {"bpm": 72.0, "n_beats": 12, "distribution": {"N": 12}},
            "ct_002.csv": {"bpm": 83.0, "n_beats": 14, "distribution": {"N": 11, "V": 3}},
        }
        rep = cv.validate_cohort(d, classifier_fn=lambda p: fake_preds[p.name])
        assert rep["status"] == "OK" and rep["subjects_evaluated"] == 2
        assert rep["bpm_agreement_ct_vs_clinician"]["mae"] == 0.5
        assert rep["bpm_agreement_esp32_vs_ref"]["mae"] == 1.0
        assert rep["pvc_screening"]["f1"] == 1.0
        assert rep["pvc_screening"]["cohens_kappa"] == 1.0
        md = cv.render_markdown(rep)
        assert "Agreement Summary" in md and "ESP32-S3 BPM MAE" in md
    print("PASS test_clinical_validate")


if __name__ == "__main__":
    test_esp32_serial_bench()
    test_clinical_validate()
    print("all validation tool tests passed")
