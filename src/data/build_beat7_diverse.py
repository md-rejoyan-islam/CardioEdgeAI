"""Build a patient-diverse 7-class dataset (`master_beat7_diverse.npz`) from `master_common.npz`.

Problem:
  Using ONLY beat-level expert annotations (MIT-BIH / INCART / SVDB), `beat7` has:
    - LBBB (L): only 4 unique patients (all in MIT-BIH)
    - RBBB (R): only 8 unique patients (6 MIT-BIH + 2 INCART)
    - Paced (Q): only 4 major patients (1 in test split: mitdb:217)
  Thousands of beats from 4 people cause models to memorize patient morphology
  instead of generalizing to unseen hearts.

Solution (Option C — cleanest real-data expansion, zero synthetic waves):
  Harvest clean, mutually-exclusive, confounder-free record-level LBBB / RBBB / PACE
  patients that already exist inside `master_common.npz` (`y == 'U'` rows from
  PTB-XL, Chapman, and CPSC 2018), excluding any record that carries ectopic beat
  co-diagnoses (PVC / PAC / VEB / SVEB / etc.) or conflicting bundle/paced labels.

  Adds (strictly preserving patient-wise fit / val / test splits):
    - LBBB (L): +657 unique patients (+10,511 beats)
    - RBBB (R): +2,294 unique patients (+37,500 beats)
    - Paced (Q): +629 unique patients (+6,868 beats)

  The existing `master_train.npz` and 3-class (N/S/V) DS1/DS2 split remain untouched
  so v1 benchmarks stay 100% comparable.

Usage:
    py -3.14 -I src/data/build_beat7_diverse.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.config import DATA_PROCESSED_DIR  # noqa: E402

MASTER_CANDIDATES = (
    DATA_PROCESSED_DIR / "master_common.npz",
    REPO.parent / "locally-test-all-model" / "data" / "processed" / "master_common.npz",
)
OUT_PATH = DATA_PROCESSED_DIR / "master_beat7_diverse.npz"

LBBB_CODES = {"LBBB", "CLBBB", "164909002", "733534002"}
RBBB_CODES = {"RBBB", "CRBBB", "59118001", "713427006"}
PACE_CODES = {"PACE", "164951009", "10370003", "441509002"}
ECTOPIC_CONFOUNDERS = {
    "PVC", "PAC", "SVARR", "SVPB", "VPB", "VEB", "SVEB",
    "164884008", "284470004", "427172004", "17338001",
    "164890007", "164889003", "426177001", "426761007", "63593006",
}
ALL_CONDUCTION = LBBB_CODES | RBBB_CODES | PACE_CODES


def _find_master() -> Path:
    for p in MASTER_CANDIDATES:
        if p.is_file():
            return p
    raise SystemExit("master_common.npz not found.")


def _dx_token_mask(dx_values: np.ndarray, dx_codes: np.ndarray, target: set[str]) -> np.ndarray:
    """Boolean mask for rows whose `dx` contains target code(s) with no confounders
    and no conflicting LBBB/RBBB/PACE co-label."""
    forbid = ECTOPIC_CONFOUNDERS | (ALL_CONDUCTION - target)
    hit_ids = np.array([
        i for i, raw in enumerate(dx_values)
        if (toks := {t.strip() for t in str(raw).split(",") if t.strip()})
        and (toks & target)
        and not (toks & forbid)
    ], dtype=dx_codes.dtype)
    if len(hit_ids) == 0:
        return np.zeros(len(dx_codes), dtype=bool)
    return np.isin(dx_codes, hit_ids)


def main() -> None:
    src = _find_master()
    print(f"Loading {src} ...")
    with np.load(src, allow_pickle=False, mmap_mode="r") as d:
        y_vals = d["y_values"]
        y_str = y_vals[d["y"]]
        sym_str = d["beat_sym_values"][d["beat_sym"]]
        dx_vals = d["dx_values"]
        dx_codes = d["dx"]
        ds = d["dataset"]
        sp = d["split"]
        pids = d["patient_id_values"][d["patient_id"]]

        # 1) All existing expert/confirmed beat-level rows (N/S/V/F/Q)
        base_keep = np.isin(y_str, ("N", "S", "V", "F", "Q"))
        unlab = y_str == "U"

        # 2) Clean mutually-exclusive record-level LBBB / RBBB / PACED rows
        add_l = unlab & _dx_token_mask(dx_vals, dx_codes, LBBB_CODES)
        add_r = unlab & _dx_token_mask(dx_vals, dx_codes, RBBB_CODES)
        add_q = unlab & _dx_token_mask(dx_vals, dx_codes, PACE_CODES)

        keep = base_keep | add_l | add_r | add_q
        idx = np.flatnonzero(keep)

        # Assign 7-class label string & provenance
        beat7_y = np.where(sym_str == "L", "L",
                  np.where(sym_str == "R", "R", y_str)).astype("<U1")
        beat7_y[add_l] = "L"
        beat7_y[add_r] = "R"
        beat7_y[add_q] = "Q"
        beat7_src = np.where(base_keep, "beat_or_confirmed_normal", "record_clean_conduction")

        print("\n=== Patient & Beat Diversity Summary (master_beat7_diverse.npz) ===")
        for cls in ("N", "L", "R", "S", "V", "F", "Q"):
            cm = keep & (beat7_y == cls)
            parts = []
            for s in ("fit", "val", "test"):
                ms = cm & (sp == s)
                parts.append(f"{s}: {int(ms.sum()):,} ({len(set(pids[ms]))}pt)")
            print(f"  {cls}: " + " | ".join(parts))

        out = {
            "X": np.asarray(d["X"][idx], dtype=np.float32),
            "r": np.asarray(d["r"][idx], dtype=np.int64),
            "y_beat7": beat7_y[idx],
            "provenance": beat7_src[idx],
            "dataset": np.asarray(ds[idx]),
            "split": np.asarray(sp[idx]),
            "record": np.asarray(d["record_values"][d["record"][idx]]),
            "patient_id": np.asarray(pids[idx]),
            "meta": np.array(json.dumps({
                "name": "CardioEdgeAI patient-diverse beat7 dataset (N/L/R/S/V/F/Q)",
                "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "source": str(src),
                "rows": int(len(idx)),
                "added_clean_record_rows": {
                    "L": int(add_l.sum()),
                    "R": int(add_r.sum()),
                    "Q": int(add_q.sum()),
                },
                "excluded_ectopic_confounders": sorted(ECTOPIC_CONFOUNDERS),
            })),
        }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    partial = OUT_PATH.with_name(OUT_PATH.name + ".part")
    with open(partial, "wb") as fh:
        np.savez_compressed(fh, **out)
    partial.replace(OUT_PATH)
    print(f"\nSaved -> {OUT_PATH} ({OUT_PATH.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
