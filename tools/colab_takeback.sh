#!/usr/bin/env bash
# Take back what Colab / Google Drive produced:
#   1) Unpack cardio_results_*.zip, live-*.zip, trained_models*.zip, or
#      optimized_models*.zip into models/trained_models/ and models/optimized_models/
#   2) Re-quantize (if needed) and re-time neural networks on this laptop
#   3) Refresh models/optimized_models/ & export data to website/
#
# Usage:
#   tools/colab_takeback.sh                               # processes matching zips in ./ & ~/Downloads/ (oldest -> newest)
#   tools/colab_takeback.sh ~/Downloads/cardio_results_plain.zip
#   tools/colab_takeback.sh ~/Downloads/live-*.zip
#   tools/colab_takeback.sh cardio_results_aug.zip --tag aug
#   tools/colab_takeback.sh cardio_results_plain.zip --dry-run
set -euo pipefail
cd "$(dirname "$0")/.."

PY=.venv/bin/python

infer_tag() {
  local base
  base=$(basename "$1")
  case "$base" in
    *_deploynoaug.zip) echo "deploynoaug" ;;
    *_deploy.zip)      echo "deploy" ;;
    *_aug.zip)         echo "aug" ;;
    *)                 echo "" ;;
  esac
}

split_name() {                               # split_name <json stem>: "<task>|<key>|<tag>"
  local stem=$1 task=beat tag=""
  case "$stem" in rhythm_*) task=rhythm; stem=${stem#rhythm_} ;; esac
  for cand in beat7_aug beat7_deploy beat7 deploynoaug deploy aug; do
    case "$stem" in *_"$cand") tag=$cand; stem=${stem%_$cand}; break ;; esac
  done
  echo "$task|$stem|$tag"
}

list_zip_models() {                          # one line per run in the zip: <tag>|<neural keys>|<classical keys>|<task>
  local zip_file=$1 filter_tag=$2
  local -a tags
  if [ -n "$filter_tag" ]; then
    tags=("$filter_tag" "beat7_$filter_tag")       # the 7-class task keeps the same run under beat7_<tag> ...
  elif [[ "$(basename "$zip_file")" == *_plain.zip ]]; then
    tags=("" "beat7")                              # ... and its plain run under beat7
  else
    tags=("" "aug" "deploy" "deploynoaug" "beat7" "beat7_aug" "beat7_deploy")
  fi
  local names name t task key tag neural classical found
  names=$(unzip -Z1 "$zip_file" | grep -E '\.json$' | sed 's#.*/##; s/\.json$//' | sort -u || true)
  for t in "${tags[@]}"; do
    for task in beat rhythm; do
      neural="" classical=""
      for name in $names; do
        IFS='|' read -r found key tag <<< "$(split_name "$name")"
        [ "$found" = "$task" ] || continue
        if [ -n "$t" ]; then [ "$tag" = "$t" ] || continue; else [ -z "$tag" ] || continue; fi
        case "$key" in
          5|6|7|8|9|10|10kd) [ "$task" = "rhythm" ] && key="rhythm_$key"; neural="${neural:+$neural,}$key" ;;
          1|2|3x|3l|4l|4r)   classical="${classical:+$classical,}$key" ;;
        esac
      done
      [ -n "$neural$classical" ] && echo "${t}|${neural}|${classical}|$task"
    done
  done
}

process_zip() {
  local zip_file=$1 forced_tag=$2 dry=$3
  local entries
  entries=$(list_zip_models "$zip_file" "$forced_tag" || true)
  local has_opt=false
  if unzip -Z1 "$zip_file" | grep -qE '(^|/)(optimized_models|headers)/'; then
    has_opt=true
  fi
  if [ -z "$entries" ] && ! $has_opt; then
    echo "skip $zip_file: no matching model results or optimized_models files"
    return 0
  fi

  if $dry; then
    echo "would unpack into models/trained_models/ & models/optimized_models/: $zip_file"
    unzip -Z1 "$zip_file" | sed 's/^/    /' | head -40
    while IFS='|' read -r t neural classical task; do
      [ -z "$t$neural$classical" ] && continue
      [ -n "$neural" ] && echo "would quantize and time again on this computer: models $neural${t:+ (tag $t)} [$task]"
      [ -n "$classical" ] && echo "would unpack classical models: $classical${t:+ (tag $t)}"
    done <<< "$entries"
    return 0
  fi

  if unzip -Z1 "$zip_file" | grep -q '^docs/'; then
    unzip -o -q "$zip_file" -d .
  else
    local stage
    stage=$(mktemp -d)
    unzip -o -q "$zip_file" -d "$stage"
  if [ -d "$stage/CardioEdgeAI" ]; then
      cp -r "$stage/CardioEdgeAI/." .
    elif [ -d "$stage/live/trained_models" ] || [ -d "$stage/live/optimized_models" ] || [ -d "$stage/live/rhythm_models" ]; then
      mkdir -p models/trained_models models/optimized_models models/rhythm_models
      [ -d "$stage/live/trained_models" ] && cp -rf "$stage/live/trained_models/." models/trained_models/
      [ -d "$stage/live/rhythm_models" ] && cp -rf "$stage/live/rhythm_models/." models/rhythm_models/
      [ -d "$stage/live/optimized_models" ] && cp -rf "$stage/live/optimized_models/." models/optimized_models/
    elif [ -d "$stage/live/models" ]; then
      mkdir -p models/trained_models
      cp -rf "$stage/live/models/." models/trained_models/
      [ -d "$stage/live/docs" ] && { mkdir -p docs; cp -rf "$stage/live/docs/." docs/; }
    elif [ -d "$stage/trained_models" ] || [ -d "$stage/optimized_models" ] || [ -d "$stage/rhythm_models" ]; then
      mkdir -p models/trained_models models/optimized_models models/rhythm_models
      [ -d "$stage/trained_models" ] && cp -rf "$stage/trained_models/." models/trained_models/
      [ -d "$stage/rhythm_models" ] && cp -rf "$stage/rhythm_models/." models/rhythm_models/
      [ -d "$stage/optimized_models" ] && cp -rf "$stage/optimized_models/." models/optimized_models/
    elif [ -d "$stage/models/trained_models" ] || [ -d "$stage/models/rhythm_models" ] || [ -d "$stage/models/optimized_models" ]; then
      mkdir -p models/trained_models models/optimized_models models/rhythm_models
      [ -d "$stage/models/trained_models" ] && cp -rf "$stage/models/trained_models/." models/trained_models/
      [ -d "$stage/models/rhythm_models" ] && cp -rf "$stage/models/rhythm_models/." models/rhythm_models/
      [ -d "$stage/models/optimized_models" ] && cp -rf "$stage/models/optimized_models/." models/optimized_models/
    elif [ -d "$stage/headers" ] && [ -d "$stage/reports" ]; then
      mkdir -p models/optimized_models
      cp -rf "$stage/." models/optimized_models/
    else
      cp -r "$stage/." .
    fi
    rm -rf "$stage"
  fi
  if [ -d models/common ]; then
    mkdir -p models/trained_models
    cp -rf models/common/. models/trained_models/ 2>/dev/null || true
    rm -rf models/common
  fi
  if [ -d models/trained_models/common ]; then
    cp -rf models/trained_models/common/. models/trained_models/ 2>/dev/null || true
    rm -rf models/trained_models/common
  fi
  # Move any per-model JSON from docs/common_results/ right inside its models/trained_models folder
  if [ -d docs/common_results ]; then
    for jf in docs/common_results/*.json; do
      [ -f "$jf" ] || continue
      local stem key sub=""
      stem=$(basename "$jf" .json)
      case "$stem" in
        *_deploynoaug) key="${stem%_deploynoaug}"; sub="deploynoaug/" ;;
        *_deploy)      key="${stem%_deploy}";      sub="deploy/" ;;
        *_aug)         key="${stem%_aug}";         sub="aug/" ;;
        *)             key="$stem" ;;
      esac
      case "$key" in
        1|2|3x|3l|4l|4r|5|6|7|8|9|10|10kd)
          mkdir -p "models/trained_models/${sub}${key}"
          mv -f "$jf" "models/trained_models/${sub}${key}/$(basename "$jf")"
          ;;
      esac
    done
  fi
  rm -rf models/trained_models/smoke models/trained_models/*/smoke
  echo "unpacked $zip_file -> models/trained_models/ & models/optimized_models/"

  while IFS='|' read -r t neural classical task; do
    [ -z "$neural$classical" ] && continue
    if [ -n "$neural" ]; then
      local run_task="$task" deploy_flag=""
      case "$t" in beat7*) run_task="beat7" ;; esac
      case "$t" in deploy|beat7_deploy) deploy_flag="--deploy" ;; esac
      echo "running INT8 check and laptop timing for neural models: $neural${t:+ [tag $t]} [$run_task]"
      keys=${neural//rhythm_/}             # the training script names a rhythm network by its key alone
      $PY -I src/models/train_common_nn.py --quantize --bench --task "$run_task" --models "$keys" ${t:+--tag "$t"} $deploy_flag
    fi
  done <<< "$entries"
}

sync_outputs() {
  $PY -I tools/optimize_models.py --no-web
  $PY -I tools/export_web_models.py
  echo "updated models/optimized_models/ and website/ from models/trained_models/"
}

if [ $# -eq 0 ]; then
  shopt -s nullglob
  raw_zips=(
    ./cardio_results_*.zip ./live-*.zip ./trained_models*.zip ./optimized_models*.zip
    "${HOME}/Downloads"/cardio_results_*.zip
    "${HOME}/Downloads"/live-*.zip
    "${HOME}/Downloads"/trained_models*.zip
    "${HOME}/Downloads"/optimized_models*.zip
  )
  shopt -u nullglob
  if [ ${#raw_zips[@]} -eq 0 ]; then
    echo "No Drive/Colab zip files found in ./ or ~/Downloads/."
    echo "Refreshing models/optimized_models/ and website/ from models/trained_models/..."
    sync_outputs
    exit 0
  fi
  # Process oldest -> newest so latest downloads take precedence
  mapfile -t zips < <(ls -tr "${raw_zips[@]}" 2>/dev/null)
  for z in "${zips[@]}"; do
    t=$(infer_tag "$z")
    process_zip "$z" "$t" false
  done
  sync_outputs
  echo "done — run tools/launch_web.sh to view in browser, or $PY -I src/evaluation/common_report.py"
  exit 0
fi

zip_file=$1; shift
[ -f "$zip_file" ] || { echo "file not found: $zip_file"; exit 2; }
tag=""; tag_set=false; dry=false
while [ $# -gt 0 ]; do
  case "$1" in
    --tag) tag="$2"; tag_set=true; shift 2 ;;
    --dry-run) dry=true; shift ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done
$tag_set || tag=$(infer_tag "$zip_file")

process_zip "$zip_file" "$tag" "$dry"
if ! $dry; then
  sync_outputs
  echo "done — tools/launch_web.sh opens the website, or $PY -I src/evaluation/common_report.py writes the markdown report"
fi
