# Database & Penyimpanan Data ToxiCycle

Folder ini disiapkan untuk skema, migrasi SQL, dan dokumentasi database **ToxiCycle_E-Waste**.

## Status Saat Ini
- **Autentikasi Admin**: Menggunakan **Supabase Auth** (`src/backend/auth/supabase.js`) dengan fallback cookie sesi lokal (`toxiccycle_admin_session`) untuk lingkungan development.
- **Harga Acuan & Daftar Mitra Kustom**: Saat ini masih disimpan di `localStorage` browser (`src/frontend/utils/economy.js` dan `src/app/admin/mitra/page.jsx`).
- **Data Telemetri Kompartemen**: Saat ini menggunakan data contoh di sisi aplikasi sambil menunggu integrasi tabel telemetri IoT dan tabel harga acuan di Supabase.

> Catatan: Simpan file migrasi SQL Supabase (`.sql`) di folder ini (misalnya `database/migrations/` atau `database/schema.sql`) saat skema tabel Supabase mulai diterapkan.
