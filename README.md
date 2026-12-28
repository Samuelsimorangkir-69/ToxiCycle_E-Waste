# ♻️ ToxiCycle-IoT: Sistem Smart Drop-Box E-Waste Berbasis IoT dan AI untuk Penilaian Persentase Toksisitas serta Rekomendasi Upcycling Otomatis

## 📌 Tentang Proyek
**ToxiCycle-IoT** adalah sistem stasiun tempat sampah pintar (*smart drop-box*) yang dirancang untuk mengotomatisasi pemilahan sampah elektronik (*e-waste*) secara real-time. Proyek ini dikembangkan oleh tim **PBLIF3-PC04** Jurusan Teknik Informatika Polibatam sebagai solusi mutakhir untuk meminimalkan risiko penanganan limbah berbahaya dan meningkatkan efisiensi operasional pengelolaan sampah.

---

## 🌐 Arsitektur Sistem & Ruang Lingkup Integrasi
Proyek ini mengintegrasikan tiga pilar teknologi utama:
1. **AI & Computer Vision (Raspberry Pi):** Bertindak sebagai otak komputasi untuk menangkap citra objek di input tray, menjalankan inferensi model, dan menentukan validasi kategori objek.
2. **Internet of Things / IoT (ESP32 & Sensor fisik):** Mengendalikan aktuator mekanik (motor servo/flap diverter) untuk mengarahkan objek, mengukur berat via *Load Cell + HX711*, serta memonitor kapasitas kompartemen via sensor ultrasonik.
3. **Web Dashboard Admin (Next.js App Router + Tailwind CSS + Supabase):** Menyediakan antarmuka grafis untuk admin guna memantau metrik telemetri secara real-time, melihat grafik tren volume sampah, dan melacak riwayat pengumpulan.

---

## 📊 Manajemen Kompartemen Fisik & Alur Event-Driven (`US_TRIGGER`)
Prototipe aktif saat ini difokuskan pada **2 kompartemen penyimpanan fisik** ditambah jalur **Return Tray**:
- `Kompartemen 1` (`KOMP_1`): **Baterai & Power Bank**
- `Kompartemen 2` (`KOMP_2`): **PCB** (Papan Sirkuit Cetak)
- `Return Tray` (`RETURN_TRAY`): Pengembalian otomatis untuk benda non-elektronik atau deteksi dengan *confidence* `< 0.50` (`50%`).

### 🔌 Pemetaan Pin ESP32 (`pbl-if04/src/main.cpp`)
| Perangkat | Pin ESP32 | Keterangan |
| :--- | :--- | :--- |
| **US_TRIGGER (HC-SR04 #3 — Pintu Masuk)** | `TRIG = GPIO 23`, `ECHO = GPIO 34` | Menghadap area lubang masuk/pintu (`3–15 cm`). `ECHO` **wajib** memakai pembagi tegangan resistor (`5V → ~3.3V`). |
| **HC-SR04 #1 (Level Komp 1 - Baterai)** | `TRIG = GPIO 13`, `ECHO = GPIO 14` | Membaca sisa ruang kompartemen 1 (`batas penuh <= 10.0 cm`). |
| **HC-SR04 #2 (Level Komp 2 - PCB)** | `TRIG = GPIO 27`, `ECHO = GPIO 26` | Membaca sisa ruang kompartemen 2 (`batas penuh <= 10.0 cm`). |
| **Load Cell HX711 #1 & #2** | `DT=32, SCK=33` & `DT=19, SCK=21` | Mengukur berat masing-masing kompartemen (gram). |
| **Servo 1 (Pintu Penutup)** | `GPIO 18` | `0°` (Tutup/Standby), `90°` (Buka menjatuhkan sampah). |
| **Servo 2 (Corong / Seluncuran)** | `GPIO 25` | `35°` (Komp 1), `90°` (Return Tray / Siaga), `145°` (Komp 2). |

### 🔄 Alur Logika Event-Driven (Hemat CPU & Anti-Spam Database)
1. **Standby:** Kamera di Raspberry Pi dalam kondisi diam (tidak menjalankan YOLOv8). ESP32 membaca `US_TRIGGER` secara non-blocking setiap **`200 ms`**.
2. **Deteksi Benda:** Ketika sampah diletakkan di atas pintu penutup (jarak **`3 cm – 15 cm`** stabil selama **`~1 detik`** / `5 × 200 ms`), ESP32 mengirim sinyal Serial **`DETECT`** ke Raspberry Pi.
3. **Scan AI:** Raspberry Pi menerima `DETECT`, langsung membuka kamera, mengambil frame terbaik (`5` frame), menjalankan inferensi **YOLOv8n ONNX (`conf ≥ 0.50`)**, lalu langsung menutup kamera kembali.
4. **Pemilahan & Database:** Raspberry Pi mengirim perintah balik ke ESP32 (**`'1'`** = Kompartemen 1, **`'2'`** = Kompartemen 2, atau **`'0'`** = Return Tray) dan mengirim 1 log bersih ke `POST /api/telemetry` (Supabase).
5. **Eksekusi Mekanik:** ESP32 mengecek kapasitas penuh (`<= 10.0 cm`), mengarahkan **Servo 2 (Corong)** ke kompartemen tujuan terlebih dahulu, baru membuka **Servo 1 (Pintu Penutup)**, menutup kembali, lalu menunggu *cooldown* `5 detik` sebelum kembali ke mode **Standby**. *(Data berat & jarak ultrasonik tetap dikirim berkala tiap `3 menit` / `180000 ms`)*.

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
├── database/         # Dokumentasi & skema migrasi database (Supabase)
├── ai/               # Paket AI Raspberry Pi (model 2 kompartemen, infer_pi.py, install_pi.sh)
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

**Opsi A — Upload langsung dari laptop ke Raspberry Pi via SSH (`scp` / `rsync`)**  
> **Catatan:** Jalankan perintah ini di **Terminal laptop/Mac** (buka tab Terminal baru, **jangan** diketik di dalam terminal yang sedang login SSH ke Raspberry Pi).

```bash
# Salin folder ai/ ke direktori home (~/) Raspberry Pi
scp -r /Applications/XAMPP/xamppfiles/htdocs/ToxiCycle_E-Waste/ai <username_pi>@<ip_raspberry>:~/

# Contoh:
scp -r /Applications/XAMPP/xamppfiles/htdocs/ToxiCycle_E-Waste/ai pi@raspberrypi.local:~/
```
*(Alternatif jika ingin sinkronisasi ulang hanya file yang berubah: `rsync -avz /Applications/XAMPP/xamppfiles/htdocs/ToxiCycle_E-Waste/ai <username_pi>@<ip_raspberry>:~/`)*

**Opsi B — Clone / Pull langsung lewat GitHub di Raspberry Pi**
```bash
git clone <URL_REPOSITORY_GITHUB>
# atau jika repository sudah ada di Raspberry Pi:
git pull
```

### 3. Cara Instalasi di Raspberry Pi

Masuk ke Raspberry Pi melalui SSH, lalu jalankan installer satu kali (membutuhkan koneksi internet):

```bash
cd ~/ai   # atau cd ~/ToxiCycle_E-Waste/ai jika memakai git clone
bash install_pi.sh
```

Script `install_pi.sh` akan otomatis memasang paket sistem (`python3-venv`, `python3-pip`, `libgl1`, `libglib2.0-0`), membuat environment di `ai/.venv`, dan menginstall paket dari `requirements-pi.txt`.

### 4. Cara Menjalankan Deteksi AI & Sinkronisasi ESP32 (`pbl-if04`)

Sambungkan ESP32 (yang sudah di-flash menggunakan `pbl-if04/src/main.cpp`) ke port USB Raspberry Pi (`115200` baud), aktifkan virtual environment, lalu jalankan skrip inferensi:

```bash
source .venv/bin/activate

# 1. Mode Event-Driven + kontrol servo ESP32 (default: kamera diam, scan saat ESP32 kirim DETECT)
python3 infer_pi.py --source 0 --headless

# 2. Mode Event-Driven + kirim hasil deteksi & telemetri 3-menitan ke server Next.js / Supabase:
python3 infer_pi.py --source 0 --headless --show-esp-log \
  --api-url http://<IP_LAPTOP>:3000/api/telemetry \
  --device-key tc_pblif3_pc04_device_key_2026

# 3. Mode uji kamera terus-menerus tanpa ESP32 (atau paksa continuous dengan --continuous):
python3 infer_pi.py --source 0 --headless --no-serial

# 4. Jika memakai Pi Camera CSI di Raspberry Pi OS Bookworm/Bullseye dan --source 0 gagal dibuka:
libcamerify python3 infer_pi.py --source 0 --headless

# 5. Uji coba pada 1 file gambar:
python3 infer_pi.py --source contoh_baterai.jpg --conf 0.50
```

**Protokol Sinkronisasi Serial (`115200` baud):**
- `ESP32 → Raspberry Pi`: `DETECT` saat `US_TRIGGER` (`GPIO 23/34`) mendeteksi objek stabil `3–15 cm` selama `~1 detik`, dan `DATA | K1: ... || K2: ...` setiap `3 menit`.
- `Raspberry Pi → ESP32`:
  - `Baterai` (`conf >= 0.50`) → `'1'` → Kompartemen 1 (`KOMP_1`)
  - `PCB` (`conf >= 0.50`) → `'2'` → Kompartemen 2 (`KOMP_2`)
  - `Benda asing / conf < 0.50` → `'0'` → `RETURN_TRAY`
- Setelah siklus servo selesai, ESP32 mengirim `[SELESAI] Siklus pemilahan selesai.` dan masuk jeda *cooldown* `5 detik` sebelum kembali ke mode **Standby**.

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
