"""Training-only copies of the master: Beat (N/S/V/F/Q) and balanced Rhythm (6 classes).

The full data/processed/master_common.npz is 2.7 GB (~2.87 M beats). Colab VMs
hold 12.7 GB RAM, so training reads slimmed files derived directly from the
validated master:

  1) master_train.npz  (~770k rows, y != 'U'): keeps N (incl. L/R in beat_sym),
                       S, V, F, Q — supports both 3-class (N/S/V) and
                       7-class (N/L/R/S/V/F/Q) beat training.
  2) master_rhythm.npz (~340k rows): stratified contiguous-block subset across
                       SR, AFIB, AFL, OTHER (excluding discordant duplicate
                       recordings) with valid predecessor context (has_context).

    python -I src/data/slim_master.py                      # master_train.npz
    python -I src/data/slim_master.py --rhythm             # master_rhythm.npz
    python -I src/data/slim_master.py --all                # both files
    python -I src/data/slim_master.py --refresh-rhythm     # recompute rhythm_grp in master_common.npz from raw `rhythm`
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

RHYTHM_CLASSES = ("SR", "AFIB", "AFL", "OTHER")
RHYTHM_SPLIT_CAPS = {"fit": 45_000, "val": 8_000, "test": 16_000}
RHYTHM_BLOCK_LEN = 20
RHYTHM_CONTEXT = 5
NOISE_RHYTHM_CODES = frozenset({"~", "NOISE", "ARTIFACT", "U"})
SINUS_ARRHYTHMIA_CODES = frozenset({"SA", "SARRH"})
MAX_DATASET_SHARE = 0.50  # cap any single database at 50% of a class split (when cap >= 500)


def _rhythm_group_for_training(raw_s: str) -> str:
    """Clean rhythm label mapping for master_rhythm.npz training:
    - Pure noise codes ('~', 'NOISE', 'ARTIFACT') -> '' (excluded)
    - Benign sinus arrhythmia ('SA', 'SARRH') -> 'SR' (not SVT/OTHER!)
    - Everything else -> common.rhythm_group()
    """
    parts = [p.strip() for p in str(raw_s).split(",") if p.strip()]
    if not parts:
        return ""
    if all(p in NOISE_RHYTHM_CODES for p in parts):
        return ""
    cleaned = [p for p in parts if p not in NOISE_RHYTHM_CODES]
    if all(p in SINUS_ARRHYTHMIA_CODES or p in ("N", "SR", "B", "SB", "SBRAD", "T", "ST", "STACH") for p in cleaned):
        return "SR"
    return common.rhythm_group(*cleaned)


def recompute_rhythm_grp(master: dict, *, clean_for_training: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Recompute harmonised `rhythm_grp` & vocabulary from raw `rhythm`."""
    if "rhythm" not in master or "rhythm_values" not in master:
        vocab = master["rhythm_grp_values"]
        return np.asarray(master["rhythm_grp"]), np.asarray(vocab)
    r_vocab = master["rhythm_values"]
    mapper = _rhythm_group_for_training if clean_for_training else (
        lambda raw_s: common.rhythm_group(*(str(raw_s).split(","))) if str(raw_s) else ""
    )
    mapped = np.array([mapper(str(raw_s)) if str(raw_s) else "" for raw_s in r_vocab])
    new_vocab = np.array(sorted(set(mapped)), dtype=str)
    v_lookup = {s: i for i, s in enumerate(new_vocab)}
    vocab_map = np.array([v_lookup[s] for s in mapped], dtype=master["rhythm_grp"].dtype)
    return vocab_map[master["rhythm"]], new_vocab


def discordant_duplicate_records(master: dict) -> list[str]:
    """Return sorted `dataset:record` IDs for duplicate groups carrying conflicting diagnoses/rhythms."""
    info = json.loads(str(master["meta"]))
    bad: set[str] = set()
    for ds, ds_info in (info.get("datasets") or {}).items():
        rr = (ds_info or {}).get("repeated_recordings") or {}
        for group in rr.get("different_diagnoses") or []:
            for name in group:
                rec = str(name)
                bad.add(rec if ":" in rec else f"{ds}:{rec}")
    return sorted(bad)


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
    """Extract a balanced, contiguous-context rhythm subset across 4 rhythm_grp classes.

    Recomputes `rhythm_grp` from raw `rhythm` (so `SVT -> OTHER` and sinus rate codes
    -> `SR` take effect cleanly), drops discordant duplicate groups (e.g., Chapman's
    43 AFIB/AFL pairs), samples contiguous blocks of up to RHYTHM_BLOCK_LEN beats
    balanced across datasets up to `caps[split]` target beats per (split, rhythm_grp),
    and marks `has_context` so sequence models never read across block boundaries.
    """
    caps = caps or RHYTHM_SPLIT_CAPS
    rng = np.random.default_rng(SEED)

    new_codes, new_vocab = recompute_rhythm_grp(master)
    rgrp = new_vocab[new_codes]
    record = master["record"]
    rec_vocab = master.get("record_values")
    rec_str = rec_vocab[record] if rec_vocab is not None else record
    dataset = master["dataset"]
    split = master["split"]
    n = len(rgrp)

    excluded = discordant_duplicate_records(master)
    excluded_mask = np.zeros(n, dtype=bool)
    if excluded:
        bad_set = set(excluded)
        if rec_vocab is not None:
            bad_codes = np.array([i for i, v in enumerate(rec_vocab) if str(v) in bad_set], dtype=record.dtype)
            if len(bad_codes):
                excluded_mask = np.isin(record, bad_codes)
        else:
            excluded_mask = np.isin(rec_str, excluded)

    # Identify contiguous runs where record AND rhythm_grp stay constant (excluding discordant duplicates)
    same_prev = np.zeros(n, dtype=bool)
    same_prev[1:] = (record[1:] == record[:-1]) & (rgrp[1:] == rgrp[:-1]) & (split[1:] == split[:-1])
    run_starts = np.flatnonzero(~same_prev)
    run_ends = np.r_[run_starts[1:], n]

    # Collect fixed-length candidate chunks (each has up to RHYTHM_BLOCK_LEN contiguous beats)
    # Only include chunks >= RHYTHM_CONTEXT beats so sequence models have 4 predecessors.
    chunks_by_bucket: dict[tuple[str, str, str], list[tuple[int, int]]] = {}
    for rs, re_ in zip(run_starts, run_ends):
        if excluded_mask[rs]:
            continue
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

            # Round-robin across contributing datasets with per-dataset cap so no single
            # database (e.g. Chapman AFL or Challenge2017 O) dominates a class.
            ds_ptr = {k: 0 for k in ds_keys}
            ds_collected = {k: 0 for k in ds_keys}
            # Apply per-dataset cap only for real dataset sizes (>= 500) and multi-dataset classes
            ds_cap = (
                int(round(cap * MAX_DATASET_SHARE))
                if (cap >= 500 and len(ds_keys) >= 2)
                else cap
            )
            target_collected = 0
            while target_collected < cap:
                progressed = False
                for k in ds_keys:
                    if ds_collected[k] >= ds_cap:
                        continue
                    idx_ptr = ds_ptr[k]
                    if idx_ptr >= len(chunks_by_bucket[k]):
                        continue
                    cs, ce = chunks_by_bucket[k][idx_ptr]
                    ds_ptr[k] = idx_ptr + 1
                    chosen_ranges.append((cs, ce))
                    added = (ce - cs) - (RHYTHM_CONTEXT - 1)
                    ds_collected[k] += added
                    target_collected += added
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
        {**master, "rhythm_grp": new_codes, "rhythm_grp_values": new_vocab},
        keep_indices,
        "CardioEdgeAI rhythm-level dataset — balanced SR/AFIB/AFL/OTHER",
    )
    info = json.loads(str(out["meta"]))
    info["excluded_discordant_records"] = excluded
    info["rhythm_groups"] = common.RHYTHM_GROUPS
    info["rhythm_cleaning"] = {
        "excluded_noise_codes": sorted(NOISE_RHYTHM_CODES),
        "sinus_arrhythmia_to_sr": sorted(SINUS_ARRHYTHMIA_CODES),
        "max_dataset_share": MAX_DATASET_SHARE,
    }
    out["meta"] = np.array(json.dumps(info, ensure_ascii=False))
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


def refresh_master_rhythm() -> None:
    """Recompute `rhythm_grp` and `rhythm_grp_values` in `data/processed/master_common.npz` in place."""
    from src.config import MASTER_DATASET_PATH
    with np.load(MASTER_DATASET_PATH, allow_pickle=False) as d:
        data = {k: d[k] for k in d.files}
    new_codes, new_vocab = recompute_rhythm_grp(data)
    info = json.loads(str(data["meta"]))
    info["rhythm_groups"] = common.RHYTHM_GROUPS
    data["rhythm_grp"] = new_codes
    data["rhythm_grp_values"] = new_vocab
    data["meta"] = np.array(json.dumps(info, ensure_ascii=False))
    _atomic_save(MASTER_DATASET_PATH, data)
    print(f"refreshed rhythm_grp in {MASTER_DATASET_PATH}: {list(new_vocab)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=None, help=f"beat output path (default: {DEFAULT_OUT})")
    parser.add_argument("--rhythm-out", type=Path, default=None, help=f"rhythm output path (default: {DEFAULT_RHYTHM_OUT})")
    parser.add_argument("--rhythm", action="store_true", help="write master_rhythm.npz instead of master_train.npz")
    parser.add_argument("--all", action="store_true", help="write both master_train.npz and master_rhythm.npz")
    parser.add_argument("--refresh-rhythm", action="store_true",
                        help="recompute rhythm_grp in master_common.npz from raw rhythm column first")
    args = parser.parse_args()

    if args.refresh_rhythm:
        refresh_master_rhythm()
    master = common.load_master(mmap_x=True)
    if args.all or (not args.rhythm and not args.refresh_rhythm):
        build_beat_copy(master, args.out or DEFAULT_OUT)
    if args.all or args.rhythm:
        rhy_target = args.rhythm_out or DEFAULT_RHYTHM_OUT
        build_rhythm_copy(master, rhy_target)


if __name__ == "__main__":
    main()
