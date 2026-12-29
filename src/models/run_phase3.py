"""One-command Phase 3 High-Accuracy Trainer (Target: Acc >= 95%+, Macro-F1 >= 0.82+).

Stages:
  1. Train diverse beat teachers (7=Depthwise CNN, 8=Tiny ResNet, 11=Dilated TCN)
     with Focal Loss (gamma=2.0), Label Smoothing (0.05), Cosine LR + AdamW,
     rare-class oversampling (2.0x), and Stage-2 Hard-Negative Mining (1.8x on fit errors).
  2. Multi-teacher Ensemble -> compact ~23 KB ESP32-ready `10kd` Student distillation.
  3. Val-calibrated ensemble & threshold evaluation (strictly zero test leakage).
  4. Optional: `train_beat7_diverse.py --model 11` and `rhythm_lodo.py --lodo`.

Usage:
  py -3.14 -I src/models/run_phase3.py --dry-run
  py -3.14 -I src/models/run_phase3.py --skip-teachers --src-tag phase2   # fast ~15 min KD from phase2!
  py -3.14 -I src/models/run_phase3.py                                    # full Phase 3 run
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def run_step(cmd: list[str], dry_run: bool) -> None:
    print("\n>>> " + " ".join(cmd), flush=True)
    if dry_run:
        return
    res = subprocess.run(cmd, cwd=REPO)
    if res.returncode != 0:
        raise SystemExit(f"Step failed (exit {res.returncode}): {' '.join(cmd)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--teachers", default="7,8,11")
    ap.add_argument("--src-tag", default="phase3", help="Teacher source tag (use phase2 with --skip-teachers)")
    ap.add_argument("--out-tag", default="phase3")
    ap.add_argument("--epochs", type=int, default=45)
    ap.add_argument("--kd-epochs", type=int, default=40)
    ap.add_argument("--skip-teachers", action="store_true", help="Distill directly from existing --src-tag teachers")
    ap.add_argument("--include-diverse-beat7", action="store_true")
    ap.add_argument("--include-lodo", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    py = sys.executable
    if not args.skip_teachers:
        run_step([
            py, "-I", "src/models/train_common_nn.py",
            "--task", "beat",
            "--models", args.teachers,
            "--augment", "all,shift",
            "--stop-on", "macro_f1",
            "--weights", "smoothed",
            "--loss", "focal",
            "--focal-gamma", "2.0",
            "--label-smoothing", "0.05",
            "--lr-schedule", "cosine",
            "--hnm-boost", "1.8",
            "--oversample-rare", "2.0",
            "--epochs", str(args.epochs),
            "--tag", args.out_tag,
        ], args.dry_run)

    run_step([
        py, "-I", "src/models/train_ensemble_kd.py",
        "--teachers", args.teachers,
        "--src-tag", args.src_tag if args.skip_teachers else args.out_tag,
        "--out-tag", args.out_tag,
        "--epochs", str(args.kd_epochs),
    ], args.dry_run)

    run_step([
        py, "-I", "src/evaluation/eval_phase3_ensemble.py",
        "--models", f"{args.teachers},10kd",
        "--tag", args.out_tag,
    ], args.dry_run)

    if args.include_diverse_beat7:
        run_step([py, "-I", "src/models/train_beat7_diverse.py", "--model", "11", "--epochs", "25"], args.dry_run)
    if args.include_lodo:
        run_step([py, "-I", "src/evaluation/rhythm_lodo.py", "--lodo"], args.dry_run)

    print("\nPhase 3 pipeline complete!" if not args.dry_run else "\nPhase 3 DRY-RUN OK (zero commands executed).", flush=True)


if __name__ == "__main__":
    main()
