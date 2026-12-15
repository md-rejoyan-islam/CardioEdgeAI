#!/usr/bin/env bash
# Build all CardioEdgeAI common datasets from the 9 raw ECG databases in data/raw/.
#
# Runs sequentially so memory stays well within a standard laptop (10 GB RAM) and
# resumes safely if interrupted (converted shards in data/.cache/common/ are skipped
# unless --force is passed).
#
# Outputs:
#   data/processed/master_common.npz     (all 8 beat/rhythm databases, ~2.87M beats)
#   data/processed/master_rhythm.npz     (balanced 6-class rhythm set for local training)
#   data/processed/nstdb_noise.npz       (NSTDB noise bank for augmentation)
#   data/processed/nstdb_stress.npz      (NSTDB SNR stress benchmark)
#   data/.cache/colab/master_train.npz   (slimmed beat/beat7 training set for Colab)
#   data/.cache/colab/master_rhythm.npz  (slimmed rhythm training set for Colab)
#
# Usage:
#   tools/build_common_all.sh                  # build / resume all common datasets
#   tools/build_common_all.sh --extract        # also extract raw .zip archives first
#   tools/build_common_all.sh --workers 2      # override parallel workers (default: 4)
#   tools/build_common_all.sh --force          # reconvert all shards from scratch
#   tools/build_common_all.sh --full-audit     # also run full sample-by-sample audit
#   tools/build_common_all.sh --dry-run        # print commands without executing
set -euo pipefail
cd "$(dirname "$0")/.."

PY=.venv/bin/python
if [ ! -x "$PY" ]; then
  PY=$(command -v python3)
fi

WORKERS=4
EXTRACT=false
FORCE=()
FULL_AUDIT=false
DRY_RUN=false

while [ $# -gt 0 ]; do
  case "$1" in
    --workers)    WORKERS="$2"; shift 2 ;;
    --extract)    EXTRACT=true; shift ;;
    --force)      FORCE=(--force); shift ;;
    --full-audit) FULL_AUDIT=true; shift ;;
    --dry-run)    DRY_RUN=true; shift ;;
    -h|--help)
      sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

run() {
  echo "+ $*"
  if ! $DRY_RUN; then
    "$@"
  fi
}

mkdir -p data/processed data/.cache/common data/.cache/colab

# Check that raw datasets exist (or extract zips if requested / missing)
RAW_DIRS=(mitdb ptbxl afdb chapman svdb incartdb challenge2017 nstdb cpsc2018)
missing=0
for d in "${RAW_DIRS[@]}"; do
  [ -d "data/raw/$d" ] || missing=$((missing + 1))
done

if $EXTRACT || [ "$missing" -gt 0 ]; then
  echo "=== [1/7] Extracting raw archives in data/raw/ (missing dirs: $missing) ==="
  run "$PY" -I src/data/extract_archives.py
else
  echo "=== [1/7] All 9 raw dataset folders present in data/raw/ (skipping extraction) ==="
fi

echo "=== [2/7] Converting 8 beat/rhythm databases -> data/.cache/common/ ==="
WORKERS_CONVERTERS=(mitdb svdb incartdb ptbxl chapman cpsc2018 challenge2017)
for db in "${WORKERS_CONVERTERS[@]}"; do
  run "$PY" -I "src/data/convert_${db}.py" --workers "$WORKERS" "${FORCE[@]}"
done
run "$PY" -I src/data/convert_afdb.py "${FORCE[@]}"

echo "=== [3/7] Converting NSTDB -> nstdb_noise.npz & nstdb_stress.npz ==="
run "$PY" -I src/data/convert_nstdb.py

echo "=== [4/7] Scanning duplicate recordings across raw databases ==="
run "$PY" -I src/data/duplicates.py

echo "=== [5/7] Building data/processed/master_common.npz ==="
run "$PY" -I src/data/build_master.py
run "$PY" -I src/data/duplicates.py

echo "=== [6/7] Building slim task datasets (beat/beat7 + rhythm) ==="
run "$PY" -I src/data/slim_master.py --all
run "$PY" -I src/data/slim_master.py --rhythm --rhythm-out data/processed/master_rhythm.npz

echo "=== [7/7] Validating master dataset & format tests ==="
run "$PY" -I src/data/validate_master.py
run "$PY" -I tests/test_common_format.py

if $FULL_AUDIT; then
  echo "=== [Extra] Running full sample-by-sample raw reconstruction audit ==="
  run "$PY" -I src/data/audit_all_records.py
fi

echo "ALL COMMON DATASETS READY."
