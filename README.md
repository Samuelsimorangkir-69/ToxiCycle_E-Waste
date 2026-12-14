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

# 1. Mode kamera + kontrol servo ESP32 otomatis (headless via SSH)
python3 infer_pi.py --source 0 --headless

# 2. Sekaligus tampilkan log telemetri Ultrasonik & Load Cell dari ESP32:
python3 infer_pi.py --source 0 --headless --show-esp-log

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
