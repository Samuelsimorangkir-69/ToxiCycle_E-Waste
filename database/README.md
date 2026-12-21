# Database Supabase ToxiCycle-IoT

Folder ini berisi skema lengkap PostgreSQL dan data awal (*seed*) untuk **Supabase**.

## Daftar File

- [`schema.sql`](./schema.sql): Membuat seluruh tabel, index, trigger otomatis, dan aturan Row Level Security (RLS):
  - `stations` — Konfigurasi stasiun drop-box (interval transmisi default **180 detik / 3 menit**, rejection threshold baku `0.50`).
  - `compartments` — Status terbaru Kompartemen 1 (`Baterai`) dan Kompartemen 2 (`PCB`).
  - `telemetry_logs` — Riwayat pembacaan HC-SR04 & Load Cell HX711 dari ESP32 (dikirim tiap 3 menit).
  - `detection_events` — Riwayat deteksi AI YOLOv8n (`VALID` → `KOMP_1`/`KOMP_2`, atau `REJECT` → `RETURN_TRAY`).
  - `ewaste_prices` — Daftar harga acuan daur ulang per kg.
  - `recycling_partners` — Daftar mitra daur ulang beserta kategori kompartemennya.
  - `hardware_command_logs` — Audit perintah Ping Node, Tare Load Cell, dan Uji Servo.
- [`seed.sql`](./seed.sql): Data awal stasiun `TC-PBL-01`, 2 kompartemen aktif (`Baterai` & `PCB`), harga awal, dan contoh mitra.

---

## Cara Setup di Supabase (Sekali Saja)

1. Buka project Anda di [Supabase Dashboard](https://supabase.com/dashboard) → menu **SQL Editor**.
2. Salin seluruh isi [`database/schema.sql`](./schema.sql), tempel, lalu klik **Run**.
3. Salin seluruh isi [`database/seed.sql`](./seed.sql), tempel, lalu klik **Run**.
4. Buka **Project Settings → API** di Supabase Dashboard, lalu salin ke file `.env` di root proyek:
   ```env
   NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
   NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon-public-key>
   SUPABASE_SERVICE_ROLE_KEY=<service-role-secret-key>
   TOXICYCLE_DEVICE_API_KEY=<kunci-rahasia-perangkat-pi>
   ```
5. *(Opsional)* Buat akun admin di **Authentication → Users** di Supabase Dashboard agar login web memakai Supabase Auth penuh.

---

## Alur Pengiriman Data Perangkat (Hemat Database)

- **ESP32 (`pbl-if04/src/main.cpp`)** membaca HC-SR04 & HX711 dan mengirim baris `DATA | ...` ke Raspberry Pi **1 kali setiap 3 menit (`180000 ms`)**.
- **Raspberry Pi (`ai/infer_pi.py`)** meneruskan log deteksi AI dan telemetri 2-menitan ke endpoint Next.js `POST /api/telemetry` (`src/app/api/telemetry/route.js`), yang menyimpannya ke `telemetry_logs` dan `detection_events` di Supabase.
- Trigger SQL `trg_sync_compartment_after_telemetry` dan `trg_sync_units_after_detection` otomatis memperbarui ringkasan kapasitas, berat, jumlah unit, dan status node di tabel `compartments` & `stations`.
