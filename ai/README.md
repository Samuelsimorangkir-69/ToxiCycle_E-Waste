# Modul AI ToxiCycle-IoT untuk Raspberry Pi 4 (2 Kompartemen: Baterai & PCB)

Folder ini berisi paket siap pakai untuk menjalankan deteksi e-waste secara real-time di **Raspberry Pi 4**.

## Pemetaan Kelas, Trigger Event-Driven (`US_TRIGGER`), & Perintah Serial (`pbl-if04`)

- **Mode Standby (Event-Driven)**: Saat terhubung ke ESP32, kamera Raspberry Pi diam (tidak memproses YOLOv8) sampai ESP32 mengirim sinyal **`DETECT`** (`US_TRIGGER` stabil `3–15 cm` selama `~1 detik`).
- **Saat `DETECT` diterima**: Pi membuka kamera pada resolusi **HD `1280×720` (`MJPG`)**, mengambil frame terbaik (`5` frame), menjalankan inferensi YOLOv8n (`best.onnx`), lalu menutup kamera kembali.
- `0`: **Baterai** (`--conf-baterai`, default **`0.65` / 65%**) → `Kompartemen 1` (`KOMP_1`) → kirim `'1'` ke ESP32
- `1`: **PCB** (`--conf-pcb`, default **`0.45` / 45%**) → `Kompartemen 2` (`KOMP_2`) → kirim `'2'` ke ESP32
- **Di bawah threshold / Benda Non-Elektronik**: Ditolak sebagai `UNKNOWN / BUKAN E-WASTE` (`RETURN_TRAY`) → kirim `'0'` ke ESP32
- **Display LCD 7-Inch**: `LocalDisplayServer` aktif otomatis di `http://127.0.0.1:8080` (`--ui-port 8080`, atau `--no-ui` untuk menonaktifkan).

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
- Kirim hasil deteksi & telemetri sensor ke server Next.js / Supabase:
  ```bash
  python3 ai/infer_pi.py --source 0 --headless --show-esp-log --api-url http://<IP_LAPTOP>:3000/api/telemetry --device-key tc_pblif3_pc04_device_key_2026
  ```
- Tampilkan juga pembacaan sensor Ultrasonik & Load Cell dari ESP32:
  ```bash
  python3 ai/infer_pi.py --source 0 --headless --show-esp-log
  ```
- Tes kamera terus-menerus tanpa menyambungkan ESP32:
  ```bash
  python3 ai/infer_pi.py --source 0 --headless --no-serial
  ```
- Jika memakai **Pi Camera CSI** pada Raspberry Pi OS terbaru dan `--source 0` tidak terbuka langsung, jalankan dengan awalan `libcamerify`:
  ```bash
  libcamerify python3 ai/infer_pi.py --source 0 --headless
  ```
- Sesuaikan threshold per-kelas atau matikan UI LCD lokal:
  ```bash
  python3 ai/infer_pi.py --source 0 --headless --conf-baterai 0.65 --conf-pcb 0.45 --ui-port 8080
  ```
- Untuk uji pada 1 file gambar:
  ```bash
  python3 ai/infer_pi.py --source contoh_gambar.jpg --conf 0.50
  ```
