#!/usr/bin/env bash
set -euo pipefail

# Launcher Mode Lengkap ToxiCycle-IoT: Kamera + ESP32 + API Next.js/Supabase
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -f "${SCRIPT_DIR}/.env.pi" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${SCRIPT_DIR}/.env.pi"
  set +a
fi

SOURCE="${1:-${TOXICYCLE_CAMERA_SOURCE:-0}}"
API_URL="${TOXICYCLE_API_URL:-http://172.20.10.2:3000/api/telemetry}"
DEVICE_KEY="${TOXICYCLE_DEVICE_API_KEY:-tc_pblif3_pc04_device_key_2026}"
STATION_CODE="${TOXICYCLE_STATION_CODE:-TC-PBL-01}"
UI_PORT="${TOXICYCLE_UI_PORT:-8080}"

if [ ! -f "${SCRIPT_DIR}/.venv/bin/activate" ]; then
  echo "Error: Virtual environment .venv belum ada. Jalankan 'bash ${SCRIPT_DIR}/install_pi.sh' terlebih dahulu."
  exit 1
fi

export PYTHONUNBUFFERED=1
source "${SCRIPT_DIR}/.venv/bin/activate"

echo "=== Menjalankan Mode Lengkap ToxiCycle-IoT ==="
echo "Kamera Source : ${SOURCE}"
echo "API Endpoint  : ${API_URL}"
echo "Station Code  : ${STATION_CODE}"
echo "LCD Display   : http://127.0.0.1:${UI_PORT}"
echo ""

exec python3 "${SCRIPT_DIR}/infer_pi.py" \
  --source "${SOURCE}" \
  --headless \
  --show-esp-log \
  --ui-port "${UI_PORT}" \
  --api-url "${API_URL}" \
  --device-key "${DEVICE_KEY}" \
  --station-code "${STATION_CODE}"
