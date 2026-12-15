"""Write docs/COMMON_MODELS.md — the ten-model comparison on the common
dataset — from the records in docs/common_results/:

    train_common_nn.py          models 5-10 and the distilled student
    train_common_classical.py   models 1-4
    tflm_arena.py               what TFLite Micro really needs for each model

    python src/evaluation/common_report.py                # writes docs/COMMON_MODELS.md
    python src/evaluation/common_report.py --out /tmp/x.md  # anywhere else

A record made before the eight-database build has no scores for tests C and
D; the tables show a dash there. Training runs kept apart with --tag are
listed in the last section.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))

from src.data import common  # noqa: E402
from src.models import common_data  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "models" / "optimized_models" / "reports"
TRAINED_DIR = ROOT / "models" / "trained_models"
KB = 1024

ORDER = [("1", "01"), ("2", "02"), ("3x", "03"), ("3l", "03"), ("4l", "04"), ("4r", "04"),
         ("5", "05"), ("6", "06"), ("7", "07"), ("8", "08"), ("9", "09"), ("10", "10"),
         ("10kd", "10 · student")]
NEURAL = ("5", "6", "7", "8", "9", "10", "10kd")
CLASSICAL = ("1", "2", "3x", "3l", "4l", "4r")
FEATURES = "35 features"
# left as it was on the first build, by choice: it has no record on this one
SKIPPED = {"5": "1D CNN, morphology only — the ablation of v1, rejected there"}
READS = {"1": FEATURES, "2": FEATURES, "3x": FEATURES, "3l": FEATURES, "4l": FEATURES,
         "4r": FEATURES + " — trained on a 20,000-beat stratified sample", "5": "the beat window",
         "6": "beat window + 4 RR", "7": "beat window + 4 RR", "8": "beat window + 4 RR",
         "9": f"{common_data.CONTEXT} beat windows + 4 RR",
         "10": f"{common_data.CONTEXT} beat windows + 4 RR", "10kd": "beat window + 4 RR"}
V1 = {"1": "Logistic Regression (RR+morphology)", "2": "Random Forest (RR+morphology)",
      "5": "1D CNN (13k params)", "6": "TFLite INT8 (quantized)"}

# board: name, SRAM bytes, flash bytes, SRAM the system takes, flash the firmware takes
BOARDS = [
    ("ESP32-S3", 512 * KB, 16 * 1024 * KB, 100 * KB, 1000 * KB),
    ("ESP32-WROOM-32", 520 * KB, 4 * 1024 * KB, 100 * KB, 1000 * KB),
    ("ESP32-C3", 400 * KB, 4 * 1024 * KB, 100 * KB, 1000 * KB),
    ("STM32F411", 128 * KB, 512 * KB, 16 * KB, 200 * KB),
    ("RP2040", 264 * KB, 2 * 1024 * KB, 16 * KB, 200 * KB),
]
SIGNAL_BUFFER = int(14.4 * KB)      # the firmware's rolling 10 s signal buffer


def load(name: str):
    """One result file, or None where there is none — and where the run
    belongs to the 7-class or the rhythm task: those are comparisons of their
    own (tests/test_common_tasks.py), not runs of this one."""
    if "_" in name and name.split("_", 1)[0] in dict(ORDER):
        key, tag = name.split("_", 1)
        direct = TRAINED_DIR / tag / key / f"{name}.json"
    elif name in dict(ORDER):
        direct = TRAINED_DIR / name / f"{name}.json"
    else:
        direct = None
    path = direct if direct is not None and direct.exists() else RESULTS_DIR / f"{name}.json"
    if not path.exists():
        return None
    result = json.loads(path.read_text(encoding="utf-8"))
    return result if not isinstance(result, dict) or result.get("task", "beat") == "beat" else None


def tags() -> list:
    """The tags of the runs kept apart with --tag that models/trained_models/ or docs/common_results/ holds —
    the 7-class task's (beat7, beat7_aug, ...) left out: its runs are no runs of the 3-class comparison."""
    found = {path.stem.split("_", 1)[1] for path in RESULTS_DIR.glob("*_*.json")
             if path.stem.split("_", 1)[0] in dict(ORDER) and "_" in path.stem and "beat7" not in path.stem}
    if TRAINED_DIR.is_dir():
        for p in TRAINED_DIR.iterdir():
            if p.is_dir() and p.name not in dict(ORDER) and p.name != "smoke" and not p.name.startswith("beat7"):
                if any(p.rglob("*.json")):
                    found.add(p.name)
    return sorted(found)


def stopped(training: dict) -> str:
    """What chose the epoch a network keeps; — for a classical model, which
    has no epoch."""
    if "best_epoch" not in training:
        return "—"
    on = "validation macro-F1" if training.get("stopped_on") == "val_macro_f1" else "validation accuracy"
    return f"{on} ({training.get('val_beats', 0):,} beats)"


def kb(value) -> str:
    if value is None:
        return "—"
    if value < KB:
        return f"{value:,} B"
    return f"{value / KB:,.1f} KB" if value < 1024 * KB else f"{value / 1024 / KB:,.2f} MB"


def pct(value) -> str:
    return "—" if value is None else f"{100 * value:.1f} %"


def f3(value) -> str:
    return "—" if value is None else f"{value:.3f}"


def arrow(before: dict, after: dict, kind: str, test: str = "mitbih") -> str:
    """before → **after** for one metric of one test set."""
    show = pct if kind == "accuracy" else f3
    one = before["accuracy"][test][kind] if before and "accuracy" in before else None
    two = after["accuracy"][test][kind] if after and "accuracy" in after else None
    return f"{show(one)} → **{show(two)}**"


def measured(block: dict) -> bool:
    return bool(block) and "accuracy" in block


def stages(key: str, record: dict) -> tuple:
    """(before, after) blocks of a model. The random forest's "after" is the
    port of its small forest, so a second before-block exists for that."""
    if record is None:
        return None, None
    return record.get("small", {}).get("before", record.get("before")), record.get("after")


def needs(key: str, record: dict, tflm: dict) -> tuple:
    """(RAM bytes, flash bytes, note) of an optimized model."""
    after = record.get("after", {})
    if "size_bytes" not in after:
        return None, None, after.get("error", "not converted")
    if key not in NEURAL:
        return after["ram_bytes"], after["size_bytes"], "plain C, no runtime"
    real = (tflm or {}).get("models", {}).get(key, {}).get("int8", {})
    if real.get("arena"):
        note = f"arena {kb(real['arena'])}, measured"
        if not real.get("runs"):
            note += " — does not run: " + ", ".join(real.get("unsupported") or ["allocation failed"])
        return real["arena"], after["size_bytes"], note
    return after["arena_estimate"], after["size_bytes"], f"arena ≈ {kb(after['arena_estimate'])}, estimated"


def fits(ram: int, flash: int, board: tuple) -> str:
    """✅ a quarter of the SRAM to spare · 🟡 fits, little to spare · ❌ does not fit."""
    _, sram, rom, system, firmware = board
    if ram + SIGNAL_BUFFER + system > sram or flash + firmware > rom:
        return "❌"
    return "✅" if ram + SIGNAL_BUFFER + system <= 0.75 * sram else "🟡"


ORIGINS = {"fit": "MIT-BIH DS1 + confirmed-normal PTB-XL / Chapman + expert-labelled SVDB / INCART",
           "val": "MIT-BIH DS1, records 215 / 220 / 223 / 230",
           "mitbih": "MIT-BIH test records (DS2 + 102, 104, 107, 217)",
           "common": "test A + PTB-XL / Chapman confirmed-normal test beats",
           "svdb_incart": "SVDB + INCART test records, expert labels",
           "cpsc_challenge": "CPSC 2018 + Challenge 2017 confirmed-normal test beats"}


def sets() -> list:
    """Rows of the training / validation / test table."""
    beats = common_data.load_beats(rr=False)
    y = beats["y"]
    rows = []
    for name, mask in common_data.masks(beats, extra=True).items():
        counts = np.bincount(y[mask], minlength=len(common_data.CLASSES))
        rows.append((common_data.TEST_LABELS[name], int(mask.sum()), counts.tolist(), ORIGINS[name]))
    return rows


def later(before: dict, after: dict, test: str, kind: str) -> str:
    """before → **after** on a test set; — for a record of the four-database
    build, which was not scored on tests C and D."""
    if not (before and after and test in before.get("accuracy", {}) and test in after.get("accuracy", {})):
        return "—"
    return arrow(before, after, kind, test)


def main() -> None:
    records = {key: load(key) for key, _ in ORDER}
    v1_path = ROOT / "docs" / "results.json"
    tflm = load("tflm")
    v1 = json.loads(v1_path.read_text(encoding="utf-8")) if v1_path.is_file() else {}
    master = common.load_master(mmap_x=True)
    letters = master["y_values"][master["y"]]
    counts = {cls: int((letters == cls).sum()) for cls in "NSVFQU"}
    done = [key for key, _ in ORDER if records[key] is not None]
    rows = sets()
    add = (out := []).append

    add("<!-- Generated by src/evaluation/common_report.py — edit that script, not this file. -->\n")
    add("# The models on the common dataset — before and after optimization\n")
    add("*What this is.* Every model of the plan's chapter 7 trained on the same data — the common "
        "dataset built from eight public databases — then measured, optimized and measured again the same "
        "way: size, accuracy, macro-F1, latency, and what it needs from a microcontroller.\n")
    add("*The data.* The eight-database master: MIT-BIH, PTB-XL, Chapman-Shaoxing, MIT-BIH AF, SVDB, "
        "INCART, CPSC 2018 and Challenge 2017 (docs/DATASETS.md).\n")
    add(f"Models measured: **{len(done)} of {len(ORDER)}**"
        + ("" if len(done) == len(ORDER) else " — not retrained on this build: "
              + "; ".join(f"{key} · {SKIPPED[key]}" if key in SKIPPED else f"{key} (not finished)"
                          for key, _ in ORDER if key not in done)
              + ("" if all(key in SKIPPED for key, _ in ORDER if key not in done)
                 else " — run `python src/evaluation/common_report.py` again when they have."))
        + "\n")

    # ---- headline ------------------------------------------------------------
    scored = [(key, stages(key, records[key])[1]) for key in done if measured(stages(key, records[key])[1])]
    add("\n**At a glance**\n")
    add("| | after optimization | model |\n|---|---|---|")
    if scored:
        def best(pick):
            """(key, block) of the model with the highest `pick(block)` on MIT-BIH test."""
            return max(scored, key=lambda item: pick(item[1]["accuracy"]["mitbih"]))

        key, block = best(lambda m: m["macro_f1"])
        add(f"| best macro-F1 on MIT-BIH test | **{f3(block['accuracy']['mitbih']['macro_f1'])}** · "
            f"accuracy {pct(block['accuracy']['mitbih']['accuracy'])} | {key} · {records[key]['name']} |")
        f1 = {cls: best(lambda m, c=cls: m["per_class"][c]["f1"]) for cls in ("S", "V")}
        add(f"| best S F1 / best V F1 | {f3(f1['S'][1]['accuracy']['mitbih']['per_class']['S']['f1'])} / "
            f"{f3(f1['V'][1]['accuracy']['mitbih']['per_class']['V']['f1'])} | "
            f"S: {f1['S'][0]} {records[f1['S'][0]]['name']} · V: {f1['V'][0]} {records[f1['V'][0]]['name']} |")
        sized = [(key, block) for key, block in scored if block.get("size_bytes")]
        if sized:
            key, block = min(sized, key=lambda item: item[1]["size_bytes"])
            add(f"| smallest | {kb(block['size_bytes'])} | {key} · {records[key]['name']}, "
                f"macro-F1 {f3(block['accuracy']['mitbih']['macro_f1'])} |")

    # ---- data --------------------------------------------------------------
    add("\n## 1. The data every model was trained on\n")
    add(f"`data/processed/master_common.npz` holds **{len(letters):,} beats** from eight databases: "
        + " · ".join(f"{cls} {counts[cls]:,}" for cls in "NSVFQU") + ".\n")
    add("MIT-BIH, SVDB and INCART label beats one by one; they hold every `S` and `V` beat of the "
        "table. PTB-XL, Chapman, CPSC 2018 and Challenge 2017 contribute `N` beats from records that "
        "state nothing but a normal ECG **and** whose detected beats form a normal rhythm: every RR "
        "0.33–2.0 s, under 120 bpm, and the peaks confirmed by a second detector. The beats of MIT-BIH "
        "AF carry no beat label and are not used for beat classification.\n")
    add("| set | beats | N | S | V | from |\n|---|---:|---:|---:|---:|---|")
    for name, total, per_class, origin in rows:
        add(f"| {name} | {total:,} | {per_class[0]:,} | {per_class[1]:,} | {per_class[2]:,} | {origin} |")
    add("\nThe first four beats of every record are left out of the test sets, because the sequence "
        f"models read {common_data.CONTEXT} consecutive beats; every model is scored on exactly these "
        "beats. No patient is in two splits, apart from the documented overlap of the standard DS1 / "
        "DS2 split.\n")
    if "deploy" in tags():
        add("The table is the comparison's. A `--deploy` run (section 8) validates on more: the four "
            "MIT-BIH records above **and** the validation records of SVDB (801, 825, 853, 863, 871, 874, "
            "880) — 28,411 beats, 1,013 `S` and 1,400 `V` — and stops early on macro-F1 over them. Those "
            "records are in no training set and in no test set, and their patients in neither.\n")
    add("**Checked first.** Before training, the dataset was checked against the raw databases by an "
        "independent audit (`src/data/audit_master.py`): 25 checks of the publisher's checksums, the "
        "signal path, the lead of every record, every label, the normal-rhythm rule, the recordings a "
        "database ships twice, and the splits — all pass — and by a third script, "
        "`src/data/audit_all_records.py`, which rebuilds every window of every record from the raw "
        "files and finds it identical to the stored one. Faults found and fixed on the way: MIT-BIH "
        "record 114 was read from V5 instead of MLII; 109 PTB-XL / Chapman records counted as normal "
        "although their detected beats were not a normal rhythm; two damaged Chapman headers were read "
        "from lead I instead of lead II; and the copies of 339 recordings that three of the databases "
        "ship under two names lay in the training and the test set at once — they share one patient "
        "id and one split now. `validate_master.py`: 20 of 20 checks pass.\n")

    # ---- the models ----------------------------------------------------------
    add("\n## 2. The models\n")
    add("| # | Model | Reads | Parameters | Trained with |\n|---|---|---|---:|---|")
    for key, number in ORDER:
        record = records[key]
        if record is None:
            continue
        info = record.get("training", {})
        if key in NEURAL:
            how = f"{info['epochs_run']} epochs (best {info['best_epoch']}), {info['seconds'] / 60:.0f} min"
            if info.get("tensorflow"):
                how += f" · {info.get('device', 'CPU')}, TensorFlow {info['tensorflow']}"
        elif key == "2":
            how = "300 trees, unlimited depth — then 100 trees of depth ≤ " + str(record["small"]["training"]["max_depth"])
        elif key == "4r":
            how = f"C = 1, gamma = scale, {info['support_vectors']:,} support vectors, {info['seconds']} s"
        elif key.startswith("3"):
            how = "300 rounds, depth 6, learning rate 0.05, " + f"{info['seconds']} s"
        else:
            how = f"C = {info['C']}, {info['seconds']} s"
        add(f"| {number} | {record['name']} | {READS[key]} | {records[key].get('parameters', '—')} | {how} |")
    weights = next((records[key]["training"].get("class_weights") for key in done
                    if key in NEURAL and records[key]["training"].get("class_weights")), {})
    add("\nEvery model shares one recipe, so the comparison is between architectures and not between tuning "
        "effort: class weights that keep each class's share of the training loss where v1 had it ("
        + (", ".join(f"{cls} {weights[cls]:.3g}" for cls in common_data.CLASSES) if weights else "—")
        + " on this data), seed 42, early stopping on the same four MIT-BIH records. "
        "The networks use the v1 optimizer settings (Adam 1e-3, batch 256, at most 25 epochs); the "
        "classical models use the plan's settings.\n")

    # ---- before / after ------------------------------------------------------
    add("\n## 3. Before and after optimization\n")
    add("*Before* is the model as the library trained it, in float64 / float32 — what `pickle` or the "
        "converter writes. *After* is what goes to a microcontroller: the networks as full-INT8 TFLite "
        "(2,000 calibration beats, the v1 rule); the classical models as int8 arrays, the form a C port "
        "takes. Test A is MIT-BIH; test B adds the PTB-XL / Chapman normal beats; test C is SVDB and "
        "INCART with expert labels — the S and V beats of other hospitals; test D the normal beats of "
        "CPSC 2018 and Challenge 2017. The last column is v1, the same architecture trained on MIT-BIH "
        "only (`docs/RESULTS.md`).\n")
    add("| # | Model | Size before | **Size after** | Test A accuracy | Test A macro-F1 | Test B macro-F1 "
        "| Test C macro-F1 | Test D accuracy | v1: accuracy / macro-F1 |\n|---|---|---:|---:|---|---|---|---|---|---|")
    for key, number in ORDER:
        record = records[key]
        before, after = stages(key, record)
        if not measured(before) or not measured(after):
            add(f"| {number} | {(record or {}).get('name', key)} | | | | | | | | |")
            continue
        old = v1.get(V1[key]) if key in V1 else None
        add(f"| {number} | {record['name']} | {kb(record['before']['size_bytes'])} | **{kb(after['size_bytes'])}** | "
            f"{arrow(before, after, 'accuracy')} | {arrow(before, after, 'macro_f1')} | "
            f"{arrow(before, after, 'macro_f1', 'common')} | "
            f"{later(before, after, 'svdb_incart', 'macro_f1')} | "
            f"{later(before, after, 'cpsc_challenge', 'accuracy')} | "
            + (f"{pct(old['accuracy'])} / {f3(old['macro_f1'])}" if old else "—") + " |")
    add("\nThe random forest is two steps, as the plan describes: 300 fully grown trees are too large "
        "for a microcontroller, so a second forest of 100 trees with a capped depth is trained — the "
        "depth with the best validation macro-F1 of 10 / 12 / 14 — and that one is turned into arrays. "
        "Its *before* column is that forest as a library model; the 300-tree forest is in "
        "`docs/common_results/2.json`.\n")

    # ---- per class -----------------------------------------------------------
    add("\n## 4. Class by class, after optimization — MIT-BIH test\n")
    add("| # | Model | N precision / recall / F1 | S precision / recall / F1 | V precision / recall / F1 |\n"
        "|---|---|---|---|---|")
    for key, number in ORDER:
        _, after = stages(key, records[key])
        if not measured(after):
            continue
        per = after["accuracy"]["mitbih"]["per_class"]
        add(f"| {number} | {records[key]['name']} | " + " | ".join(
            f"{per[cls]['precision']:.3f} / {per[cls]['recall']:.3f} / **{per[cls]['f1']:.3f}**"
            for cls in common_data.CLASSES) + " |")

    scored_c = [(key, stages(key, records[key])[1]) for key in done
                if "svdb_incart" in stages(key, records[key])[1].get("accuracy", {})]
    if scored_c:
        add("\n## 4b. Class by class, after optimization — test C (SVDB + INCART, other hospitals)\n")
        add("| # | Model | N precision / recall / F1 | S precision / recall / F1 | V precision / recall / F1 |\n"
            "|---|---|---|---|---|")
        for key, after in scored_c:
            per = after["accuracy"]["svdb_incart"]["per_class"]
            add(f"| {dict(ORDER)[key]} | {records[key]['name']} | " + " | ".join(
                f"{per[cls]['precision']:.3f} / {per[cls]['recall']:.3f} / **{per[cls]['f1']:.3f}**"
                for cls in common_data.CLASSES) + " |")

    # ---- timing --------------------------------------------------------------
    add("\n## 5. Timing — one beat, on this computer\n")
    add("Laptop CPU (i5-1035G1, 4 cores). TFLite models: 2 threads, one invocation per beat, 2,000 beats "
        "timed — the method of `deploy/tflite/benchmark.py`. Classical models and their ports are called "
        "from Python with the features already computed. **None of this is a microcontroller "
        "measurement**: an ESP32-S3 is slower by two to three orders of magnitude, and that has to be "
        "measured on the board.\n")
    add("| # | Model | Before: median / p95 ms | After: median / p95 ms |\n|---|---|---|---|")
    for key, number in ORDER:
        before, after = stages(key, records[key])
        if not (measured(before) and measured(after)) or after.get("latency_ms") is None:
            continue
        show = lambda block: f"{block['latency_ms']['median']:.3f} / {block['latency_ms']['p95']:.3f}"  # noqa: E731
        add(f"| {number} | {records[key]['name']} | {show(before)} | {show(after)} |")

    # ---- hardware ------------------------------------------------------------
    add("\n## 6. What runs where\n")
    if tflm:
        add("**TFLite Micro, measured.** Every optimized network was loaded into the real runtime "
            f"(TFLite Micro `{tflm['tflite_micro']}`, built for this computer: `tools/tflm_arena.cc`) and "
            "allocated there. The RAM column is what `AllocateTensors()` needed — the same number "
            "`arena_used_bytes()` returns on a board — not an estimate.\n")
    else:
        add("RAM is estimated from the flatbuffer: the activations alive at the busiest op. To measure it "
            "with TFLite Micro instead, build `tools/tflm_arena.cc` and run `src/evaluation/tflm_arena.py`.\n")
    add("| # | Model | Flash: the model | RAM at run time | " + " | ".join(b[0] for b in BOARDS)
        + " | Pi 4, phone, PC |\n|---|---|---:|---:|" + "---|" * (len(BOARDS) + 1))
    for key, number in ORDER:
        record = records[key]
        if record is None:
            continue
        ram, flash, note = needs(key, record, tflm)
        if ram is None:
            add(f"| {number} | {record['name']} | — | — |" + " — |" * (len(BOARDS) + 1))
            continue
        add(f"| {number} | {record['name']} | {kb(flash)} | {kb(ram)} ({note}) | "
            + " | ".join(fits(ram, flash, board) for board in BOARDS) + " | ✅ |")
    add("\n✅ fits, a quarter of the SRAM to spare · 🟡 fits, little to spare · ❌ does not fit. The "
        "verdict counts what the firmware of this repo needs around the model: the 14.4 KB signal buffer; "
        "on the ESP32 boards 100 KB of SRAM and 1 MB of flash for the Wi-Fi stack, TFLite Micro and the "
        "web dashboard; 16 KB and 200 KB on a bare STM32F411 / RP2040. A model marked ❌ for SRAM could "
        "still run from PSRAM on the ESP32-S3, slower. The classical ports are plain C: a few hundred "
        "bytes of RAM and no runtime.\n")
    if tflm:
        add("| # | Operators of the INT8 model | not in TFLite Micro |\n|---|---|---|")
        for key in NEURAL:
            real = tflm["models"].get(key, {}).get("int8")
            if real:
                add(f"| {key} | " + ", ".join(f"{name} ×{count}" for name, count in sorted(real["ops"].items()))
                    + f" | {', '.join(real['unsupported']) or 'none'} |")
        add("")

    # ---- how -----------------------------------------------------------------
    add("\n## 7. How it was measured\n")
    for line in (
        "Training: `tools/train_common_all.sh` — `src/models/train_common_classical.py` for models 1–4, "
        "`src/models/train_common_nn.py` for the networks, `9,10` in one go and then `10kd`, because the "
        "transformer teaches it; latency again on an idle machine with `--bench`. One record per model in "
        "`docs/common_results/`; trained networks in `models/trained_models/<model>/` (`model.keras`, "
        "`float32.tflite`, `int8.tflite`).",
        "Accuracy after optimization is computed by the INT8 model itself, with each input quantized to "
        "the int8 grid by rounding, as TFLite Micro does on the device — and by a numpy simulation of "
        "each classical port, first checked against its library in float with the same code.",
        "The classical features are the 35 of `src/features/classical.py` — 5 RR-interval and 30 "
        "morphology features. The plan says 28; the code v1 was benchmarked with extracts 35, and that "
        "is what was used.",
        "An RBF SVM cannot be trained on half a million beats in reasonable time, so it was trained on a "
        "stratified sample of 20,000: every S and V beat of the training set while they stay under a "
        "quarter of the sample and N filling up, and — on this training set, whose S and V beats alone "
        "come to 36,772 — S and V in the proportions they have among themselves up to that quarter. "
        "Its port keeps the support vectors with the largest coefficients: the smallest count whose "
        "validation macro-F1 stays within 0.01 of the full model's.",
        "The plan lists `class_weight='balanced'` for models 1, 2 and 4; every model got the same class "
        "weights instead: the ones that keep each class's share of the training loss where v1 had it "
        "(N 0.6 / S 8 / V 2 on 36,397 / 773 / 3,150 beats — scaled down here, where every class has "
        "more beats).",
        "Test B is easier than test A for every model — it only adds normal beats — so its accuracy is "
        "higher. Test A is the number to compare with v1 and with the literature. Test C is the first "
        "test of S and V beats from other hospitals, and of the model on records of 128 Hz.",
        "A training run with augmentation (`--augment all --tag aug`: half the training beats negated, "
        "taken down to 128 Hz and back, or given NSTDB noise at 12-24 dB) is kept apart from the plain "
        "one, and so is a `--deploy` run, which stops early on validation macro-F1 over the MIT-BIH and "
        "SVDB validation records; section 8 lists the runs found.",
    ):
        add(f"- {line}")
    on_gpu = [key for key in NEURAL if (records.get(key) or {}).get("training", {}).get("device") == "GPU"]
    if on_gpu:
        add(f"- Models {', '.join(on_gpu)} were trained on a GPU, in `notebooks/Train_Common_Colab.ipynb`, "
            "and their latency was measured again on this machine at take-back (`tools/colab_takeback.sh`), "
            "like every latency here.")
    add("")
    kept = tags()
    if kept:
        add("## 8. Training runs kept apart with --tag\n")
        add("The same models trained again under other flags; the plain run is the table of section 3. "
            "Two flags change a run. `--augment` changes a share of the training beats while training "
            "(half of them negated, taken down to 128 Hz and back, or given NSTDB noise at 12-24 dB). "
            "`--deploy` is the network that is to go on the device (data/raw/PROCESS_README.md, process "
            "2): it validates on the MIT-BIH records and the validation records of SVDB — 28,411 beats "
            "with 1,013 `S` and 1,400 `V`, against 10,250 beats with 170 `S` — and stops early on "
            "macro-F1 over them, where the comparison stops on the accuracy of the four MIT-BIH records. "
            "Before → after optimization.\n")
        for tag in kept:
            add(f"### `--tag {tag}`\n")
            add("| # | Model | augmented | stopped on | "
                + " | ".join(common_data.TEST_LABELS[t] + " macro-F1" for t in common_data.TESTS)
                + " |\n|---|---|---|---|" + "---|" * len(common_data.TESTS))
            for key, number in ORDER:
                run = load(f"{key}_{tag}")
                if run is None:
                    continue
                before, after = stages(key, run)
                if not (measured(before) and measured(after)):
                    continue
                changed = run.get("training", {}).get("augmentation") or {}
                add(f"| {number} | {run['name']} | "
                    + (", ".join(f"{kind} {count:,}" for kind, count in changed.items()) or "—") + " | "
                    + stopped(run.get("training", {})) + " | "
                    + " | ".join(later(before, after, test, "macro_f1") for test in common_data.TESTS) + " |")
            add("")
    section = 7 + bool(kept)

    # ---- noise ---------------------------------------------------------------
    runs = [("", "plain training")] + [(f"_{tag}", f"training `--tag {tag}`") for tag in kept]
    runs = [(suffix, title, load("robustness" + suffix)) for suffix, title in runs]
    runs = [(suffix, title, found) for suffix, title, found in runs if found]
    if runs:
        section += 1
        add(f"\n## {section}. Noise, reversed leads and stressed beats — the INT8 networks\n")
        add("`src/evaluation/noise_robustness.py`. Test A with a piece of the NSTDB noise bank added at "
            "24 / 18 / 12 / 6 dB, and with every beat reversed — the electrodes swapped; then the "
            "stressed beats of MIT-BIH records 118 and 119 (NSTDB electrode-motion noise) by measured "
            "SNR. The R peaks stay where they were: what is measured is how a model stands up to a "
            "changed beat shape at the same positions, which is what the augmentation of "
            "`src/models/augment.py` trains. The classical models are not measured here.\n")
        conditions = ["clean", "reversed", "24 dB", "18 dB", "12 dB", "6 dB"]
        for suffix, title, found in runs:
            add(f"### {title} — test A, macro-F1\n")
            add("| # | Model | " + " | ".join(conditions) + " |\n|---|---|" + "---|" * len(conditions))
            for key, number in ORDER:
                if key in found:
                    part = found[key]["test_a"]
                    add(f"| {number} | {found[key]['name']} | "
                        + " | ".join(f3(part[c]["macro_f1"]) if c in part else "—" for c in conditions) + " |")
            add("")
        bins = ["clean parts of the same records", "all noisy beats", "under -6 dB", "-6 to 0 dB",
                "0 to 6 dB", "6 to 12 dB", "over 12 dB"]
        first = next(iter(runs))[2]
        counts = {name: next((run["stress"][name]["beats"] for run in first.values()
                              if name in run.get("stress", {})), 0) for name in bins}
        for suffix, title, found in runs:
            add(f"### {title} — stressed beats, accuracy by measured SNR\n")
            add("| # | Model | " + " | ".join(f"{name} ({counts[name]:,} beats)" for name in bins)
                + " |\n|---|---|" + "---|" * len(bins))
            for key, number in ORDER:
                if key in found:
                    part = found[key]["stress"]
                    add(f"| {number} | {found[key]['name']} | "
                        + " | ".join(f3(part[c]["accuracy"]) if c in part and "accuracy" in part[c] else "—"
                                     for c in bins) + " |")
            add("")

    # ---- test C by database ----------------------------------------------------
    by_database = {}
    for path in sorted(RESULTS_DIR.glob("test_c_by_database*.json")):
        by_database.update(json.loads(path.read_text(encoding="utf-8")))
    if by_database:
        section += 1
        add(f"\n## {section}. Test C by database — SVDB against INCART\n")
        add("`src/evaluation/test_c_by_database.py`. SVDB is recorded at 128 Hz and supplies most of "
            "the S beats of the training set, and its beats are smoother than those of every other "
            "database — so a model could learn \"smooth = S\" (COMMON_FORMAT.md, section 7.2). Every "
            "INT8 network on the SVDB test beats and on the INCART test beats of test C: accuracy, the "
            "recall of S and V, and how many normal beats it calls S.\n")
        cells = ["beats", "accuracy", "S recall", "V recall", "N called S"]
        add("| # | Model | run | " + " | ".join(f"SVDB {c}" for c in cells) + " | "
            + " | ".join(f"INCART {c}" for c in cells) + " |\n|---|---|---|"
            + "---:|---|---|---|---|" * 2)
        for stored, result in by_database.items():
            key, _, run = stored.partition("_")
            row = []
            for name in ("svdb", "incartdb"):
                m = result[name]
                row += [f"{m['beats']:,}", f3(m["accuracy"]), f3(m["per_class"]["S"]["recall"]),
                        f3(m["per_class"]["V"]["recall"]), f3(m["N called S"])]
            name = records[key]["name"] if records.get(key) else key
            add(f"| {dict(ORDER).get(key, key)} | {name} | {run or 'plain'} | " + " | ".join(row) + " |")
        add("")
    target = (Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv
              else ROOT / "docs" / "COMMON_MODELS.md")
    target.write_text("\n".join(out), encoding="utf-8")
    print(f"{target} written — {len(done)} of {len(ORDER)} models")


if __name__ == "__main__":
    main()
