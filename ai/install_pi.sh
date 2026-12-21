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

echo "[3/4] Memperbarui pip dan memasang PyTorch CPU-only + library inferensi..."
"${VENV_DIR}/bin/pip" install --no-cache-dir --upgrade pip
"${VENV_DIR}/bin/pip" install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
"${VENV_DIR}/bin/pip" install --no-cache-dir -r "${SCRIPT_DIR}/requirements-pi.txt"

mkdir -p "${SCRIPT_DIR}/models"

if getent group dialout >/dev/null 2>&1 && ! id -nG "$USER" | grep -qw dialout; then
  echo "Menambahkan user '$USER' ke grup 'dialout' untuk akses port USB Serial ESP32..."
  sudo usermod -aG dialout "$USER" || true
  echo "Catatan: logout/login SSH ulang setelah ini agar izin grup dialout aktif."
fi

echo "[4/4] Instalasi selesai!"
echo ""
echo "Cara menjalankan di Raspberry Pi:"
echo "  1. Pastikan file model (best.onnx atau best.pt) ada di: ${SCRIPT_DIR}/models/"
echo "  2. Sambungkan kabel USB dari ESP32 (pbl-if04) ke Raspberry Pi"
echo "  3. Aktifkan venv : source ai/.venv/bin/activate"
echo "  4. Jalankan kamera + kontrol ESP32: python3 ai/infer_pi.py --source 0 --headless"
echo "     (atau tambah --no-serial jika ingin tes kamera tanpa ESP32)"
