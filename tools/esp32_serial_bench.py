"""ESP32-S3 live hardware bench telemetry logger & latency/power analyzer.

Captures Serial output from `deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`
(115200 baud) or parses a saved log file, computes real on-device inference
latency (`lat_us`), BPM stability, beat distribution, SQI/lead-off rejection
rate, battery % trajectory, and optional multimeter power (`mW`) / runtime
estimates.

Usage:
    # Live bench capture from plugged-in ESP32-S3 (saves log under captures/):
    .venv/bin/python tools/esp32_serial_bench.py --port /dev/ttyACM0 --duration 60 \
        --voltage-v 5.00 --current-ma 92.0

    # Parse an existing serial log without hardware attached:
    .venv/bin/python tools/esp32_serial_bench.py --log captures/esp32_bench.log \
        --voltage-v 5.00 --current-ma 92.0
"""
import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO / "models" / "optimized_models" / "reports" / "hardware_bench.json"

BEAT_RE = re.compile(
    r"BEAT\s+(?P<cls>[A-Z?]+)\s+conf=(?P<conf>[0-9.]+)"
    r"(?:\s+rhy=(?P<rhy>[A-Z]+))?"
    r"(?:\s+hr=(?P<hr>[0-9.]+))?"
    r"(?:\s+state=(?P<state>[A-Z0-9!_]+))?"
    r"\s+rr_pre=(?P<rr_pre>[0-9.]+)s\s+rr_post=(?P<rr_post>[0-9.]+)s"
    r"(?:\s+bat=(?P<bat>[0-9]+)%)?"
    r"(?:\s+lat_us=(?P<lat_us>[0-9]+))?"
)


def parse_log_text(text: str) -> dict:
    """Parse CardioEdgeAI.ino Serial lines into structured telemetry lists."""
    beats: list[dict] = []
    signal_poor = 0
    lead_off = 0
    warmup_lines = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = BEAT_RE.search(line)
        if m:
            d = m.groupdict()
            beats.append({
                "cls": d["cls"],
                "conf": float(d["conf"]),
                "rhy": d["rhy"] or "SR",
                "hr": float(d["hr"]) if d["hr"] is not None else None,
                "state": d["state"] or "",
                "rr_pre": float(d["rr_pre"]),
                "rr_post": float(d["rr_post"]),
                "bat_pct": int(d["bat"]) if d["bat"] is not None else None,
                "lat_us": int(d["lat_us"]) if d["lat_us"] is not None else None,
            })
        elif "SIGNAL_POOR" in line:
            signal_poor += 1
            if "leadoff" in line.lower() or "lead off" in line.lower():
                lead_off += 1
        elif "WARMUP" in line:
            warmup_lines += 1
    return {
        "beats": beats,
        "signal_poor_events": signal_poor,
        "lead_off_events": lead_off,
        "warmup_lines": warmup_lines,
    }


def summarize_bench(
    parsed: dict,
    voltage_v: float | None = None,
    current_ma: float | None = None,
    source: str = "serial",
) -> dict:
    """Compute latency, BPM, SQI, distribution, and optional mW power metrics."""
    beats = parsed["beats"]
    dist: dict[str, int] = {}
    rhy_dist: dict[str, int] = {}
    hrs, bats, lats_ms = [], [], []
    for b in beats:
        dist[b["cls"]] = dist.get(b["cls"], 0) + 1
        rhy_dist[b["rhy"]] = rhy_dist.get(b["rhy"], 0) + 1
        if b["hr"] is not None and b["hr"] > 0:
            hrs.append(b["hr"])
        if b["bat_pct"] is not None:
            bats.append(b["bat_pct"])
        if b["lat_us"] is not None:
            lats_ms.append(b["lat_us"] / 1000.0)

    total_events = len(beats) + parsed["signal_poor_events"]
    sqi_reject_pct = (100.0 * parsed["signal_poor_events"] / total_events) if total_events else 0.0

    report = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "source": source,
        "total_beats": len(beats),
        "signal_poor_events": parsed["signal_poor_events"],
        "lead_off_events": parsed["lead_off_events"],
        "sqi_reject_pct": round(sqi_reject_pct, 2),
        "beat_distribution": dist,
        "rhythm_distribution": rhy_dist,
        "bpm": {
            "mean": round(float(np.mean(hrs)), 2) if hrs else None,
            "std": round(float(np.std(hrs)), 2) if hrs else None,
            "min": round(float(np.min(hrs)), 2) if hrs else None,
            "max": round(float(np.max(hrs)), 2) if hrs else None,
        },
        "latency_ms": {
            "samples": len(lats_ms),
            "mean": round(float(np.mean(lats_ms)), 3) if lats_ms else None,
            "median": round(float(np.median(lats_ms)), 3) if lats_ms else None,
            "p95": round(float(np.percentile(lats_ms, 95)), 3) if lats_ms else None,
            "max": round(float(np.max(lats_ms)), 3) if lats_ms else None,
        },
        "battery_pct": {
            "start": bats[0] if bats else None,
            "end": bats[-1] if bats else None,
        },
    }

    if voltage_v is not None and current_ma is not None and current_ma > 0:
        power_mw = voltage_v * current_ma
        report["power"] = {
            "voltage_v": round(voltage_v, 3),
            "current_ma": round(current_ma, 2),
            "power_mw": round(power_mw, 2),
            "est_hours_1500mah_lipo": round((1500.0 * 3.7) / max(power_mw, 1e-6), 1),
            "est_hours_3300mah_18650": round((3300.0 * 3.7) / max(power_mw, 1e-6), 1),
        }
    return report


def capture_serial(port: str, baud: int, duration_s: float, save_log: Path) -> str:
    """Capture live Serial lines from ESP32-S3 for `duration_s` seconds."""
    import serial

    save_log.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    t_end = time.monotonic() + duration_s
    with serial.Serial(port=port, baudrate=baud, timeout=1.0) as ser, open(
        save_log, "a", encoding="utf-8"
    ) as fh:
        print(f"Logging ESP32-S3 from {port} @ {baud} for {duration_s:.0f}s -> {save_log}")
        while time.monotonic() < t_end:
            raw = ser.readline().decode("utf-8", errors="replace").rstrip()
            if not raw:
                continue
            print(raw)
            fh.write(raw + "\n")
            fh.flush()
            lines.append(raw)
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    src_grp = parser.add_mutually_exclusive_group(required=True)
    src_grp.add_argument("--port", type=str, help="ESP32-S3 serial port (e.g., /dev/ttyACM0 or COM3)")
    src_grp.add_argument("--log", type=Path, help="Existing saved ESP32-S3 serial log file")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--duration", type=float, default=60.0, help="Live capture duration in seconds")
    parser.add_argument("--save-log", type=Path,
                        default=REPO / "captures" / "esp32_bench.log",
                        help="Where to save raw live serial output")
    parser.add_argument("--voltage-v", type=float, default=None, help="Measured supply rail voltage (V)")
    parser.add_argument("--current-ma", type=float, default=None, help="Measured average current draw (mA)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if args.port:
        text = capture_serial(args.port, args.baud, args.duration, args.save_log)
        source = f"serial:{args.port}@{args.baud}"
    else:
        text = args.log.read_text(encoding="utf-8", errors="replace")
        source = str(args.log)

    parsed = parse_log_text(text)
    report = summarize_bench(parsed, voltage_v=args.voltage_v, current_ma=args.current_ma, source=source)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\nESP32-S3 bench summary -> {args.out}")
    print(f"  beats={report['total_beats']} | sqi_reject={report['sqi_reject_pct']:.2f}% | "
          f"bpm={report['bpm']['mean']} | lat_med_ms={report['latency_ms']['median']}")
    if "power" in report:
        print(f"  power={report['power']['power_mw']} mW "
              f"(1500mAh ~{report['power']['est_hours_1500mah_lipo']} h)")


if __name__ == "__main__":
    main()
