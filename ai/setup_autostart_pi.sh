#!/usr/bin/env bash
set -euo pipefail

# Setup Auto-Start Systemd Service untuk ToxiCycle-IoT di Raspberry Pi
# Setelah script ini dijalankan 1x, Raspberry Pi akan langsung menjalankan AI
# secara otomatis setiap kali dicolokkan ke listrik / reboot.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_USER="${SUDO_USER:-$USER}"
SERVICE_NAME="toxicycle-ai"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
ENV_FILE="${SCRIPT_DIR}/.env.pi"
USER_HOME="$(eval echo "~${RUN_USER}")"

echo "=== Mengatur Auto-Start ToxiCycle-IoT (${SERVICE_NAME}) ==="

if [ ! -f "${SCRIPT_DIR}/.venv/bin/activate" ]; then
  echo "Error: Virtual environment .venv belum terpasang. Jalankan 'bash ${SCRIPT_DIR}/install_pi.sh' dulu."
  exit 1
fi

# Pastikan izin port USB Serial (ESP32) & Kamera (V4L2) aktif
sudo usermod -aG dialout,video "${RUN_USER}" || true

# Buat file konfigurasi .env.pi jika belum ada
if [ ! -f "${ENV_FILE}" ]; then
  cat > "${ENV_FILE}" <<EOF
# Konfigurasi Node Raspberry Pi ToxiCycle-IoT
TOXICYCLE_CAMERA_SOURCE=0
TOXICYCLE_API_URL=http://172.20.10.2:3000/api/telemetry
TOXICYCLE_DEVICE_API_KEY=tc_pblif3_pc04_device_key_2026
TOXICYCLE_STATION_CODE=TC-PBL-01
EOF
  echo "[1/3] File konfigurasi dibuat di: ${ENV_FILE}"
else
  echo "[1/3] Menggunakan konfigurasi yang sudah ada di: ${ENV_FILE}"
fi

# Pastikan script berizin eksekusi dan berformat LF
sed -i 's/\r$//' "${SCRIPT_DIR}/run_full_pi.sh" "${ENV_FILE}"
chmod +x "${SCRIPT_DIR}/run_full_pi.sh"

# Buat unit systemd agar jalan otomatis saat boot & restart otomatis jika USB sempat terputus
echo "[2/3] Memasang service systemd ${SERVICE_FILE}..."
sudo tee "${SERVICE_FILE}" >/dev/null <<EOF
[Unit]
Description=ToxiCycle-IoT Smart E-Waste AI & ESP32 Service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${RUN_USER}
Group=${RUN_USER}
WorkingDirectory=${SCRIPT_DIR}
Environment=PYTHONUNBUFFERED=1
ExecStartPre=/bin/sleep 5
ExecStart=/bin/bash ${SCRIPT_DIR}/run_full_pi.sh
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

# Aktifkan service dan langsung jalankan sekarang
echo "[3/3] Mengaktifkan dan menjalankan service ${SERVICE_NAME}..."
sudo systemctl daemon-reload
sudo systemctl enable "${SERVICE_NAME}"
sudo systemctl restart "${SERVICE_NAME}"

# Tambahkan ringkasan status otomatis saat login SSH interaktif (aman untuk scp)
BASHRC_FILE="${USER_HOME}/.bashrc"
MARKER="# >>> ToxiCycle-IoT SSH Status >>>"
if [ -f "${BASHRC_FILE}" ] && ! grep -q "${MARKER}" "${BASHRC_FILE}"; then
  cat >> "${BASHRC_FILE}" <<'EOF'

# >>> ToxiCycle-IoT SSH Status >>>
if [[ $- == *i* ]] && command -v systemctl >/dev/null 2>&1; then
  _tc_state="$(systemctl is-active toxicycle-ai 2>/dev/null || echo inactive)"
  echo "[ToxiCycle AI] Status service: ${_tc_state} | Live log: journalctl -u toxicycle-ai -f"
fi
# <<< ToxiCycle-IoT SSH Status <<<
EOF
fi

echo ""
echo "✅ Auto-Start berhasil diaktifkan!"
echo "Mulai sekarang, cukup colokkan listrik Raspberry Pi -> sistem AI + ESP32 otomatis berjalan."
echo ""
echo "Perintah berguna saat masuk SSH:"
echo "  • Lihat log live     : journalctl -u ${SERVICE_NAME} -f"
echo "  • Cek status service : sudo systemctl status ${SERVICE_NAME}"
echo "  • Restart service    : sudo systemctl restart ${SERVICE_NAME}"
echo "  • Stop sementara     : sudo systemctl stop ${SERVICE_NAME}"
echo "  • Ubah IP/API URL    : nano ${ENV_FILE} && sudo systemctl restart ${SERVICE_NAME}"
