#!/usr/bin/env bash
# Everything Google Colab needs to train all beat (3-class & 7-class) and rhythm
# (6-class) networks there, in one folder to upload to Google Drive: the code,
# master_train.npz (N/L/R/S/V/F/Q), master_rhythm.npz (SR/AFIB/AFL/BRADY/TACHY/OTHER),
# and the two NSTDB files. notebooks/Train_Common_Colab.ipynb reads My Drive/cardio_colab/.
#
#   tools/colab_bundle.sh             # build missing/stale files into data/.cache/colab/
#   tools/colab_bundle.sh --rebuild   # force regenerate master_train.npz & master_rhythm.npz
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=data/.cache/colab
PY=.venv/bin/python
REBUILD=false
[ "${1:-}" = "--rebuild" ] && REBUILD=true

mkdir -p "$OUT"
has_fq=$($PY -c "
import numpy as np, pathlib
p = pathlib.Path('$OUT/master_train.npz')
if not p.is_file():
    print('no')
else:
    with np.load(p, allow_pickle=False) as d:
        y = set(str(x) for x in d['y_values'][np.unique(d['y'])])
        print('yes' if ('F' in y and 'Q' in y) else 'no')
" 2>/dev/null || echo "no")

if $REBUILD || [ "$has_fq" != "yes" ]; then
  $PY -I src/data/slim_master.py --out "$OUT/master_train.npz"
fi
if $REBUILD || [ ! -f "$OUT/master_rhythm.npz" ]; then
  $PY -I src/data/slim_master.py --rhythm --rhythm-out "$OUT/master_rhythm.npz"
fi

cp data/processed/nstdb_noise.npz data/processed/nstdb_stress.npz "$OUT/"
rm -f "$OUT/code.zip"
zip -qr "$OUT/code.zip" src tools tests requirements.txt README.md docs/DATASETS.md \
     notebooks/Train_Common_Colab.ipynb -x '*__pycache__*' -x '*.pyc'
echo "upload the folder $OUT/ to Google Drive, as My Drive/cardio_colab/:"
ls -la "$OUT" | cut -c30-120
du -sh "$OUT"
