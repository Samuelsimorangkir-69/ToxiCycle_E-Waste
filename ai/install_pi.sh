#!/usr/bin/env bash
set -euo pipefail

# Installer cepat ToxiCycle-IoT AI (2 Kompartemen: Baterai & PCB) untuk Raspberry Pi OS
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"

echo "=== Setup Environment AI ToxiCycle-IoT (Raspberry Pi) ==="

if command -v apt-get >/dev/null 2>&1; then
  echo "[1/4] Memeriksa dependensi sistem (OpenCV & Python venv)..."
  sudo apt-get update -y
  sudo apt-get install -y python3-venv python3-pip libgl1 libglib2.0-0
else
  echo "[1/4] Melewati apt-get (bukan sistem Debian/Raspberry Pi OS)."
fi

echo "[2/4] Membuat virtual environment di ${VENV_DIR}..."
python3 -m venv "${VENV_DIR}"

echo "[3/4] Memperbarui pip dan memasang library inferensi..."
"${VENV_DIR}/bin/pip" install --upgrade pip
"${VENV_DIR}/bin/pip" install -r "${SCRIPT_DIR}/requirements-pi.txt"

mkdir -p "${SCRIPT_DIR}/models"

echo "[4/4] Instalasi selesai!"
echo ""
echo "Cara menjalankan di Raspberry Pi:"
echo "  1. Pastikan file model (best.onnx atau best.pt) ada di: ${SCRIPT_DIR}/models/"
echo "  2. Aktifkan venv : source ai/.venv/bin/activate"
echo "  3. Jalankan kamera: python3 ai/infer_pi.py --source 0 --headless"
