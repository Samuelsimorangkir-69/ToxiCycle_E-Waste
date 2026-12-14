-- ============================================================================
-- ToxiCycle-IoT: Data Awal (Seed) untuk Prototipe 2 Kompartemen & Mitra
-- Jalankan setelah database/schema.sql di Supabase SQL Editor
-- ============================================================================

-- 1. Stasiun Drop-Box Utama (Interval transmisi = 120 detik / 2 menit)
insert into public.stations (code, name, location, telemetry_interval_sec, ai_rejection_threshold)
values (
  'TC-PBL-01',
  'ToxiCycle Station',
  'Politeknik Negeri Batam - Gedung Utama',
  120,
  0.50
)
on conflict (code) do nothing;

-- 2. Dua Kompartemen Aktif Prototipe (Baterai & PCB)
with st as (
  select id from public.stations where code = 'TC-PBL-01' limit 1
)
insert into public.compartments (
  station_id, slot_number, slug, name, category, actuator_code,
  max_height_cm, full_threshold_cm, max_weight_kg, capacity_percent,
  ultrasonic_cm, weight_kg, total_units, sensor_status, is_active
)
select
  st.id,
  v.slot_number,
  v.slug,
  v.name,
  v.category,
  v.actuator_code,
  v.max_height_cm,
  v.full_threshold_cm,
  v.max_weight_kg,
  v.capacity_percent,
  v.ultrasonic_cm,
  v.weight_kg,
  v.total_units,
  v.sensor_status,
  v.is_active
from st
cross join (
  values
    (1, 'baterai', 'Kompartemen 1 — Baterai + Power Bank', 'Limbah Baterai & Power Bank', 'KOMP_1', 100.00, 10.00, 10.00, 0.00, 100.00, 0.000, 0, 'NORMAL', true),
    (2, 'pcb', 'Kompartemen 2 — PCB', 'Limbah Papan Sirkuit Cetak (PCB)', 'KOMP_2', 100.00, 10.00, 10.00, 0.00, 100.00, 0.000, 0, 'NORMAL', true)
) as v(
  slot_number, slug, name, category, actuator_code,
  max_height_cm, full_threshold_cm, max_weight_kg, capacity_percent,
  ultrasonic_cm, weight_kg, total_units, sensor_status, is_active
)
on conflict (station_id, slot_number) do nothing;

-- 3. Kategori Harga Acuan Ekonomi E-Waste
insert into public.ewaste_prices (id, name, price_per_kg, compartment_slot, is_default)
values
  ('battery-powerbank', 'Baterai & Power Bank', 15000, 1, true),
  ('pcb', 'Papan Sirkuit Cetak (PCB)', 45000, 2, true)
on conflict (id) do nothing;

-- 4. Contoh Data Mitra Daur Ulang
insert into public.recycling_partners (name, badges, pic, phone, phone_clean, email)
select * from (
  values
    ('PT Tekno Resik', array['Kompartemen 2 — PCB']::text[], 'Budi Santoso', '+62 812-3456-7891', '6281234567891', 'kontak@teknoresik.co.id'),
    ('PT Eco Baterai', array['Kompartemen 1 — Baterai + Power Bank']::text[], 'Siti Rahmawati', '+62 812-3456-7892', '6281234567892', 'operasional@ecobaterai.id')
) as s(name, badges, pic, phone, phone_clean, email)
where not exists (select 1 from public.recycling_partners);
