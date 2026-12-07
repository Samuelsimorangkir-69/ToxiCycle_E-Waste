# Modul AI ToxiCycle-IoT (Prototipe 2 Kompartemen: Baterai & PCB)

Folder ini berisi skrip penggabungan dataset, training YOLOv8n untuk **2 kompartemen prototipe** (`Baterai` dan `PCB`), serta skrip inferensi dan installer satu perintah untuk **Raspberry Pi 4**.

## Pemetaan Kelas & Logika Penolakan

- `0`: **Baterai** → `Kompartemen 1` (`KOMP_1`)
- `1`: **PCB** → `Kompartemen 2` (`KOMP_2`)
- **Confidence < 0.50 (50%)**: Ditolak sebagai `UNKNOWN / BUKAN E-WASTE` dan diarahkan ke `RETURN_TRAY` (sesuai dokumen penyelarasan perangkat).

## Struktur Folder `ai/`

```text
ai/
├── train.py                # Download, filter 2 kelas (Baterai & PCB), training & ekspor ONNX/NCNN
├── infer_pi.py             # Skrip deteksi real-time untuk Raspberry Pi
├── install_pi.sh           # Installer otomatis virtual environment di Raspberry Pi
├── requirements-train.txt  # Dependensi untuk training (PC / Google Colab)
├── requirements-pi.txt     # Dependensi ringan untuk Raspberry Pi
└── models/                 # Tempat menyimpan best.pt / best.onnx hasil training
```

---

## 1. Cara Training Dataset (Dataset Lokal di `ai/` atau Roboflow)

Dataset diambil dari folder dataset YOLOv8 lokal di dalam `ai/` (otomatis terdeteksi jika ada `data.yaml`) atau dari Roboflow (`deteksi-ewaste` dan `pcb-collect`), lalu otomatis difilter agar hanya mengambil gambar dan anotasi kelas **Baterai** dan **PCB**.

```bash
# Install dependensi training
pip install -r ai/requirements-train.txt

# Jika memakai dataset lokal yang sudah diletakkan di ai/:
python3 ai/train.py --epochs 15 --imgsz 416 --batch 16 --export onnx

# Atau jika ingin mengunduh ulang dari Roboflow:
export ROBOFLOW_API_KEY="API_KEY_ROBOFLOW_ANDA"
python3 ai/train.py --epochs 20 --imgsz 416 --batch 16 --export onnx
```

Opsi berguna lainnya:
- Cek hasil merge dataset saja tanpa training:
  ```bash
  python3 ai/train.py --merge-only --clean
  ```
- Training memakai `data.yaml` lokal yang sudah ada:
  ```bash
  python3 ai/train.py --data-yaml ai/datasets/e_waste_2class/data.yaml --export onnx
  ```
- Ekspor format NCNN (alternatif sangat cepat di ARM CPU Raspberry Pi):
  ```bash
  python3 ai/train.py --export ncnn
  ```

Hasil bobot akhir otomatis disalin ke:
- `ai/models/best.pt`
- `ai/models/best.onnx` (siap dipindahkan ke Raspberry Pi)

---

## 2. Cara Install & Jalankan di Raspberry Pi 4

Setelah proyek di-clone / di-pull di Raspberry Pi:

```bash
# 1. Jalankan installer otomatis
bash ai/install_pi.sh

# 2. Aktifkan virtual environment
source ai/.venv/bin/activate

# 3. Pastikan model best.onnx atau best.pt sudah ada di ai/models/, lalu jalankan:
python3 ai/infer_pi.py --source 0 --headless
```

Atau uji pada satu file gambar:

```bash
python3 ai/infer_pi.py --source contoh_baterai.jpg --conf 0.50
```
