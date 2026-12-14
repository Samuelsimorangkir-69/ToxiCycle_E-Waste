# ♻️ ToxiCyle-IoT: Sistem Smart Drop-Box E-Waste Berbasis IoT dan AI untuk Penilaian Persentase Toksistas serta Rekomendasi Upcyling Otomatis

## 📌 Tentang Proyek
**ToxiCycle-IoT** adalah sistem stasiun tempat sampah pintar (*smart drop-box*) yang dirancang untuk mengotomatisasi pemilahan sampah elektronik (*e-waste*) secara real-time. Proyek ini dikembangkan oleh tim **PBLIF3-PC04** Jurusan Teknik Informatika Polibatam sebagai solusi mutakhir untuk meminimalkan risiko penanganan limbah berbahaya dan meningkatkan efisiensi operasional pengelolaan sampah.

---

## 🌐 Arsitektur Sistem & Ruang Lingkup Integrasi
Proyek ini mengintegrasikan tiga pilar teknologi utama:
1. **AI & Computer Vision (Raspberry Pi):** Bertindak sebagai otak komputasi untuk menangkap citra objek di input tray, menjalankan inferensi model, dan menentukan validasi kategori objek.
2. **Internet of Things / IoT (ESP32 & Sensor fisik):** Mengendalikan aktuator mekanik (motor servo/flap diverter) untuk mengarahkan objek, mengukur berat via *Load Cell + HX711*, serta memonitor kapasitas kompartemen via sensor ultrasonik.
3. **Web Dashboard Admin (React Vite + TypeScript + Tailwind CSS):** Menyediakan antarmuka grafis untuk admin guna memantau metrik telemetri secara real-time, melihat grafik tren volume sampah, dan melacak riwayat pengumpulan.

---

## 📊 Manajemen Kompartemen Fisik & Filter Keamanan
Sistem ini membagi hasil pemilahan ke dalam **5 kompartemen penyimpanan fisik** utama berdasarkan jenis material dan risiko penanganannya:
- `Kompartemen 0`: **Baterai & PowerBank** (Kompartemen khusus penanganan risiko kimia/kebakaran)
- `Kompartemen 1`: **Keyboard & Mouse** (Perangkat input eksternal)
- `Kompartemen 2`: **Kabel** (Kabel data, kabel daya, dll)
- `Kompartemen 3`: **Charger** (Adaptor daya dan kepala charger)
- `Kompartemen 4`: **PCB** (Papan sirkuit elektronik cetak)

### 🔒 Logika Penolakan Objek (Unknown Rejection System)
Untuk mencegah sabotase dari sampah non-elektronik (seperti botol plastik, kertas, sampah organik), sistem dikonfigurasi dengan batas ambang keyakinan **Confidence Threshold = 0.50 (50%)**:
* **E-Waste Valid (≥ 50%):** Objek dikenali, servo berputar ke kompartemen tujuan, dan metrik berat dikirim ke database.
* **Unknown / Reject (< 50%):** Jika botol plastik atau benda asing dimasukkan, AI mendeteksi tingkat kecocokan di bawah batas threshold. Layar monitor lokal akan memicu peringatan merah **"UNKNOWN / BUKAN E-WASTE"** dan aktuator otomatis membuka jalur *Return Tray* untuk mengembalikan benda ke pengguna.

---

## 🛠️ Struktur Repositori & Pengembangan Kode

```text
├── src/
│   ├── app/          # Next.js App Router (halaman & routing)
│   ├── frontend/     # Komponen UI, styling (globals.css), & utilitas client
│   ├── backend/      # Server Actions, autentikasi Supabase, & layanan hardware IoT
│   └── proxy.js      # Request proxy & proteksi sesi route
├── public/
│   ├── images/       # Aset gambar brand (logo, ilustrasi, ikon) & ikon PWA
│   ├── fonts/        # File font lokal (Inter & Plus Jakarta Sans)
│   ├── manifest.json # Konfigurasi PWA
│   └── sw.js         # Service Worker PWA
├── database/         # Skema SQL Supabase (`schema.sql`, `seed.sql`) & dokumentasi database
├── ai/               # Paket AI Raspberry Pi (model 2 kompartemen, infer_pi.py, install_pi.sh)
├── pbl-if04/         # Firmware ESP32 PlatformIO (2 Servo, 2 Ultrasonik HC-SR04, 2 Load Cell HX711)
└── docs/             # Dokumen & aset referensi proyek
```

Pengembangan proyek ini dibagi ke dalam klaster cabang (*branching model*) Agile:
* `main` : Berisi source code produksi akhir yang stabil dan siap didemokan.
* `code-training-data` : Berisi skrip otomasi merger dataset Roboflow dan file latih `train.py`.
* `frontend-dashboard` : Berisi basis kode website admin.

---

## 🤖 Instalasi & Upload Modul AI ke Raspberry Pi (Prototipe 2 Kompartemen)

Folder [`ai/`](./ai) sudah dikemas khusus untuk deployment langsung ke **Raspberry Pi 4** dengan model **YOLOv8n (ONNX `416x416`)** untuk 2 kompartemen prototipe (**Baterai** & **PCB**):
- `0: Baterai` → `Kompartemen 1` (`KOMP_1`)
- `1: PCB` → `Kompartemen 2` (`KOMP_2`)
- **Bukan E-Waste / Confidence `< 0.50`:** Ditolak sebagai `UNKNOWN / BUKAN E-WASTE` (`RETURN_TRAY`)

**Performa Model 2 Kompartemen (`ai/models/best.onnx` & `best.pt`, 15 epoch pada `239` gambar validasi):**
- **Precision:** `94.8%` (`Baterai`: `96.3%`, `PCB`: `93.2%`)
- **Recall:** `86.5%` (`Baterai`: `93.4%`, `PCB`: `79.5%`)
- **mAP50:** `95.6%` (`Baterai`: `96.8%`, `PCB`: `94.4%`)

### 1. Isi Folder `ai/` yang Dikirim ke Raspberry Pi (±18 MB)
```text
ai/
├── infer_pi.py          # Skrip deteksi kamera & routing JSON (KOMP_1 / KOMP_2 / RETURN_TRAY)
├── install_pi.sh        # Installer otomatis dependensi sistem & virtual environment (.venv)
├── requirements-pi.txt  # Dependensi Python ringan (ultralytics, onnxruntime, opencv-headless)
├── README.md            # Dokumentasi singkat modul AI
└── models/
    ├── best.onnx        # Model ONNX teroptimasi untuk CPU Raspberry Pi (prioritas utama)
    └── best.pt          # Model PyTorch (cadangan)
```

### 2. Cara Upload Folder `ai/` ke Raspberry Pi

Pilih salah satu metode berikut:

**Opsi A — Upload dari Windows (PowerShell / CMD) via SSH (`scp`)**
> **Catatan:** Windows 10/11 sudah memiliki perintah `ssh` dan `scp` bawaan. Jalankan perintah berikut di **PowerShell / Command Prompt Windows** (bukan di dalam terminal yang sudah masuk ke SSH Raspberry Pi).

```powershell
# 1. Masuk ke folder root proyek di Windows (sesuaikan lokasi folder Anda)
cd C:\xampp\htdocs\ToxiCycle_E-Waste

# 2. Salin folder ai\ ke direktori home (~/) Raspberry Pi
scp -r .\ai <username_pi>@<ip_raspberry>:~/

# Contoh:
scp -r .\ai pi@raspberrypi.local:~/
# atau menggunakan IP Raspberry Pi:
scp -r .\ai pi@192.168.1.25:~/
```
*(Alternatif berbasis tampilan GUI di Windows: gunakan **WinSCP** dengan protokol `SFTP`, port `22`, lalu drag-and-drop folder `ai` ke `/home/<username_pi>/`.)*

**Opsi B — Upload dari macOS / Linux via SSH (`scp` / `rsync`)**
```bash
scp -r /Applications/XAMPP/xamppfiles/htdocs/ToxiCycle_E-Waste/ai <username_pi>@<ip_raspberry>:~/
```

**Opsi C — Clone / Pull langsung lewat GitHub di Raspberry Pi**
```bash
git clone <URL_REPOSITORY_GITHUB>
# atau jika repository sudah ada di Raspberry Pi:
git pull
```

### 3. Cara Instalasi AI di Raspberry Pi (Dari Windows via SSH)

1. Dari **PowerShell / CMD Windows**, login SSH ke Raspberry Pi:
   ```powershell
   ssh <username_pi>@<ip_raspberry>
   # Contoh: ssh pi@raspberrypi.local
   ```
2. Setelah masuk ke terminal Raspberry Pi, jalankan installer satu kali (butuh koneksi internet):
   ```bash
   cd ~/ai   # atau cd ~/ToxiCycle_E-Waste/ai jika memakai git clone
   sed -i 's/\r$//' install_pi.sh
   bash install_pi.sh
   ```
   > **Catatan:** Perintah `sed -i 's/\r$//' install_pi.sh` memastikan format baris file script tetap kompatibel dengan Linux jika file disalin dari Windows. Jika installer menambahkan user ke grup `dialout`, keluar (`exit`) lalu login `ssh` ulang sekali agar akses port USB Serial ESP32 aktif.

Script `install_pi.sh` akan otomatis memasang paket sistem (`python3-venv`, `python3-pip`, `libgl1`, `libglib2.0-0`), membuat environment di `ai/.venv`, dan menginstall paket dari `requirements-pi.txt` (`ultralytics`, `onnxruntime`, `opencv-python-headless`, `pyserial`, `pyyaml`).

### 4. Cara Upload Kode ESP32 (`pbl-if04`) dari Windows (VS Code + PlatformIO)

Sebelum menyambungkan ESP32 ke Raspberry Pi, upload firmware dari folder [`pbl-if04/`](./pbl-if04) menggunakan laptop Windows:

1. **Siapkan Perangkat Lunak di Windows:**
   - Install **Visual Studio Code**.
   - Buka tab Extensions (`Ctrl+Shift+X`), cari dan install **PlatformIO IDE**.
   - Install driver USB-to-Serial ESP32 di Windows (**CP210x** untuk board `esp32doit-devkit-v1`, atau **CH340** sesuai chip board Anda) hingga port muncul sebagai `COMx` di *Device Manager → Ports (COM & LPT)*.
2. **Buka Proyek ESP32 di VS Code:**
   - Klik **File → Open Folder…**, lalu pilih langsung folder **`ToxiCycle_E-Waste\pbl-if04`** (bukan folder root, agar `platformio.ini` langsung terbaca).
   - Tunggu PlatformIO selesai menyiapkan platform `espressif32` dan library `bogde/HX711@^0.7.5`.
3. **Compile & Upload ke ESP32:**
   - Sambungkan board ESP32 ke port USB laptop Windows.
   - Klik ikon **Upload (`→`)** di bilah bawah PlatformIO, atau jalankan lewat terminal VS Code:
     ```powershell
     pio run -t upload
     ```
   - *(Jika muncul tulisan `Connecting........_____`, tekan dan tahan tombol **BOOT** pada ESP32 selama 1–2 detik hingga proses upload berjalan.)*
4. **Uji via Serial Monitor (Opsional sebelum dipasang ke Raspberry Pi):**
   - Klik ikon **Serial Monitor** di PlatformIO (pastikan baudrate **`115200`**) atau jalankan:
     ```powershell
     pio device monitor -b 115200
     ```
   - Pastikan muncul pesan `SELURUH SISTEM SIAP (ULTRASONIK + LOAD CELL + 2 SERVO)`. Anda bisa menguji manual dengan mengetik:
     - `1` → uji gerak ke Kompartemen 1 (Baterai)
     - `2` → uji gerak ke Kompartemen 2 (PCB)
     - `0` → uji gerak ke Return Tray
     - `t` → tare (nol-kan) Load Cell
     - `s` → cek pembacaan sensor ultrasonik & berat saat itu juga
5. **Pindahkan Kabel USB ESP32 ke Raspberry Pi:**
   - Setelah upload berhasil, cabut ESP32 dari laptop Windows dan colokkan ke port USB **Raspberry Pi**.
   - Cek di terminal SSH Raspberry Pi apakah port sudah terbaca:
     ```bash
     ls /dev/ttyUSB* /dev/ttyACM*
     ```

**Ringkasan Pin ESP32 (`pbl-if04/src/main.cpp`):**
| Komponen | Pin ESP32 | Keterangan |
| :--- | :--- | :--- |
| Ultrasonik 1 (Kompartemen 1 - Baterai) | `TRIG = D13`, `ECHO = D14` | Batas penuh `<= 10.0 cm` |
| Ultrasonik 2 (Kompartemen 2 - PCB) | `TRIG = D27`, `ECHO = D26` | Batas penuh `<= 10.0 cm` |
| Load Cell 1 (HX711 - Baterai) | `DT = D32`, `SCK = D33` | Kalibrasi `420.0`, tare saat start |
| Load Cell 2 (HX711 - PCB) | `DT = D19`, `SCK = D21` | Kalibrasi `420.0`, tare saat start |
| Servo 1 (Pintu Penahan) | `PWM = D18` | `0°` tutup, `90°` buka |
| Servo 2 (Seluncuran / Diverter) | `PWM = D25` | `35°` Komp 1, `90°` Return, `145°` Komp 2 |
| Interval Kirim Telemetri | `120000 ms` (2 menit) | Mengirim baris `DATA \| K1: ... \|\| K2: ...` |

### 5. Cara Menjalankan Deteksi AI & Sinkronisasi ESP32 (+ Supabase)

Pastikan ESP32 sudah terhubung ke port USB Raspberry Pi (`115200` baud), lalu jalankan di terminal SSH Raspberry Pi:

```bash
cd ~/ai
source .venv/bin/activate

# 1. Mode kamera + kontrol servo ESP32 otomatis (headless via SSH)
python3 infer_pi.py --source 0 --headless --show-esp-log

# 2. Mode penuh: kamera + ESP32 + kirim log deteksi & telemetri 2-menitan ke API Supabase
python3 infer_pi.py --source 0 --headless --show-esp-log --api-url http://<IP_SERVER_NEXTJS>:3000/api/telemetry --device-key <TOXICYCLE_DEVICE_API_KEY>

# 3. Mode uji kamera saja tanpa ESP32 terpasang:
python3 infer_pi.py --source 0 --headless --no-serial

# 4. Jika memakai Pi Camera CSI di Raspberry Pi OS Bookworm/Bullseye dan --source 0 gagal dibuka:
libcamerify python3 infer_pi.py --source 0 --headless

# 5. Uji coba pada 1 file gambar:
python3 infer_pi.py --source contoh_baterai.jpg --conf 0.50
```

**Protokol Sinkronisasi Serial (`115200` baud):**
- `Baterai` (`conf >= 0.50`) → Raspberry Pi mengirim `'1'` → ESP32 mengarahkan seluncuran ke Kompartemen 1 (`KOMP_1`)
- `PCB` (`conf >= 0.50`) → Raspberry Pi mengirim `'2'` → ESP32 mengarahkan seluncuran ke Kompartemen 2 (`KOMP_2`)
- `Benda asing / conf < 0.50` → Raspberry Pi mengirim `'0'` → ESP32 mengarahkan ke `RETURN_TRAY`
- `Tray kosong (IDLE)` → Raspberry Pi tidak mengirim perintah sehingga servo tetap diam menunggu objek baru.
- Setelah siklus servo selesai, ESP32 mengirim `[SELESAI] Siklus pemilahan selesai.` lalu Raspberry Pi menunggu cooldown sebelum membaca objek berikutnya.

**Contoh Output Keputusan JSON:**
- **Objek valid (Baterai / PCB dengan confidence ≥ 0.50):**
  ```json
  {"status": "VALID", "kode_aktuator": "KOMP_1", "kompartemen": 1, "label": "Kompartemen 1 (Baterai)", "kelas": "Baterai", "confidence": 0.8846}
  ```
- **Bukan barang elektronik atau confidence < 0.50:**
  ```json
  {"status": "REJECT", "kode_aktuator": "RETURN_TRAY", "label": "UNKNOWN / BUKAN E-WASTE", "kelas": null, "confidence": 0.0}
  ```
> *(Catatan: Jika ingin menampilkan jendela preview kamera `cv2.imshow` langsung di monitor Raspberry Pi tanpa `--headless`, ubah `opencv-python-headless` di `ai/requirements-pi.txt` menjadi `opencv-python` sebelum menjalankan `install_pi.sh`.)*

---
**Kelompok PBLIF3-PC04**  
- Samuel Simorangkir (AI & Backend Integration)  
- Cristh Valdo Aritonang (IoT Engineering & Frontend Dashboard)  
*Copyright © 2026 Jurusan Teknik Informatika - Politeknik Negeri Batam.*
