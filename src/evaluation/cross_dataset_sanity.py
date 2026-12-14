"""Cross-dataset sanity check of data/processed/master_common.npz.

The v1 logistic-regression baseline has only ever seen MIT-BIH DS1. Shown the
N beats of the other databases — confirmed-normal beats of record-level
databases, expert-labelled normal beats of SVDB and INCART — it should mostly
call them N, if the conversion (lead, polarity, resampling, filter, per-record
normalisation, window centring) produced windows of the kind it was trained
on. A wrong lead or a mis-centred window would show up as S or V. MIT-BIH DS2
is printed first as the in-domain reference: it is lower because several DS2
records are noisy Holter recordings. The bundle branch block beats of INCART
(symbol R) are printed on their own line: the baseline was trained on the L
and R beats of DS1 only. INCART's per-patient split put the two records that
hold them (I16, I17) in the val split, which no model trains on, so that line
reads the val and test splits together.

Run after src/data/build_master.py:
    python src/evaluation/cross_dataset_sanity.py
"""
import sys
import time
from pathlib import Path

import joblib
import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import MODELS_DIR  # noqa: E402
from src.data import common  # noqa: E402
from src.features.classical import morphology_features, rr_features  # noqa: E402

# (label, datasets, splits read, beat symbols shown or None for every N beat)
SOURCES = (
    ("MIT-BIH DS2 (in-domain)", ("mitdb",), ("test",), None),
    ("PTB-XL, strat_fold 9-10", ("ptbxl",), ("test",), None),
    ("Chapman, test split", ("chapman",), ("test",), None),
    ("CPSC 2018, test split", ("cpsc2018",), ("test",), None),
    ("Challenge 2017, test split", ("challenge2017",), ("test",), None),
    ("SVDB, test split", ("svdb",), ("test",), None),
    ("INCART, test split", ("incartdb",), ("test",), ("N",)),
    ("INCART, val + test, RBBB beats", ("incartdb",), ("val", "test"), ("R",)),
)


def main() -> None:
    saved = joblib.load(MODELS_DIR / "phase3_logistic.joblib")
    model, scaler = saved["model"], saved["scaler"]

    def predict(**selection) -> tuple:
        sub = common.select(master, **selection)
        features = np.column_stack([rr_features(sub["r"], sub["record"]),
                                    morphology_features(sub["X"].astype(np.float64))])
        features = np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0)
        return model.predict(scaler.transform(features)), sub["beat_sym"]

    t0 = time.time()
    master = common.load_master(mmap_x=True)
    print(f"master loaded in {time.time() - t0:.1f} s")
    print("Logistic Regression trained on MIT-BIH DS1 alone — true N beats of each test set")
    print(f"  {'source':34s} {'N beats':>9s} {'called N':>9s} {'S':>6s} {'V':>6s}")
    for label, datasets, splits, symbols in SOURCES:
        prediction, beat_sym = predict(datasets=datasets, splits=splits, classes=("N",))
        if symbols is not None:
            prediction = prediction[np.isin(beat_sym, symbols)]
        if len(prediction) == 0:
            print(f"  {label:34s} {'no beats':>9s}")
            continue
        share = {c: np.mean(prediction == c) for c in ("N", "S", "V")}
        print(f"  {label:34s} {len(prediction):>9,} {share['N']:>9.1%} "
              f"{share['S']:>6.1%} {share['V']:>6.1%}")
    print("and, as a reminder of the baseline, the S / V beats of MIT-BIH DS2:")
    for cls in ("S", "V"):
        prediction, _ = predict(datasets=("mitdb",), splits=("test",), classes=(cls,))
        print(f"  true {cls}: {np.mean(prediction == cls):.1%} recalled")


if __name__ == "__main__":
    main()
