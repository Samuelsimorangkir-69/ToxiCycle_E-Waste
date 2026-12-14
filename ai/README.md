# Modul AI ToxiCycle-IoT untuk Raspberry Pi 4 (2 Kompartemen: Baterai & PCB)

Folder ini berisi paket siap pakai untuk menjalankan deteksi e-waste secara real-time di **Raspberry Pi 4**.

## Pemetaan Kelas, Perintah Serial ESP32 (`pbl-if04`), & Logika Penolakan

- `0`: **Baterai** → `Kompartemen 1` (`KOMP_1`) → kirim `'1'` ke ESP32
- `1`: **PCB** → `Kompartemen 2` (`KOMP_2`) → kirim `'2'` ke ESP32
- **Confidence < 0.50 (50%) / Benda Non-Elektronik di Tray**: Ditolak sebagai `UNKNOWN / BUKAN E-WASTE` (`RETURN_TRAY`) → kirim `'0'` ke ESP32
- **Tray Kosong (`IDLE`)**: Tidak mengirim perintah ke servo.

---

## Cara Install & Jalankan di Raspberry Pi 4

1. Salin seluruh folder `ai/` ini ke Raspberry Pi (atau `git pull` dari repository).
2. Upload firmware `pbl-if04/src/main.cpp` ke ESP32 lalu sambungkan kabel USB ESP32 ke Raspberry Pi.
3. Jalankan installer sekali saja:
   ```bash
   bash ai/install_pi.sh
   ```
4. Aktifkan virtual environment dan jalankan deteksi kamera + kontrol ESP32 (`115200` baud, auto-detect port USB):
   ```bash
   source ai/.venv/bin/activate
   python3 ai/infer_pi.py --source 0 --headless
   ```

Opsi tambahan:
- Tampilkan juga pembacaan sensor Ultrasonik & Load Cell dari ESP32:
  ```bash
  python3 ai/infer_pi.py --source 0 --headless --show-esp-log
  ```
- Tes kamera saja tanpa menyambungkan ESP32:
  ```bash
  python3 ai/infer_pi.py --source 0 --headless --no-serial
  ```
- Jika memakai **Pi Camera CSI** pada Raspberry Pi OS terbaru dan `--source 0` tidak terbuka langsung, jalankan dengan awalan `libcamerify`:
  ```bash
  libcamerify python3 ai/infer_pi.py --source 0 --headless
  ```
- Untuk uji pada 1 file gambar:
  ```bash
  python3 ai/infer_pi.py --source contoh_gambar.jpg --conf 0.50
  ```
