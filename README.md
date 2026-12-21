# ♻️ ToxiCycle-IoT: Sistem Smart Drop-Box E-Waste Berbasis IoT & AI

**ToxiCycle-IoT** adalah tempat sampah pintar (*smart drop-box*) untuk pemilahan sampah elektronik (*e-waste*) otomatis secara real-time, lengkap dengan website edukasi/pemanfaatan e-waste dan dashboard monitoring admin. Dikembangkan oleh tim **PBLIF3-PC04** (Teknik Informatika, Politeknik Negeri Batam).

---

## 🌐 Arsitektur Sistem

1. **AI & Computer Vision (`ai/` — Raspberry Pi 4):** Membaca kamera tray (*USB Webcam / Pi Camera*), menjalankan model **YOLOv8n ONNX** (`416×416`), mengendalikan arah pemilahan ke ESP32 via Serial (`115200` baud), dan mengirim data ke API server.
2. **IoT Controller (`pbl-if04/` — ESP32):** Menggerakkan 2 motor servo (pintu penahan & seluncuran diverter), membaca sensor **Ultrasonik HC-SR04**, dan menimbang berat via **Load Cell + HX711** (kirim telemetri tiap 2 menit).
3. **Web App & API (`src/` — Next.js 16 + Supabase):**
   - **Landing Page (`/`):** Edukasi alur masuk 2 kompartemen, tombol **Manfaatkan** (isi kebutuhan `unit`/`kg` & lokasi penjemputan → redirect WhatsApp), galeri **Inspirasi Pemanfaatan** (6 ide peningkat valuasi + modal tutorial **Mari buat**), dan pengalih tema gelap/terang.
   - **Dashboard Admin (`/admin`, login di `/login`):** Monitoring telemetri, detail kompartemen, mitra daur ulang, perangkat keras, dan harga acuan.
   - **Endpoint IoT (`/api/telemetry`):** Menerima event deteksi AI (`detection`) dan telemetri sensor (`telemetry`) ke **Supabase**.

---

## 📊 Pemetaan Kategori & Logika Penolakan AI

Model prototipe aktif (`ai/models/best.onnx`, **Precision 94.8%**, **Recall 86.5%**, **mAP50 95.6%**):

| Kelas AI | Perintah Serial | Tujuan Aktuator | Keterangan |
| :--- | :---: | :--- | :--- |
| `0: Baterai` (`conf ≥ 0.50`) | `'1'` | **Kompartemen 1** (`KOMP_1`) | Baterai & Power Bank |
| `1: PCB` (`conf ≥ 0.50`) | `'2'` | **Kompartemen 2** (`KOMP_2`) | Papan Sirkuit Cetak |
| Benda asing / `conf < 0.50` | `'0'` | **Return Tray** (`RETURN_TRAY`) | Ditolak (`UNKNOWN / BUKAN E-WASTE`) |
| Tray kosong (`IDLE`) | `-` | Standby | Servo diam menunggu objek |

---

## 📁 Struktur Direktori Utama

```text
ToxiCycle_E-Waste/
├── src/                  # Next.js App Router (Landing Page, Admin Dashboard, /api/telemetry)
├── database/             # SQL Supabase (setup_all.sql, schema.sql, seed.sql)
├── ai/                   # Paket siap pakai untuk Raspberry Pi (infer_pi.py, install_pi.sh, run_full_pi.sh, models/)
├── pbl-if04/             # Firmware ESP32 PlatformIO (src/main.cpp)
├── toxicycle-ai-vision/  # Workspace training dataset YOLOv8 lokal
├── public/               # Aset gambar, font lokal, & konfigurasi PWA
└── .env.example          # Template konfigurasi environment
```

---

## 🚀 Panduan Setup Cepat (Dari Nol Sampai Jalan)

### 1. Setup Database Supabase & Web Next.js (Laptop)

1. **Install dependensi & buat `.env.local`:**
   ```powershell
   npm install
   copy .env.example .env.local
   ```
2. **Isi `.env.local`:**
   - `NEXT_PUBLIC_SUPABASE_URL`: URL utama project Supabase (`https://<project-ref>.supabase.co`, **tanpa** `/rest/v1/`)
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`: *Publishable / Anon Key*
   - `SUPABASE_SERVICE_ROLE_KEY`: *Secret / Service Role Key*
   - `TOXICYCLE_DEVICE_API_KEY`: Kunci rahasia perangkat (harus sama dengan yang dipakai di Raspberry Pi)
   - `NEXT_PUBLIC_WHATSAPP_ADMIN`: Nomor WhatsApp admin untuk tombol **Manfaatkan** (format `628...`)
3. **Buat tabel & data awal di Supabase (1x saja):**
   - Buka **Supabase Dashboard → SQL Editor → New Query**.
   - Salin seluruh isi [`database/setup_all.sql`](./database/setup_all.sql), tempel, lalu klik **Run** hingga muncul *Success*.
4. **Jalankan server Next.js (mode LAN agar bisa diakses Raspberry Pi):**
   ```powershell
   npm run dev:lan
   ```
   *(Server berjalan di port `3000`. Jika muncul pop-up Windows Firewall, klik **Allow**).*

---

### 2. Upload Firmware ke ESP32 (`pbl-if04/`)

1. Buka folder **`ToxiCycle_E-Waste\pbl-if04`** di **VS Code** yang sudah terpasang ekstensi **PlatformIO IDE**.
2. Colokkan ESP32 ke USB laptop → klik **Upload** (atau `pio run -t upload`). *(Jika muncul `Connecting........_____`, tahan tombol **BOOT** di ESP32 1–2 detik).*
3. Cabut ESP32 dari laptop lalu colokkan ke port USB **Raspberry Pi**.

<details>
<summary>Ringkasan Pin ESP32 (pbl-if04/src/main.cpp)</summary>

| Komponen | Pin ESP32 | Keterangan |
| :--- | :--- | :--- |
| Ultrasonik 1 (Komp 1 - Baterai) | `TRIG = D13`, `ECHO = D14` | Batas penuh `<= 10.0 cm` |
| Ultrasonik 2 (Komp 2 - PCB) | `TRIG = D27`, `ECHO = D26` | Batas penuh `<= 10.0 cm` |
| Load Cell 1 (HX711 - Baterai) | `DT = D32`, `SCK = D33` | Kalibrasi `420.0`, auto-tare |
| Load Cell 2 (HX711 - PCB) | `DT = D19`, `SCK = D21` | Kalibrasi `420.0`, auto-tare |
| Servo 1 (Pintu Penahan) | `PWM = D18` | `0°` tutup, `90°` buka |
| Servo 2 (Seluncuran Diverter) | `PWM = D25` | `35°` Komp 1, `90°` Return, `145°` Komp 2 |

</details>

---

### 3. Upload & Install Modul AI di Raspberry Pi (`ai/`)

1. **Dari PowerShell Windows**, kirim folder `ai/` ke direktori home Raspberry Pi:
   ```powershell
   scp -r .\ai <username_pi>@<ip_raspberry>:~/
   # Contoh: scp -r .\ai admin@172.20.10.3:~/
   ```
2. **Masuk SSH ke Raspberry Pi** dan jalankan installer (1x saja, butuh internet):
   ```bash
   ssh <username_pi>@<ip_raspberry>
   cd ~/ai
   sed -i 's/\r$//' install_pi.sh run_full_pi.sh
   bash install_pi.sh
   ```
   *(Installer memakai **PyTorch CPU-only** dan `--no-cache-dir` agar hemat penyimpanan SD Card, sekaligus mendaftarkan user ke grup `dialout`).*
3. Tambahkan akses grup serial & kamera lalu login ulang SSH:
   ```bash
   sudo usermod -aG dialout,video $USER
   exit
   ```

---

### 4. Menjalankan Sistem (Mode Lengkap)

1. Pastikan di **Laptop** sudah berjalan: `npm run dev:lan`
2. Pastikan di [`ai/run_full_pi.sh`](./ai/run_full_pi.sh) nilai `API_URL` (`http://<IP_LAPTOP>:3000/api/telemetry`) dan `DEVICE_KEY` sudah sesuai dengan `.env.local` laptop.
3. Di **SSH Raspberry Pi**, jalankan satu perintah:
   ```bash
   bash ~/ai/run_full_pi.sh
   ```
   *(Atau ganti index kamera jika bukan `0`, misal: `bash ~/ai/run_full_pi.sh 1`).*

<details>
<summary>Opsi Perintah Manual infer_pi.py (Tes Kamera / Tanpa Server / 1 Foto)</summary>

```bash
cd ~/ai
source .venv/bin/activate

# 1. Kamera + ESP32 saja (tanpa kirim ke API server)
python3 infer_pi.py --source 0 --headless --show-esp-log

# 2. Tes kamera saja tanpa ESP32
python3 infer_pi.py --source 0 --headless --no-serial

# 3. Jika memakai Pi Camera CSI di Raspberry Pi OS terbaru
libcamerify python3 infer_pi.py --source 0 --headless

# 4. Uji coba 1 file foto
python3 infer_pi.py --source contoh_baterai.jpg --conf 0.50
```

</details>

---

## 🛠️ Troubleshooting Cepat

| Masalah | Penyebab & Solusi |
| :--- | :--- |
| `No space left on device` saat install di Pi | Bersihkan cache dengan `rm -rf ~/.cache/pip /tmp/pip-* && sudo apt-get clean`, cek sisa disk `df -h`, lalu pakai [`ai/install_pi.sh`](./ai/install_pi.sh) terbaru (PyTorch CPU-only + `--no-cache-dir`). |
| `Permission denied: '/dev/ttyUSB0'` | User belum masuk grup `dialout`. Jalankan `sudo usermod -aG dialout $USER`, lalu `exit` dan login SSH ulang. |
| `Gagal membuka kamera/sumber video: 0` | Cek `ls -l /dev/video*` dan `sudo fuser -v /dev/video0` (pastikan tidak dipakai proses lain), pastikan user masuk grup `video`, atau ganti index ke `--source 1`. |
| `Could not find the table 'public.stations'` | SQL di [`database/setup_all.sql`](./database/setup_all.sql) belum dijalankan di **Supabase SQL Editor**. |

---

**Kelompok PBLIF3-PC04**  
- Samuel Simorangkir (AI & Backend Integration)  
- Cristh Valdo Aritonang (IoT Engineering & Frontend Dashboard)  

*Copyright © 2026 Jurusan Teknik Informatika - Politeknik Negeri Batam.*
