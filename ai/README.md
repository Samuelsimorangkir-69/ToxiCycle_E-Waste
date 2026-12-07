# Modul AI ToxiCycle-IoT untuk Raspberry Pi 4 (2 Kompartemen: Baterai & PCB)

Folder ini berisi paket siap pakai untuk menjalankan deteksi e-waste secara real-time di **Raspberry Pi 4**.

## Pemetaan Kelas & Logika Penolakan

- `0`: **Baterai** → `Kompartemen 1` (`KOMP_1`)
- `1`: **PCB** → `Kompartemen 2` (`KOMP_2`)
- **Confidence < 0.50 (50%)**: Ditolak sebagai `UNKNOWN / BUKAN E-WASTE` dan diarahkan ke `RETURN_TRAY` (sesuai dokumen penyelarasan perangkat).

## Isi Folder `ai/`

```text
ai/
├── infer_pi.py          # Skrip deteksi kamera & routing 2 kompartemen
├── install_pi.sh        # Installer otomatis virtual environment di Raspberry Pi
├── requirements-pi.txt  # Dependensi ringan untuk Raspberry Pi
├── README.md            # Panduan instalasi & penggunaan
└── models/
    ├── best.onnx        # Model ONNX teroptimasi (416x416, prioritas utama)
    └── best.pt          # Model PyTorch (cadangan)
```

---

## Cara Install & Jalankan di Raspberry Pi 4

1. Salin seluruh folder `ai/` ini ke Raspberry Pi (atau `git pull` dari repository).
2. Jalankan installer sekali saja:
   ```bash
   bash ai/install_pi.sh
   ```
3. Aktifkan virtual environment dan jalankan deteksi kamera:
   ```bash
   source ai/.venv/bin/activate
   python3 ai/infer_pi.py --source 0 --headless
   ```

Catatan:
- Jika memakai **Pi Camera CSI** pada Raspberry Pi OS terbaru dan `--source 0` tidak terbuka langsung, jalankan dengan awalan `libcamerify`:
  ```bash
  libcamerify python3 ai/infer_pi.py --source 0 --headless
  ```
- Untuk uji pada 1 file gambar:
  ```bash
  python3 ai/infer_pi.py --source contoh_gambar.jpg --conf 0.50
  ```
