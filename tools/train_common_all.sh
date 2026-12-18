#!/usr/bin/env bash
# Train the thirteen models of the comparison on the common dataset, one
# after another — this machine has 10 GB of RAM and cannot train two at once:
# six classical models (1, 2, 3x, 3l, 4l, 4r), six networks (5-10) and the
# distilled student (10kd), which is trained last because the transformer (10)
# teaches it.
#
#   tools/train_common_all.sh                        # plain training beats
#   tools/train_common_all.sh --augment all --tag aug  # with noise, rate and
#                                                      # polarity augmentation
#   tools/train_common_all.sh --only 3x,9,10         # some of the models
#   tools/train_common_all.sh --force                # train again what is done
#   tools/train_common_all.sh --smoke                # dry run: every model, a few beats
#
# A model whose result file exists is skipped, so an interrupted run resumes
# where it stopped. Everything a step prints is kept in
# data/.cache/train_logs/<tag>.log (plain.log without a tag). Results go to
# <model>[_<tag>].json & trained weights go together in models/trained_models/[<tag>/]<model>/.
#
# On this machine the classical models take a few minutes and the networks
# about five hours in all; model 10 is the slowest at roughly 70 minutes.
# --jobs N is the thread count of the classical models and --threads N that of
# the networks (4 each by default). Every other option — --augment,
# --augment-share, --snr, --tag — is passed on to both training scripts:
# src/models/train_common_classical.py and src/models/train_common_nn.py.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
RESULTS=docs/common_results
CLASSICAL=(1 2 3x 3l 4l 4r)
NN_GROUPS=("5,6,7,8" "9,10" "10kd")       # one invocation per group: the data is loaded once
only=""; force=false; smoke=(); pass=(); jobs=4; threads=4
while [ $# -gt 0 ]; do
  case "$1" in
    --only) only=",$2,"; shift 2 ;;
    --jobs) jobs="$2"; shift 2 ;;
    --threads) threads="$2"; shift 2 ;;
    --force) force=true; shift ;;
    --smoke) smoke=(--smoke); shift ;;
    *) pass+=("$1"); shift ;;
  esac
done
tag=""
for ((i = 0; i < ${#pass[@]}; i++)); do
  [ "${pass[$i]}" = "--tag" ] && tag="${pass[$((i + 1))]}"
done
suffix=""; [ -n "$tag" ] && suffix="_$tag"
log="data/.cache/train_logs/${tag:-plain}.log"
mkdir -p "$(dirname "$log")"

wanted() { [ -z "$only" ] || [[ "$only" == *",$1,"* ]]; }
todo() {
  [ ${#smoke[@]} -gt 0 ] || $force || \
    { [ ! -f "models/trained_models/${tag:+$tag/}$1/$1$suffix.json" ] && [ ! -f "$RESULTS/$1$suffix.json" ]; }
}
run() {                          # run <step name> <command ...>
  echo "=== $(date '+%H:%M:%S') $1 ===" | tee -a "$log"
  "${@:2}" 2>&1 | tee -a "$log"
}

joined() { printf '%s,' "$@" | sed 's/,$//'; }   # the keys of one invocation, comma separated
pending=()
for key in "${CLASSICAL[@]}"; do
  if wanted "$key" && todo "$key"; then pending+=("$key"); else echo "skip $key (done)"; fi
done
if [ ${#pending[@]} -gt 0 ]; then
  run "classical: ${pending[*]}" $PY -I src/models/train_common_classical.py \
      --models "$(joined "${pending[@]}")" --jobs "$jobs" "${pass[@]}" "${smoke[@]}"
fi
for group in "${NN_GROUPS[@]}"; do
  pending=()
  for key in ${group//,/ }; do
    if wanted "$key" && todo "$key"; then pending+=("$key"); else echo "skip $key (done)"; fi
  done
  if [ ${#pending[@]} -gt 0 ]; then
    run "networks: ${pending[*]}" $PY -I src/models/train_common_nn.py \
        --models "$(joined "${pending[@]}")" --stop-on macro_f1 --threads "$threads" "${pass[@]}" "${smoke[@]}"
  fi
done
echo "=== $(date '+%H:%M:%S') finished — log: $log ===" | tee -a "$log"
if [ ${#smoke[@]} -eq 0 ]; then
  echo "report: $PY -I src/evaluation/common_report.py"
fi
