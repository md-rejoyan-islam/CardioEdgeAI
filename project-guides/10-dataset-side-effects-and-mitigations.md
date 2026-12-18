# Dataset Side Effects and Implemented Mitigations Across the 9 Databases

*Technical documentation of the **3 observed side effects** caused by combining all 9 ECG databases in training, specifying the mitigations implemented in the codebase and the inherent data-level constraints.*

---

## 1. `SVDB` `128 Hz` Smoothness and `~17 ms` Annotation Offset

* **Observed Phenomenon:**
  * Because `SVDB` is natively sampled at `128 Hz`, upsampled `360 Hz` beats remain smoother than native `360/500 Hz` databases, and most project `S` (PAC) beats (`12,196`) originate from `SVDB`. Under Plain training, models can learn a **`"smooth waveform = S"`** database shortcut.
  * In addition, `SVDB` beat annotations sit a median **`~17 ms` before** the main R-peak deflection (`-42` to `+67 ms`; verified in [`annotation_centring.py`](../src/evaluation/annotation_centring.py)).
* **Implemented Mitigations:**
  1. **`rate` augmentation:** When combining multi-rate databases, spectral sharpness normalization should be applied to prevent sampling-rate shortcuts; accordingly, the `rate` transform in [`src/models/augment.py`](../src/models/augment.py) (`--augment all`) resamples training `N` and `V` beats through `360 -> 128 -> 360 Hz` to eliminate the `"smooth = S"` shortcut.
  2. **`shift` (`±16.7 ms`) temporal jitter augmentation:** Training should account for annotation centring offsets and R-peak timing jitter; accordingly, `_shift()` (`MAX_SHIFT_SAMPLES = 6`, i.e., `±6` samples ≈ `±16.7 ms`) was added to [`src/models/augment.py`](../src/models/augment.py), and Colab/deployment augmented sweeps pass `--augment all,shift` ([`notebooks/Train_Common_Colab.ipynb`](../notebooks/Train_Common_Colab.ipynb)) so models tolerate both `SVDB` annotation offset and live R-detector timing jitter.

---

## 2. Early Stopping Behavior of Large Sequence Models Under Plain `val_accuracy`

* **Observed Phenomenon:**
  * In the initial local 3-class `beat` Plain run, `Model 6` (`CNN+RR`) achieved `Test A: 0.739`, `Test B: 0.742`, `Test C: 0.731`, whereas **`Model 9` (`CNN+GRU`)** dropped to `Test A: 0.584` (`Test C: 0.689`), and `Model 6` itself stopped at **`best_epoch: 1`** out of `9` epochs.
  * When combining multiple databases while triggering early stopping on legacy `MIT-BIH val_accuracy` (where `93%+` beats are `N`, and only `170` are `S`), particular care must be taken because large sequence models can lock weights at epoch 1 before minority `S/V` features converge.
* **Implemented Mitigations:**
  1. **`beat7` and `rhythm`:** Validation monitoring should reflect minority-class performance rather than majority-class accuracy; accordingly, both multi-class tasks monitor **`val_macro_f1`** instead of `val_accuracy` in [`src/models/train_common_nn.py`](../src/models/train_common_nn.py).
  2. **Unified `val_macro_f1` + expanded `val` + `--weights` across `beat`:** [`train_common_nn.py`](../src/models/train_common_nn.py) defaults to `--stop-on macro_f1` and evaluates Process 1 `beat` on the expanded **`MIT-BIH + SVDB val` (`28,411` beats, `1,013 S`)**, alongside optional `--weights v1|smoothed` ablation so no neural run stops prematurely on majority `N`.

---

## 3. Partial Utilization of Record-Level Databases (`PTB-XL`, `Chapman`, `CPSC 2018`, `Challenge 2017`)

* **Data Granularity Constraint:**
  * These four large databases contain thousands of `PAC`, `PVC`, `LBBB`, and `RBBB` recordings, but diagnostic labels are assigned only at the **10-second record level** rather than beat-by-beat. Consequently, only confirmed-normal recordings contribute `N` beats to `beat` / `beat7` and rhythm labels feed `--task rhythm`, leaving individual beats inside multi-finding abnormal strips marked `'U'` (Unlabelled).
* **Methodological Rationale & Planned Next Steps:**
  * If a record-level `"PVC"` or `"PAC"` label is propagated onto every beat inside a 10-second strip without gold-standard per-beat R-peak annotations, particular care must be taken regarding **Noisy Label Leakage**, as numerous normal sinus beats inside that strip would be mislabeled as `S`/`V` and degrade clinical specificity. Therefore, supervised `beat`/`beat7` training should be restricted to verified normal or beat-annotated rows while whole-recording rhythm tags are routed to `--task rhythm`; accordingly, this separation is enforced in the preprocessing pipeline, and weakly-supervised utilization of `'U'` strips will be further expanded in the next phase.
