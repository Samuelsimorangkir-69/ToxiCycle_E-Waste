# ♻️ ToxiCycle-IoT: Sistem Smart Drop-Box E-Waste Berbasis IoT, AI, & Web Monitoring

**ToxiCycle-IoT** adalah stasiun tempat sampah pintar (*smart drop-box*) untuk memilah sampah elektronik (*e-waste*) secara otomatis dan real-time. Sistem ini menggabungkan **AI Computer Vision** di Raspberry Pi 4, **Display Kiosk LCD 7-Inch**, **Aktuator & Sensor IoT** di ESP32, serta **Website Edukasi & Telemetri** berbasis Next.js + Supabase.

Dikembangkan oleh tim **PBLIF3-PC04** — Jurusan Teknik Informatika, Politeknik Negeri Batam.

---

## 🔄 Alur Kerja Sistem (End-to-End)

```text
[Objek Diletakkan di Pintu Masuk]
       │
       ▼
[ESP32: US_TRIGGER (GPIO 23/34) polling 200 ms, stabil ~1 detik (3–15 cm)]
  └── Kirim Serial "DETECT" ke Raspberry Pi 4
       │
       ▼
[Raspberry Pi 4 (ai/infer_pi.py — Mode Standby Event-Driven)]
  ├── Standby: Kamera diam (tidak memproses YOLOv8)
  └── Saat "DETECT" diterima: buka kamera HD (1280×720), ambil 5 frame terbaik, jalankan YOLOv8n ONNX, lalu tutup kamera:
        ├── 0: Baterai (conf ≥ 65%) ──► Kirim '1' ke ESP32 ──► Kompartemen 1 (KOMP_1)
        ├── 1: PCB     (conf ≥ 45%) ──► Kirim '2' ke ESP32 ──► Kompartemen 2 (KOMP_2)
        └── Benda asing / di bawah ambang ──► Kirim '0' ke ESP32 ──► Return Tray
       │
       ▼
[ESP32 (pbl-if04/src/main.cpp, Serial 115200 baud)]
  ├── Servo 2 (D25) arahkan corong/seluncuran terlebih dahulu (35° Komp 1 | 90° Return | 145° Komp 2)
  ├── Servo 1 (D18) buka pintu penutup (90°) lalu tutup kembali (0°), cooldown 5 detik
  └── Baca Ultrasonik HC-SR04 #1/#2 & Load Cell HX711 tiap 1 menit (60 detik)
       │
       ▼
[Next.js API (POST /api/telemetry) → Database Supabase]
  ├── detection_events ──► Trigger SQL menambah total_units di compartments
  └── telemetry_logs   ──► Trigger SQL memperbarui berat, jarak, & kapasitas
```

### 📌 Pemetaan Pin ESP32 (`pbl-if04/src/main.cpp`)
| Perangkat | Pin ESP32 | Keterangan |
| :--- | :--- | :--- |
| **US_TRIGGER (HC-SR04 #3 — Pintu Masuk)** | `TRIG = GPIO 23`, `ECHO = GPIO 34` | Menghadap area pintu masuk (`3–15 cm`). `ECHO` **wajib** memakai pembagi tegangan resistor (`5V → ~3.3V`). |
| **HC-SR04 #1 (Level Komp 1 - Baterai)** | `TRIG = GPIO 13`, `ECHO = GPIO 14` | Membaca sisa ruang kompartemen 1 (tinggi kotak `25 cm`, batas penuh `<= 5.0 cm` / `>= 80%`). |
| **HC-SR04 #2 (Level Komp 2 - PCB)** | `TRIG = GPIO 27`, `ECHO = GPIO 26` | Membaca sisa ruang kompartemen 2 (tinggi kotak `25 cm`, batas penuh `<= 5.0 cm` / `>= 80%`). |
| **Load Cell HX711 #1 & #2** | `DT=32, SCK=33` & `DT=19, SCK=21` | Mengukur berat masing-masing kompartemen (gram). |
| **Servo 1 (Pintu Penutup)** | `GPIO 18` | `0°` (Tutup/Standby), `90°` (Buka menjatuhkan sampah). |
| **Servo 2 (Corong / Seluncuran)** | `GPIO 25` | `35°` (Komp 1), `90°` (Return Tray / Siaga), `145°` (Komp 2). |

---

## ⚙️ Cara Kerja Sistem Secara Rinci

### 1. Tahap Deteksi & Klasifikasi AI (Event-Driven Raspberry Pi 4 + Webcam)
1. **Mode Standby:** Kamera di Raspberry Pi dalam kondisi diam (tidak menjalankan YOLOv8) sehingga hemat CPU dan tidak mengirim spam ke database.
2. **Pemicu Sensor (`DETECT`):** ESP32 membaca sensor `US_TRIGGER` (`GPIO 23/34`) setiap `200 ms`. Ketika objek diletakkan di atas pintu penutup pada jarak **`3–15 cm`** secara stabil selama **`~1 detik`** (`5 × 200 ms`), ESP32 mengirim sinyal serial **`DETECT`** ke Raspberry Pi.
3. **Scan AI On-Demand:** Saat menerima `DETECT`, [`ai/infer_pi.py`](./ai/infer_pi.py) membuka webcam pada resolusi **HD `1280×720` (`MJPG`)**, membuang 3 frame awal agar pencahayaan stabil, mengambil **5 frame terbaik**, lalu langsung menutup kamera kembali. Model **YOLOv8n ONNX (`416×416`)** mengevaluasi hasil dengan **threshold per-kelas** (dapat diatur via `--conf-baterai` & `--conf-pcb`):
   - **`Baterai` (`conf ≥ 0.65` / 65%):** Status **`Diterima`**, `Kompartemen: 1`, Pi mengirim karakter **`'1'`** ke ESP32.
   - **`PCB` (`conf ≥ 0.45` / 45%):** Status **`Diterima`**, `Kompartemen: 2`, Pi mengirim karakter **`'2'`** ke ESP32.
   - **Benda non-elektronik / di bawah threshold:** Status **`Ditolak`**, Pi mengirim karakter **`'0'`** ke ESP32 (*Unknown Rejection System*).
*(Untuk pengujian kamera tanpa ESP32, tersedia mode `--no-serial` atau `--continuous`.)*

### 2. Tahap Pemilahan Mekanik & Sensor IoT (ESP32)
1. Firmware [`pbl-if04/src/main.cpp`](./pbl-if04/src/main.cpp) menerima perintah serial (`115200` baud) dari Raspberry Pi:
   - **Cek Kapasitas Penuh (Kotak `25 cm`):** Sebelum memilah ke Kompartemen 1 atau 2, sensor ultrasonik HC-SR04 mengecek jarak sisa. Jika `<= 5.0 cm` (keterisian `>= 80%`), objek otomatis dialihkan ke **Return Tray (`0`)**.
   - **Urutan 4 Langkah Servo:** (1) Servo 2 (`D25`) mengarahkan seluncuran ke tujuan (`35°` Komp 1 | `90°` Return Tray | `145°` Komp 2) → (2) Servo 1 (`D18`) membuka pintu penahan (`90°`) selama `1.2` detik → (3) Servo 1 menutup (`0°`) → (4) Servo 2 kembali siaga (`90°`), lalu ESP32 mengirim **`[SELESAI]`** dan menunggu *cooldown* `5 detik` sebelum kembali ke mode **Standby**. *(Servo digerakkan satu per satu lalu di-`detach()` untuk mencegah lonjakan arus).*
2. **Telemetri Hemat Database (Tiap 1 Menit):** Setiap `60.000 ms` (1 menit), ESP32 membaca kedua sensor **Ultrasonik HC-SR04** (jarak/persen terisi dari tinggi kotak `25 cm`) dan kedua **Load Cell HX711** (berat dalam gram), lalu mengirim 1 baris `DATA | K1: ... || K2: ...` ke Raspberry Pi.

### 3. Tahap Pengiriman Data & Penyimpanan Database (Next.js API → Supabase)
1. Ketika terjadi deteksi final atau telemetri 3-menitan dari ESP32, `infer_pi.py` mengirim `POST` JSON ke [`src/app/api/telemetry/route.js`](./src/app/api/telemetry/route.js) dengan header `x-device-key`.
2. Jika server Next.js sedang tidak aktif, mode *offline-safe* tetap menjaga kamera dan servo berjalan normal tanpa macet.
3. Saat diterima API, data disimpan ke **Supabase** ([`database/setup_all.sql`](./database/setup_all.sql)):
   - `detection_events` memicu trigger SQL `trg_sync_units_after_detection` untuk menambah `total_units` di `compartments`.
   - `telemetry_logs` memicu trigger SQL `trg_sync_compartment_after_telemetry` untuk memperbarui `ultrasonic_cm`, `capacity_percent`, `weight_kg`, dan status node di `compartments` & `stations`.

### 4. Website Publik & Admin (Next.js 16.5.3)
- **Landing Page (`/` — [`LandingPage.jsx`](./src/frontend/components/LandingPage.jsx)):** Menampilkan alur masuk 2 kompartemen (**Baterai** & **PCB**), tombol **Manfaatkan** (isi kebutuhan `unit`/`kg` & lokasi penjemputan → redirect WhatsApp Admin), serta galeri **Inspirasi Pemanfaatan** + tutorial modal **Mari buat** untuk 6 ide peningkat valuasi.
- **Dashboard Admin (`/admin`, login di `/login`):** Terhubung langsung ke data live **Supabase** melalui `GET /api/telemetry` untuk menampilkan 2 kompartemen aktif (**Baterai** & **PCB**), status sensor (`NORMAL` / `FULL` / `SENSOR_ERROR`), log deteksi AI real-time, pusat kontrol hardware, harga acuan, dan mitra daur ulang *(dengan fallback otomatis ke data simulasi lokal bila `.env` Supabase belum diisi)*.

---

## 🧩 Komponen Utama Proyek

1. **Raspberry Pi 4 — AI Vision (`ai/`):**
   - `infer_pi.py` & `display.html`: Berjalan dalam mode **Event-Driven** (standby menunggu sinyal `DETECT` dari ESP32, lalu membuka kamera HD `1280×720` dan memindai 5 frame menggunakan `models/best.onnx` dengan **mAP50 95.6%**, **Precision 94.8%**, **Recall 86.5%**, serta threshold per-kelas `Baterai ≥ 0.65` dan `PCB ≥ 0.45`). Mengirim perintah `'1'`/`'2'`/`'0'` ke ESP32 (`115200` baud), meneruskan log deteksi & telemetri ke `/api/telemetry`, dan menyajikan **Display Kiosk LCD 7-Inch** (`LocalDisplayServer` di `http://127.0.0.1:8080`, kualitas JPEG `85`).
   - `display.html`: Antarmuka layar **LCD 7-Inch** yang menampilkan kamera live, status `Diterima` / `Ditolak`, `Klasifikasi`, `Jenis Sampah`, `Kompartemen`, dan pesan dampak lingkungan.
   - `setup_autostart_pi.sh` & `setup_kiosk_lcd.sh`: Menjalankan AI (`toxicycle-ai.service`) dan Chromium mode layar penuh otomatis saat Raspberry Pi dinyalakan.

2. **ESP32 — Kontrol Servo & Sensor (`pbl-if04/`):**
   - `src/main.cpp`: Membaca `US_TRIGGER` (`GPIO 23/34`) setiap `200 ms`, mengirim `DETECT` saat objek stabil `~1 detik` (`3–15 cm`), menggerakkan 2 motor servo secara bergantian (anti-lonjakan arus), mengecek batas penuh kompartemen (`<= 5.0 cm` untuk kotak `25 cm`) sebelum menjatuhkan barang, serta mengirim pembacaan jarak & berat tiap **1 menit (`60000 ms`)**.

3. **Website Next.js & Database Supabase (`src/`, `database/`):**
   - **Landing Page (`/`):** Halaman publik untuk mengenalkan sistem 2 kompartemen (*Baterai* & *PCB*), tombol **Manfaatkan** (form kebutuhan `unit`/`kg` & lokasi penjemputan → redirect WhatsApp), serta galeri **Inspirasi Pemanfaatan** dengan tutorial modal **Mari buat**.
   - **Endpoint IoT (`/api/telemetry`):** Menerima event deteksi dan telemetri sensor dari Raspberry Pi menggunakan header `x-device-key` dan menyimpannya ke PostgreSQL **Supabase** (`database/setup_all.sql`).
   - **Dashboard Admin (`/admin`, login di `/login`):** Panel monitoring admin (telemetri, detail kompartemen, mitra daur ulang, perangkat keras, dan harga acuan).

---

## 📁 Struktur Direktori

```text
ToxiCycle_E-Waste/
├── src/                  # Next.js App Router (Landing Page, Admin Dashboard, /api/telemetry)
├── database/             # SQL Supabase (setup_all.sql, schema.sql, seed.sql)
├── ai/                   # Paket Raspberry Pi (infer_pi.py, display.html, installer & autostart)
├── pbl-if04/             # Firmware ESP32 PlatformIO (src/main.cpp)
├── docs/                 # Dokumentasi & laporan proyek PBL
├── public/               # Aset gambar landing page, brand, font lokal, & PWA
├── start-server.bat      # Launcher cepat server Next.js LAN mode di Windows
└── .env.example          # Template konfigurasi environment
```

---

## 🚀 Panduan Setup & Menjalankan

### 1. Setup Database Supabase & Server Web (Laptop Windows)

1. **Install dependensi & siapkan `.env.local`:**
   ```powershell
   npm install
   copy .env.example .env.local
   ```
   Isi `.env.local` dengan `NEXT_PUBLIC_SUPABASE_URL` (`https://<ref>.supabase.co`, tanpa `/rest/v1/`), `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `TOXICYCLE_DEVICE_API_KEY`, dan `NEXT_PUBLIC_WHATSAPP_ADMIN`.

2. **Buat seluruh tabel & data awal (1x saja):**
   Buka **Supabase Dashboard → SQL Editor → New Query**, tempel isi [`database/setup_all.sql`](./database/setup_all.sql), lalu klik **Run**.

3. **Buka port `3000` di Windows Firewall (1x saja, PowerShell Administrator):**
   ```powershell
   New-NetFirewallRule -DisplayName "ToxiCycle NextJS 3000" -Direction Inbound -LocalPort 3000 -Protocol TCP -Action Allow
   ```

4. **Jalankan server web LAN mode:**
   Klik 2x [`start-server.bat`](./start-server.bat) atau jalankan di PowerShell:
   ```powershell
   npm run dev:lan
   ```

---

### 2. Upload Firmware ESP32 (`pbl-if04/`)

1. Colokkan ESP32 ke USB laptop, buka folder `pbl-if04/` di VS Code + PlatformIO (atau terminal), lalu jalankan:
   ```powershell
   pio run -d pbl-if04 -t upload
   ```
2. Cabut ESP32 dari laptop dan colokkan ke port USB **Raspberry Pi** *(pastikan catu daya servo memakai adaptor 5V eksternal terpisah agar USB Raspberry Pi tidak drop)*.

<details>
<summary>Ringkasan Pinout ESP32 (pbl-if04/src/main.cpp)</summary>

| Komponen | Pin ESP32 | Keterangan |
| :--- | :--- | :--- |
| Ultrasonik 3 (`US_TRIGGER` - Pintu Masuk) | `TRIG = D23`, `ECHO = D34` | Polling `200 ms`, stabil `~1 detik` (`3–15 cm` → `DETECT`, Echo pakai *voltage divider*) |
| Ultrasonik 1 (Komp 1 - Baterai) | `TRIG = D13`, `ECHO = D14` | Batas penuh `<= 5.0 cm` (kotak `25 cm`, penuh `>= 80%`) |
| Ultrasonik 2 (Komp 2 - PCB) | `TRIG = D27`, `ECHO = D26` | Batas penuh `<= 5.0 cm` (kotak `25 cm`, penuh `>= 80%`) |
| Load Cell 1 (HX711 - Baterai) | `DT = D32`, `SCK = D33` | Kalibrasi `420.0`, auto-tare |
| Load Cell 2 (HX711 - PCB) | `DT = D19`, `SCK = D21` | Kalibrasi `420.0`, auto-tare |
| Servo 1 (Pintu Penahan) | `PWM = D18` | `0°` tutup, `90°` buka |
| Servo 2 (Seluncuran Diverter) | `PWM = D25` | `35°` Komp 1, `90°` Return, `145°` Komp 2 |

</details>

---

### 3. Deploy & Auto-Start di Raspberry Pi (`ai/`)

1. **Kirim folder `ai/` dari PowerShell Windows ke Raspberry Pi:**
   ```powershell
   scp -r .\ai admin@<IP_RASPBERRY>:~/
   ```
2. **Install environment AI (1x saja di SSH Raspberry Pi):**
   ```bash
   cd ~/ai
   sed -i 's/\r$//' install_pi.sh run_full_pi.sh setup_autostart_pi.sh setup_kiosk_lcd.sh
   bash install_pi.sh
   ```
3. **Aktifkan Auto-Start AI & Display Kiosk LCD 7-Inch (1x saja):**
   ```bash
   bash setup_autostart_pi.sh
   bash setup_kiosk_lcd.sh
   ```
   > **Aturan IP Server:** Jika IP laptop berubah, edit `TOXICYCLE_API_URL` di `~/ai/.env.pi` lalu jalankan `sudo systemctl restart toxicycle-ai`.

4. **Akses Display LCD:**
   - **Di LCD 7-Inch Raspberry Pi:** Terbuka otomatis layar penuh di `http://127.0.0.1:8080`.
   - **Dari browser laptop:** Buka `http://<IP_RASPBERRY>:8080`.

---

## 🛠️ Perintah Operasional & Troubleshooting

| Kebutuhan / Kendala | Perintah / Solusi |
| :--- | :--- |
| Lihat log AI & ESP32 live di Pi | `sudo journalctl -u toxicycle-ai -f` |
| Cek status / restart service di Pi | `sudo systemctl status toxicycle-ai` / `sudo systemctl restart toxicycle-ai` |
| Uji koneksi Pi → Laptop API | `curl -i http://<IP_LAPTOP>:3000/api/telemetry` |
| `No space left on device` saat install | `rm -rf ~/.cache/pip /tmp/pip-* && sudo apt-get clean` lalu jalankan `bash install_pi.sh` |
| `Permission denied: '/dev/ttyUSB0'` | `sudo usermod -aG dialout,video $USER` lalu logout & login SSH ulang |
| Kamera tidak terdeteksi / putus (`errno=19`) | Cek `lsusb` & `v4l2-ctl --list-devices`; pastikan servo tidak menarik daya dari USB Raspberry Pi |

---

**Kelompok PBLIF3-PC04**  
- Samuel Simorangkir (AI & Backend Integration)  
- Cristh Valdo Aritonang (IoT Engineering & Frontend Dashboard)  

*Copyright © 2026 Jurusan Teknik Informatika - Politeknik Negeri Batam.*
