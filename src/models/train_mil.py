"""Weakly-supervised Attention Multiple-Instance Learning (MIL) on record-level 'U' beats.

Uses unlabelled ('U') beats from PTB-XL, Chapman, and CPSC 2018 inside
`data/processed/master_common.npz` grouped into fixed bags of K beats per
recording, predicting multi-label record-level diagnoses [LBBB, RBBB, PAC, PVC]
without injecting record-level label noise onto individual beat windows.

Architecture:
  - Shared compact Conv2D(1,k) + RR instance encoder -> d=32 embedding per beat
  - Gated attention pooling weights alpha_i over non-padded instances in the bag
  - Multi-label sigmoid classification head for [LBBB, RBBB, PAC, PVC]

Usage:
    python -I src/models/train_mil.py
    python -I src/models/train_mil.py --epochs 12 --bag-size 16
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.config import MODELS_DIR, SEED  # noqa: E402
from src.models.cnn import rr_feature_matrix  # noqa: E402

MIL_CLASSES = ("LBBB", "RBBB", "PAC", "PVC")
MIL_TARGETS = {
    "LBBB": {"CLBBB", "ILBBB", "164909002"},
    "RBBB": {"CRBBB", "IRBBB", "59118001", "713427006", "713426002"},
    "PAC": {"PAC", "284470004"},
    "PVC": {"PVC", "164884008", "427172004"},
}
MIL_DATASETS = ("ptbxl", "chapman", "cpsc2018")
DEFAULT_BAG_SIZE = 16
OUT_DIR = MODELS_DIR / "mil_models"


def build_mil_bags(master: dict, bag_size: int = DEFAULT_BAG_SIZE,
                   max_neg_per_split: dict | None = None, seed: int = SEED) -> dict:
    """Group PTB-XL/Chapman/CPSC records into fixed-size beat bags + multi-label Y."""
    rng = np.random.default_rng(seed)
    max_neg_per_split = max_neg_per_split or {"fit": 4000, "val": 800, "test": 1200}

    ds = master["dataset"]
    rec = master["record"]
    split = master["split"]
    y_str = master["y_values"][master["y"]]
    dx_str = master["dx_values"][master["dx"]]

    in_scope = np.isin(ds, MIL_DATASETS)
    first_idx = np.flatnonzero(np.r_[True, rec[1:] != rec[:-1]] & in_scope)
    end_idx_all = np.r_[np.flatnonzero(np.r_[True, rec[1:] != rec[:-1]])[1:], len(rec)]
    rec_start_all = np.flatnonzero(np.r_[True, rec[1:] != rec[:-1]])
    end_lookup = dict(zip(rec_start_all.tolist(), end_idx_all.tolist()))

    selected_recs: list[tuple[int, int, str, np.ndarray]] = []
    neg_candidates: dict[str, list[tuple[int, int, str, np.ndarray]]] = {"fit": [], "val": [], "test": []}

    for s_idx in first_idx:
        e_idx = end_lookup[int(s_idx)]
        toks = set(str(dx_str[s_idx]).split(","))
        label_vec = np.array([1.0 if (toks & MIL_TARGETS[c]) else 0.0 for c in MIL_CLASSES], dtype=np.float32)
        sp = str(split[s_idx])
        if sp not in ("fit", "val", "test"):
            continue
        if label_vec.sum() > 0:
            selected_recs.append((int(s_idx), int(e_idx), sp, label_vec))
        elif str(y_str[s_idx]) == "N":
            neg_candidates[sp].append((int(s_idx), int(e_idx), sp, label_vec))

    for sp, cands in neg_candidates.items():
        cap = max_neg_per_split.get(sp, len(cands))
        if len(cands) > cap:
            chosen = rng.choice(len(cands), size=cap, replace=False)
            selected_recs.extend(cands[int(i)] for i in chosen)
        else:
            selected_recs.extend(cands)

    bags = {sp: {"X": [], "RR": [], "M": [], "Y": [], "y_beat": []} for sp in ("fit", "val", "test")}
    X_mmap = master["X"]
    r_arr = master["r"]

    # Group contiguous selected indices for batched RR computation per split
    for s_idx, e_idx, sp, label_vec in selected_recs:
        length = e_idx - s_idx
        take = min(length, bag_size)
        rows = np.linspace(s_idx, e_idx - 1, take, dtype=np.int64) if length > bag_size else np.arange(s_idx, e_idx, dtype=np.int64)
        rr_rec = rr_feature_matrix(r_arr[rows], np.zeros(len(rows), dtype=np.int32))
        xb = np.zeros((bag_size, 360, 1), dtype=np.float32)
        rrb = np.zeros((bag_size, 4), dtype=np.float32)
        mb = np.zeros((bag_size,), dtype=np.float32)
        xb[:take, :, 0] = np.asarray(X_mmap[rows], dtype=np.float32)
        rrb[:take] = rr_rec
        mb[:take] = 1.0

        bags[sp]["X"].append(xb)
        bags[sp]["RR"].append(rrb)
        bags[sp]["M"].append(mb)
        bags[sp]["Y"].append(label_vec)

    out = {}
    for sp, d in bags.items():
        if not d["Y"]:
            continue
        X_sp = np.stack(d["X"])
        RR_sp = np.stack(d["RR"])
        M_sp = np.stack(d["M"])
        Y_sp = np.stack(d["Y"])
        perm = rng.permutation(len(Y_sp))
        out[sp] = {"X": X_sp[perm], "RR": RR_sp[perm], "M": M_sp[perm], "Y": Y_sp[perm]}
    return out


def build_attention_mil_model(bag_size: int = DEFAULT_BAG_SIZE, n_classes: int = len(MIL_CLASSES)):
    """Build compact Gated-Attention MIL neural network using pure serializable Keras layers."""
    import keras
    from keras import layers as L

    bags_x = keras.Input((bag_size, 360, 1), name="bags_x")
    bags_rr = keras.Input((bag_size, 4), name="bags_rr")
    bags_mask = keras.Input((bag_size,), name="bags_mask")

    # Pack each beat window (360) + RR (4) -> (bag_size, 364) so TimeDistributed works without Lambda
    packed = L.Concatenate(axis=-1)([L.Reshape((bag_size, 360))(bags_x), bags_rr])

    # Instance encoder operating on packed (364,) beat + RR features
    inst_in = keras.Input((364,))
    seq_in = L.Reshape((364, 1))(inst_in)
    b_in = L.Cropping1D((0, 4))(seq_in)
    r_in = L.Reshape((4,))(L.Cropping1D((360, 0))(seq_in))
    z = L.Reshape((1, 360, 1))(b_in)
    z = L.Conv2D(16, (1, 7), padding="same", activation="relu")(z)
    z = L.MaxPooling2D((1, 3))(z)
    z = L.Conv2D(24, (1, 5), padding="same", activation="relu")(z)
    z = L.MaxPooling2D((1, 3))(z)
    z = L.Conv2D(32, (1, 5), padding="same", activation="relu")(z)
    z = L.GlobalAveragePooling2D()(z)
    r_emb = L.Dense(8, activation="relu")(r_in)
    inst_emb = L.Dense(32, activation="relu")(L.Concatenate()([z, r_emb]))
    encoder = keras.Model(inst_in, inst_emb, name="beat_encoder")

    h = L.TimeDistributed(encoder, name="encode_bag")(packed)

    # Masked gated attention pooling without Lambda: mask=1 -> 0.0 bias, mask=0 -> -1e9 bias
    att_v = L.Dense(16, activation="tanh")(h)
    att_logits = L.Reshape((bag_size,))(L.Dense(1)(att_v))
    mask_bias = L.Rescaling(1e9, offset=-1e9)(bags_mask)
    alpha = L.Softmax(axis=1, name="attention_weights")(L.Add()([att_logits, mask_bias]))
    bag_repr = L.Dot(axes=(1, 1))([alpha, h])
    logits_out = L.Dense(n_classes, activation="sigmoid", name="bag_probs")(bag_repr)

    model = keras.Model([bags_x, bags_rr, bags_mask], logits_out, name="AttentionMIL")
    att_model = keras.Model([bags_x, bags_rr, bags_mask], alpha, name="AttentionInspector")
    return model, att_model


def _evaluate_bags(y_true: np.ndarray, probs: np.ndarray, thresholds: np.ndarray | None = None) -> dict:
    """Compute per-class AUROC, F1, Macro-F1, and Macro-AUROC cleanly."""
    from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score

    k = y_true.shape[1]
    if thresholds is None:
        thresholds = np.empty(k, dtype=np.float32)
        grid = np.linspace(0.15, 0.85, 29)
        for c in range(k):
            best_t, best_f = 0.5, -1.0
            for t in grid:
                f = f1_score(y_true[:, c], (probs[:, c] >= t).astype(int), zero_division=0)
                if f > best_f:
                    best_f, best_t = f, float(t)
            thresholds[c] = best_t

    per_class = {}
    aurocs, f1s = [], []
    for c, cls in enumerate(MIL_CLASSES):
        yt = y_true[:, c].astype(int)
        yp = (probs[:, c] >= thresholds[c]).astype(int)
        auc = float(roc_auc_score(yt, probs[:, c])) if len(np.unique(yt)) == 2 else float("nan")
        f1 = float(f1_score(yt, yp, zero_division=0))
        per_class[cls] = {
            "positives": int(yt.sum()),
            "threshold": round(float(thresholds[c]), 3),
            "auroc": round(auc, 4) if np.isfinite(auc) else None,
            "precision": round(float(precision_score(yt, yp, zero_division=0)), 4),
            "recall": round(float(recall_score(yt, yp, zero_division=0)), 4),
            "f1": round(f1, 4),
        }
        if np.isfinite(auc):
            aurocs.append(auc)
        f1s.append(f1)

    return {
        "records": int(len(y_true)),
        "macro_auroc": round(float(np.mean(aurocs)), 4) if aurocs else None,
        "macro_f1": round(float(np.mean(f1s)), 4),
        "per_class": per_class,
        "thresholds": [round(float(t), 3) for t in thresholds],
    }


def parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bag-size", type=int, default=DEFAULT_BAG_SIZE, help="Max beats per recording bag (default: 16)")
    p.add_argument("--epochs", type=int, default=15, help="Max epochs (default: 15)")
    p.add_argument("--batch-size", type=int, default=64, help="Batch size (default: 64)")
    p.add_argument("--out", default=str(OUT_DIR / "mil_report.json"), help="Output report JSON path")
    return p.parse_args()


def main() -> None:
    import os
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
    import tensorflow as tf
    from tensorflow import keras
    from src.data import common  # noqa: E402

    args = parse()
    tf.keras.utils.set_random_seed(SEED)
    master = common.load_master(mmap_x=True)
    bags = build_mil_bags(master, bag_size=args.bag_size)
    for sp, d in bags.items():
        pos_str = " ".join(f"{c}={int(d['Y'][:, i].sum())}" for i, c in enumerate(MIL_CLASSES))
        print(f"MIL {sp:5s}: {len(d['Y']):,} bags | {pos_str}")

    model, att_model = build_attention_mil_model(bag_size=args.bag_size)
    y_fit = bags["fit"]["Y"]
    pos_counts = np.maximum(y_fit.sum(axis=0), 1.0)
    neg_counts = np.maximum(len(y_fit) - pos_counts, 1.0)
    pos_w = np.clip(neg_counts / pos_counts, 1.0, 12.0).astype(np.float32)

    def weighted_bce(yt, yp):
        yp_c = keras.ops.clip(yp, 1e-7, 1.0 - 1e-7)
        loss = -(pos_w * yt * keras.ops.log(yp_c) + (1.0 - yt) * keras.ops.log(1.0 - yp_c))
        return keras.ops.mean(loss, axis=-1)

    model.compile(optimizer=keras.optimizers.Adam(1e-3), loss=weighted_bce)
    cb = [
        keras.callbacks.EarlyStopping(monitor="val_loss", patience=4, restore_best_weights=True),
        keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=2),
    ]
    hist = model.fit(
        [bags["fit"]["X"], bags["fit"]["RR"], bags["fit"]["M"]], y_fit,
        validation_data=([bags["val"]["X"], bags["val"]["RR"], bags["val"]["M"]], bags["val"]["Y"]),
        epochs=args.epochs, batch_size=args.batch_size, callbacks=cb, verbose=2,
    )

    val_probs = model.predict([bags["val"]["X"], bags["val"]["RR"], bags["val"]["M"]], batch_size=128, verbose=0)
    val_metrics = _evaluate_bags(bags["val"]["Y"], val_probs)
    thresh = np.array(val_metrics["thresholds"], dtype=np.float32)

    test_probs = model.predict([bags["test"]["X"], bags["test"]["RR"], bags["test"]["M"]], batch_size=128, verbose=0)
    test_metrics = _evaluate_bags(bags["test"]["Y"], test_probs, thresholds=thresh)

    att_test = att_model.predict([bags["test"]["X"], bags["test"]["RR"], bags["test"]["M"]], batch_size=128, verbose=0)
    # Peak-to-mean attention contrast over positive PVC vs normal bags
    pvc_pos = bags["test"]["Y"][:, MIL_CLASSES.index("PVC")] == 1
    att_contrast = float(np.mean(np.max(att_test[pvc_pos], axis=1) * np.maximum(bags["test"]["M"][pvc_pos].sum(axis=1), 1.0))) if np.any(pvc_pos) else 1.0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    model.save(OUT_DIR / "mil_attention.keras")
    model.save_weights(OUT_DIR / "mil_attention.weights.h5")

    report = {
        "datasets": list(MIL_DATASETS),
        "classes": list(MIL_CLASSES),
        "bag_size": args.bag_size,
        "epochs_run": len(hist.history["loss"]),
        "pvc_bag_attention_concentration": round(att_contrast, 3),
        "val": val_metrics,
        "test": test_metrics,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"MIL test: macro-AUROC={test_metrics['macro_auroc']}, macro-F1={test_metrics['macro_f1']} -> {out_path}")
    for c, cls in enumerate(MIL_CLASSES):
        m = test_metrics["per_class"][cls]
        print(f"  {cls:5s}: pos={m['positives']:4d} AUROC={m['auroc']} F1={m['f1']} (P={m['precision']}, R={m['recall']})")


if __name__ == "__main__":
    main()
