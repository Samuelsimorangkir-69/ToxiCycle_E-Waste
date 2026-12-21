#!/usr/bin/env bash
set -euo pipefail

# Setup Kiosk Fullscreen Browser untuk LCD 7-Inch Raspberry Pi
# Otomatis membuka tampilan ToxiCycle IoT (http://127.0.0.1:8080) layar penuh saat boot desktop.

RUN_USER="${SUDO_USER:-$USER}"
USER_HOME="$(eval echo "~${RUN_USER}")"
UI_URL="${1:-http://127.0.0.1:8080}"
AUTOSTART_DIR="${USER_HOME}/.config/autostart"
DESKTOP_FILE="${AUTOSTART_DIR}/toxicycle-kiosk.desktop"

echo "=== Mengatur Tampilan Kiosk LCD 7-Inch ToxiCycle-IoT ==="

BROWSER_BIN=""
for candidate in chromium-browser chromium google-chrome; do
  if command -v "${candidate}" >/dev/null 2>&1; then
    BROWSER_BIN="${candidate}"
    break
  fi
done

if [ -z "${BROWSER_BIN}" ]; then
  echo "[1/2] Memasang Chromium Browser..."
  sudo apt-get update -y
  sudo apt-get install -y chromium-browser || sudo apt-get install -y chromium
  BROWSER_BIN="$(command -v chromium-browser || command -v chromium)"
else
  echo "[1/2] Browser terdeteksi: ${BROWSER_BIN}"
fi

mkdir -p "${AUTOSTART_DIR}"

cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Type=Application
Name=ToxiCycle IoT LCD Display
Comment=Menampilkan frontend 7-inch LCD Smart Drop-Box ToxiCycle
Exec=bash -c 'for i in $(seq 1 30); do curl -s -o /dev/null ${UI_URL} && break; sleep 1; done; exec ${BROWSER_BIN} --kiosk --noerrdialogs --disable-infobars --no-first-run --check-for-update-interval=31536000 ${UI_URL}'
Terminal=false
X-GNOME-Autostart-enabled=true
EOF

echo "[2/2] Autostart desktop kiosk dibuat di: ${DESKTOP_FILE}"
echo ""
echo "✅ Selesai! Saat Raspberry Pi menyala ke desktop LCD 7-inch,"
echo "   layar otomatis membuka ${UI_URL} dalam mode fullscreen kiosk."
echo ""
echo "Tips:"
echo "  • Keluar dari mode fullscreen kiosk: tekan Alt + F4 atau Ctrl + W"
echo "  • Uji buka dari browser sekarang: ${BROWSER_BIN} --kiosk ${UI_URL} &"
