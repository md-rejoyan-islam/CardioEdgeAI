"""Training-only copies of the master: Beat (N/S/V/F/Q) and balanced Rhythm (6 classes).

The full data/processed/master_common.npz is 2.7 GB (~2.87 M beats). Colab VMs
hold 12.7 GB RAM, so training reads slimmed files derived directly from the
validated master:

  1) master_train.npz  (~770k rows, y != 'U'): keeps N (incl. L/R in beat_sym),
                       S, V, F, Q — supports both 3-class (N/S/V) and
                       7-class (N/L/R/S/V/F/Q) beat training.
  2) master_rhythm.npz (~360k rows): stratified contiguous-block subset across
                       SR, AFIB, AFL, BRADY, TACHY, OTHER with valid
                       predecessor context (has_context).

    python -I src/data/slim_master.py                      # master_train.npz
    python -I src/data/slim_master.py --rhythm             # master_rhythm.npz
    python -I src/data/slim_master.py --all                # both files
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import DATA_CACHE_DIR, DATA_PROCESSED_DIR, SEED  # noqa: E402
from src.data import common  # noqa: E402

DEFAULT_OUT = DATA_CACHE_DIR.parent / "colab" / "master_train.npz"
DEFAULT_RHYTHM_OUT = DATA_CACHE_DIR.parent / "colab" / "master_rhythm.npz"
LOCAL_RHYTHM_OUT = DATA_PROCESSED_DIR / "master_rhythm.npz"

RHYTHM_CLASSES = ("SR", "AFIB", "AFL", "BRADY", "TACHY", "OTHER")
RHYTHM_SPLIT_CAPS = {"fit": 45_000, "val": 6_000, "test": 12_000}
RHYTHM_BLOCK_LEN = 20
RHYTHM_CONTEXT = 5


def _slice_master(master: dict, keep_indices: np.ndarray, desc: str) -> dict:
    """Slice all per-beat columns of `master` at sorted `keep_indices`, preserving vocabularies."""
    out = {}
    for key, value in master.items():
        if key == "meta" or key.endswith("_values") or key == "classes":
            out[key] = value
        else:
            out[key] = np.asarray(value[keep_indices])
    info = json.loads(str(master["meta"]))
    info["derived_from"] = {
        "file": "data/processed/master_common.npz",
        "name": info.get("name"),
        "rows": info.get("rows"),
        "created_utc": info.get("created_utc"),
    }
    info["name"] = desc
    info["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    info["rows"] = int(len(keep_indices))
    out["meta"] = np.array(json.dumps(info, ensure_ascii=False))
    return out


def slim(master: dict, classes=("N", "S", "V", "F", "Q")) -> dict:
    """Restrict master to labelled beat classes (N/S/V/F/Q; L/R preserved via beat_sym)."""
    keep = np.isin(master["y_values"][master["y"]], classes)
    idx = np.flatnonzero(keep)
    return _slice_master(
        master, idx,
        "CardioEdgeAI common beat-level dataset — N / L / R / S / V / F / Q training copy",
    )


def slim_rhythm(master: dict, caps: dict = None) -> dict:
    """Extract a balanced, contiguous-context rhythm subset across 6 rhythm_grp classes.

    Samples contiguous blocks of up to RHYTHM_BLOCK_LEN beats (balanced across datasets)
    up to `caps[split]` target beats per (split, rhythm_grp). Marks `has_context` so
    sequence models never read across separated blocks from the same recording.
    """
    caps = caps or RHYTHM_SPLIT_CAPS
    rng = np.random.default_rng(SEED)

    rgrp = master["rhythm_grp_values"][master["rhythm_grp"]]
    record = master["record"]
    dataset = master["dataset"]
    split = master["split"]
    n = len(rgrp)

    # Identify contiguous runs where record AND rhythm_grp stay constant
    same_prev = np.zeros(n, dtype=bool)
    same_prev[1:] = (record[1:] == record[:-1]) & (rgrp[1:] == rgrp[:-1]) & (split[1:] == split[:-1])
    run_starts = np.flatnonzero(~same_prev)
    run_ends = np.r_[run_starts[1:], n]

    # Collect fixed-length candidate chunks (each has up to RHYTHM_BLOCK_LEN contiguous beats)
    # Only include chunks >= RHYTHM_CONTEXT beats so sequence models have 4 predecessors.
    chunks_by_bucket: dict[tuple[str, str, str], list[tuple[int, int]]] = {}
    for rs, re_ in zip(run_starts, run_ends):
        grp = str(rgrp[rs])
        if grp not in RHYTHM_CLASSES:
            continue
        sp = str(split[rs])
        ds = str(dataset[rs])
        for cs in range(int(rs), int(re_), RHYTHM_BLOCK_LEN):
            ce = min(cs + RHYTHM_BLOCK_LEN, int(re_))
            if ce - cs >= RHYTHM_CONTEXT:
                chunks_by_bucket.setdefault((sp, grp, ds), []).append((cs, ce))

    chosen_ranges: list[tuple[int, int]] = []
    for sp, cap in caps.items():
        for grp in RHYTHM_CLASSES:
            ds_keys = sorted(k for k in chunks_by_bucket if k[0] == sp and k[1] == grp)
            if not ds_keys:
                continue
            for k in ds_keys:
                arr = chunks_by_bucket[k]
                perm = rng.permutation(len(arr))
                chunks_by_bucket[k] = [arr[int(i)] for i in perm]

            # Round-robin across contributing datasets so no single database dominates
            ds_ptr = {k: 0 for k in ds_keys}
            target_collected = 0
            while target_collected < cap:
                progressed = False
                for k in ds_keys:
                    idx_ptr = ds_ptr[k]
                    if idx_ptr >= len(chunks_by_bucket[k]):
                        continue
                    cs, ce = chunks_by_bucket[k][idx_ptr]
                    ds_ptr[k] = idx_ptr + 1
                    chosen_ranges.append((cs, ce))
                    target_collected += (ce - cs) - (RHYTHM_CONTEXT - 1)
                    progressed = True
                    if target_collected >= cap:
                        break
                if not progressed:
                    break

    chosen_ranges.sort()
    indices_parts = []
    has_ctx_parts = []
    for cs, ce in chosen_ranges:
        length = ce - cs
        indices_parts.append(np.arange(cs, ce, dtype=np.int64))
        hc = np.zeros(length, dtype=bool)
        hc[RHYTHM_CONTEXT - 1:] = True
        has_ctx_parts.append(hc)

    keep_indices = np.concatenate(indices_parts)
    has_context = np.concatenate(has_ctx_parts)
    out = _slice_master(
        master, keep_indices,
        "CardioEdgeAI rhythm-level dataset — balanced SR/AFIB/AFL/BRADY/TACHY/OTHER",
    )
    out["has_context"] = has_context
    return out


def _atomic_save(target: Path, out: dict) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    with open(partial, "wb") as fh:
        np.savez_compressed(fh, **out)
    partial.replace(target)


def build_beat_copy(master: dict, target: Path) -> None:
    letters = master["y_values"][master["y"]]
    classes = ("N", "S", "V", "F", "Q")
    expected = {cls: int((letters == cls).sum()) for cls in classes}
    out = slim(master, classes=classes)
    _atomic_save(target, out)
    with np.load(target, allow_pickle=False) as written:
        kept = written["y_values"][written["y"]]
        found = {cls: int((kept == cls).sum()) for cls in classes}
        assert found == expected and len(kept) == len(written["X"]), (found, expected)
        per_split = {str(name): int((written["split"] == name).sum()) for name in common.SPLITS}
    print(f"wrote {target} ({target.stat().st_size / 1024 ** 2:,.0f} MB): "
          + ", ".join(f"{cls} {n:,}" for cls, n in expected.items())
          + f" — {len(letters):,} beats of the master, {sum(expected.values()):,} kept; "
          + " ".join(f"{name} {count:,}" for name, count in per_split.items()))


def build_rhythm_copy(master: dict, target: Path) -> None:
    out = slim_rhythm(master)
    _atomic_save(target, out)
    with np.load(target, allow_pickle=False) as written:
        grp = written["rhythm_grp_values"][written["rhythm_grp"]]
        hc = written["has_context"]
        counts = {c: int(((grp == c) & hc).sum()) for c in RHYTHM_CLASSES}
        per_split = {str(name): int(((written["split"] == name) & hc).sum()) for name in common.SPLITS}
    print(f"wrote {target} ({target.stat().st_size / 1024 ** 2:,.0f} MB): "
          + ", ".join(f"{c} {n:,}" for c, n in counts.items())
          + f" — {len(grp):,} total rows ({int(hc.sum()):,} target beats with context); "
          + " ".join(f"{name} {count:,}" for name, count in per_split.items()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=None, help=f"beat output path (default: {DEFAULT_OUT})")
    parser.add_argument("--rhythm-out", type=Path, default=None, help=f"rhythm output path (default: {DEFAULT_RHYTHM_OUT})")
    parser.add_argument("--rhythm", action="store_true", help="write master_rhythm.npz instead of master_train.npz")
    parser.add_argument("--all", action="store_true", help="write both master_train.npz and master_rhythm.npz")
    args = parser.parse_args()

    master = common.load_master(mmap_x=True)
    if args.all or not args.rhythm:
        build_beat_copy(master, args.out or DEFAULT_OUT)
    if args.all or args.rhythm:
        rhy_target = args.rhythm_out or DEFAULT_RHYTHM_OUT
        build_rhythm_copy(master, rhy_target)


if __name__ == "__main__":
    main()
