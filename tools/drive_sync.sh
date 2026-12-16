#!/usr/bin/env bash
# Sync the CardioEdgeAI project (excluding .venv, data/.cache, and extracted raw
# folders) to Google Drive using rclone, with optional Colab bundle sync and a
# systemd user timer for automatic background synchronization on Linux.
#
# Usage:
#   tools/drive_sync.sh                  # sync project -> gdrive:CardioEdgeAI
#   tools/drive_sync.sh --dry-run        # preview what would be uploaded
#   tools/drive_sync.sh --with-colab     # also update gdrive:cardio_colab/
#   tools/drive_sync.sh --pull-colab     # download cardio_results_*.zip here
#   tools/drive_sync.sh --install-timer  # enable 30-min auto-sync via systemd
#   tools/drive_sync.sh --remove-timer   # disable the auto-sync timer
set -euo pipefail
cd "$(dirname "$0")/.."

REMOTE="${DRIVE_REMOTE:-gdrive}"
REMOTE_DIR="${DRIVE_PROJECT_DIR:-CardioEdgeAI}"
COLAB_DIR="${DRIVE_COLAB_DIR:-cardio_colab}"
FILTER="tools/drive_sync.filter"
LOCK="/tmp/cardioedgeai_drive_sync.lock"
UNIT_DIR="${HOME}/.config/systemd/user"
SERVICE_NAME="cardioedgeai-sync"

dry=false
with_colab=false
pull_colab=false
install_timer=false
remove_timer=false

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=true; shift ;;
    --with-colab) with_colab=true; shift ;;
    --pull-colab) pull_colab=true; shift ;;
    --install-timer) install_timer=true; shift ;;
    --remove-timer) remove_timer=true; shift ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done

install_systemd_timer() {
  mkdir -p "$UNIT_DIR"
  cat > "${UNIT_DIR}/${SERVICE_NAME}.service" <<EOF
[Unit]
Description=CardioEdgeAI Google Drive Sync (rclone)
After=network-online.target

[Service]
Type=oneshot
ExecStart=$(pwd)/tools/drive_sync.sh --with-colab
EOF
  cat > "${UNIT_DIR}/${SERVICE_NAME}.timer" <<EOF
[Unit]
Description=Auto-sync CardioEdgeAI to Google Drive every 30 minutes

[Timer]
OnBootSec=3min
OnUnitActiveSec=30min
Persistent=true

[Install]
WantedBy=timers.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now "${SERVICE_NAME}.timer"
  echo "Auto-sync timer installed and started (every 30 min):"
  systemctl --user list-timers "${SERVICE_NAME}.timer" --no-pager
}

remove_systemd_timer() {
  systemctl --user disable --now "${SERVICE_NAME}.timer" 2>/dev/null || true
  rm -f "${UNIT_DIR}/${SERVICE_NAME}.service" "${UNIT_DIR}/${SERVICE_NAME}.timer"
  systemctl --user daemon-reload
  echo "Auto-sync timer removed."
}

if $remove_timer; then
  remove_systemd_timer
  exit 0
fi

if ! command -v rclone >/dev/null 2>&1; then
  echo "ERROR: rclone is not installed."
  echo "Install it once with:  sudo apt update && sudo apt install -y rclone"
  echo "Then authorize Drive:  rclone config  (create a 'drive' remote named '${REMOTE}')"
  exit 1
fi

if ! rclone listremotes | grep -qx "${REMOTE}:"; then
  echo "ERROR: rclone remote '${REMOTE}:' is not configured yet."
  echo "Run: rclone config  -> New remote -> name: ${REMOTE} -> Storage: drive"
  exit 1
fi

if $install_timer; then
  install_systemd_timer
  exit 0
fi

exec 9>"$LOCK"
flock -n 9 || { echo "Another drive_sync.sh run is already in progress."; exit 0; }

flags=(--update --transfers 4 --checkers 8 --stats 15s --stats-one-line)
$dry && flags+=(--dry-run -v)

if $pull_colab; then
  echo "=== Pulling Colab result zips from ${REMOTE}:${COLAB_DIR}/ ==="
  rclone copy "${REMOTE}:${COLAB_DIR}" . "${flags[@]}" \
    --include "cardio_results_*.zip"
  exit 0
fi

echo "=== Syncing CardioEdgeAI -> ${REMOTE}:${REMOTE_DIR}/ ==="
rclone copy . "${REMOTE}:${REMOTE_DIR}" "${flags[@]}" --filter-from "$FILTER"

if $with_colab; then
  tools/colab_bundle.sh
  echo "=== Syncing Colab bundle -> ${REMOTE}:${COLAB_DIR}/ ==="
  rclone copy "data/.cache/colab" "${REMOTE}:${COLAB_DIR}" "${flags[@]}" \
    --include "/code.zip" \
    --include "/master_train.npz" \
    --include "/master_rhythm.npz" \
    --include "/nstdb_noise.npz" \
    --include "/nstdb_stress.npz"
  rclone copyto "notebooks/Train_Common_Colab.ipynb" \
    "${REMOTE}:${COLAB_DIR}/Train_Common_Colab.ipynb" "${flags[@]}"
fi

echo "=== Done ==="
