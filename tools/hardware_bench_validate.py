#!/usr/bin/env python3
"""Automated ESP32-S3 hardware, battery, sampling-rate, Wi-Fi & lead-off bench validator.

Reads `HWSTAT` and `BEAT` lines emitted by `CardioEdgeAI.ino` over serial (USB during
isolated simulator bench tests ONLY — never connect USB while electrodes touch human skin!)
and writes a structured JSON + Markdown validation report.

Usage:
    py -3.14 tools/hardware_bench_validate.py --port COM7 --mode sampling --seconds 120
    py -3.14 tools/hardware_bench_validate.py --port COM7 --mode battery  --seconds 3600
    py -3.14 tools/hardware_bench_validate.py --port COM7 --mode leadoff  --seconds 60
    py -3.14 tools/hardware_bench_validate.py --port COM7 --mode wifi_ab  --seconds 60
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

HWSTAT_RE = re.compile(
    r"HWSTAT\s+t_s=(\d+)\s+fs_hz=([\d.]+)\s+max_dt_us=(\d+)\s+dropped=(\d+)\s+"
    r"bat_v=([\d.]+)\s+bat_pct=(\d+)\s+wifi=(\d+)\s+leadoff_cnt=(\d+)\s+recovery_ms=(\d+)"
)
OUT_DIR = Path(__file__).resolve().parents[1] / "docs" / "hardware_validation"


def parse_hwstat(line: str) -> dict | None:
    m = HWSTAT_RE.search(line)
    if not m:
        return None
    return {
        "t_s": int(m.group(1)),
        "fs_hz": float(m.group(2)),
        "max_dt_us": int(m.group(3)),
        "dropped": int(m.group(4)),
        "bat_v": float(m.group(5)),
        "bat_pct": int(m.group(6)),
        "wifi": int(m.group(7)),
        "leadoff_cnt": int(m.group(8)),
        "recovery_ms": int(m.group(9)),
    }


def summarize(rows: list[dict], mode: str, duration_s: float) -> dict:
    if not rows:
        return {"mode": mode, "samples": 0, "status": "NO_HWSTAT_RECEIVED"}
    fs_vals = [r["fs_hz"] for r in rows]
    dt_vals = [r["max_dt_us"] for r in rows]
    bat_vals = [r["bat_v"] for r in rows]
    total_dropped = sum(r["dropped"] for r in rows)
    rec_vals = [r["recovery_ms"] for r in rows if r["recovery_ms"] > 0]
    fs_mean = statistics.mean(fs_vals)
    fs_pass = (358.0 <= fs_mean <= 362.0) and (total_dropped <= max(2, int(0.001 * duration_s * 360)))
    return {
        "mode": mode,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "duration_s": round(duration_s, 1),
        "n_hwstat": len(rows),
        "fs_hz_mean": round(fs_mean, 2),
        "fs_hz_min": round(min(fs_vals), 2),
        "fs_hz_max": round(max(fs_vals), 2),
        "max_dt_us_peak": max(dt_vals),
        "total_dropped_ticks": total_dropped,
        "bat_v_start": bat_vals[0],
        "bat_v_end": bat_vals[-1],
        "bat_v_drop": round(bat_vals[0] - bat_vals[-1], 3),
        "wifi_on": any(r["wifi"] == 1 for r in rows),
        "leadoff_events": rows[-1]["leadoff_cnt"],
        "recovery_ms_max": max(rec_vals) if rec_vals else None,
        "sampling_360hz_pass": fs_pass,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", required=True, help="Serial port (e.g. COM7 or /dev/ttyACM0)")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--mode", choices=("sampling", "battery", "wifi_ab", "leadoff"), default="sampling")
    parser.add_argument("--seconds", type=int, default=120)
    args = parser.parse_args()

    try:
        import serial  # type: ignore
    except ImportError as exc:
        raise SystemExit("pyserial not installed. Run: py -3.14 -m pip install pyserial") from exc

    rows: list[dict] = []
    beat_lines = 0
    false_alerts = 0
    t0 = time.monotonic()
    print(f"Listening on {args.port} @ {args.baud} for {args.seconds}s (mode={args.mode})...")
    with serial.Serial(args.port, args.baud, timeout=1.0) as ser:
        while (time.monotonic() - t0) < args.seconds:
            raw = ser.readline().decode("utf-8", errors="replace").strip()
            if not raw:
                continue
            st = parse_hwstat(raw)
            if st is not None:
                rows.append(st)
                print(f"  [{len(rows):03d}] {raw}", flush=True)
            elif raw.startswith("BEAT "):
                beat_lines += 1
                if any(tag in raw for tag in ("state=VT!", "state=PAUSE!", "state=ASYSTOLE!")):
                    false_alerts += 1

    summary = summarize(rows, args.mode, time.monotonic() - t0)
    summary["beat_lines"] = beat_lines
    summary["high_urgency_alerts"] = false_alerts

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_json = OUT_DIR / f"{args.mode}_{stamp}.json"
    out_json.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2) + "\n", encoding="utf-8")
    print("\n=== SUMMARY ===")
    print(json.dumps(summary, indent=2))
    print(f"Saved -> {out_json}")


if __name__ == "__main__":
    main()
