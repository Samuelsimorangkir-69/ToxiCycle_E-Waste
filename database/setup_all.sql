-- ============================================================================
-- ToxiCycle-IoT: Skema Database Supabase (PostgreSQL)
-- Proyek: Smart Drop-Box E-Waste Berbasis IoT (ESP32) & AI (Raspberry Pi 4)
-- Prototipe Aktif: 2 Kompartemen (Kompartemen 1: Baterai, Kompartemen 2: PCB)
-- ============================================================================

create extension if not exists "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. TABEL STATIONS (Konfigurasi Perangkat & Status Node)
--    Selaras dengan Form Penyelarasan Perangkat & Batas Ambang Operasional
-- ----------------------------------------------------------------------------
create table if not exists public.stations (
  id uuid primary key default gen_random_uuid(),
  code text unique not null,
  name text not null check (char_length(name) between 3 and 20 and name ~ '^[A-Za-z ]+$'),
  location text not null default 'Politeknik Negeri Batam',
  telemetry_interval_sec integer not null default 120 check (telemetry_interval_sec between 5 and 3600),
  ai_rejection_threshold numeric(4, 2) not null default 0.50 check (ai_rejection_threshold = 0.50),
  rpi_status text not null default 'ONLINE' check (rpi_status in ('ONLINE', 'OFFLINE', 'DEGRADED')),
  esp32_status text not null default 'ONLINE' check (esp32_status in ('ONLINE', 'OFFLINE', 'ERROR')),
  last_heartbeat_at timestamptz not null default now(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- ----------------------------------------------------------------------------
-- 2. TABEL COMPARTMENTS (Snapshot Status Real-time Setiap Kompartemen)
-- ----------------------------------------------------------------------------
create table if not exists public.compartments (
  id serial primary key,
  station_id uuid not null references public.stations(id) on delete cascade,
  slot_number smallint not null check (slot_number between 1 and 5),
  slug text not null,
  name text not null,
  category text not null,
  actuator_code text not null,
  max_height_cm numeric(6, 2) not null default 100.00,
  full_threshold_cm numeric(6, 2) not null default 10.00,
  max_weight_kg numeric(6, 2) not null default 10.00,
  capacity_percent numeric(5, 2) not null default 0.00 check (capacity_percent between 0 and 100),
  ultrasonic_cm numeric(6, 2),
  weight_kg numeric(8, 3) not null default 0.000 check (weight_kg >= 0),
  total_units integer not null default 0 check (total_units >= 0),
  sensor_status text not null default 'NORMAL' check (sensor_status in ('NORMAL', 'FULL', 'SENSOR_ERROR')),
  is_active boolean not null default true,
  updated_at timestamptz not null default now(),
  unique (station_id, slot_number)
);

create index if not exists idx_compartments_station on public.compartments(station_id, slot_number);

-- ----------------------------------------------------------------------------
-- 3. TABEL TELEMETRY_LOGS (Histori Sensor HC-SR04 & Load Cell HX711 tiap 2 menit)
--    ultrasonic_cm bernilai NULL jika sensor_status = 'SENSOR_ERROR'
-- ----------------------------------------------------------------------------
create table if not exists public.telemetry_logs (
  id bigserial primary key,
  station_id uuid not null references public.stations(id) on delete cascade,
  compartment_id integer not null references public.compartments(id) on delete cascade,
  ultrasonic_cm numeric(6, 2),
  capacity_percent numeric(5, 2) check (capacity_percent is null or capacity_percent between 0 and 100),
  weight_grams numeric(10, 2) not null default 0.00 check (weight_grams >= 0),
  is_full boolean not null default false,
  sensor_status text not null default 'NORMAL' check (sensor_status in ('NORMAL', 'FULL', 'SENSOR_ERROR')),
  recorded_at timestamptz not null default now()
);

create index if not exists idx_telemetry_station_time on public.telemetry_logs(station_id, recorded_at desc);
create index if not exists idx_telemetry_compartment_time on public.telemetry_logs(compartment_id, recorded_at desc);

-- ----------------------------------------------------------------------------
-- 4. TABEL DETECTION_EVENTS (Riwayat Klasifikasi AI YOLOv8n Raspberry Pi)
-- ----------------------------------------------------------------------------
create table if not exists public.detection_events (
  id bigserial primary key,
  station_id uuid not null references public.stations(id) on delete cascade,
  compartment_id integer references public.compartments(id) on delete set null,
  detected_class text,
  confidence numeric(5, 4) not null default 0.0000 check (confidence between 0 and 1),
  status text not null check (status in ('VALID', 'REJECT')),
  actuator_code text not null check (actuator_code in ('KOMP_1', 'KOMP_2', 'RETURN_TRAY')),
  label text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_detection_station_time on public.detection_events(station_id, created_at desc);

-- ----------------------------------------------------------------------------
-- 5. TABEL EWASTE_PRICES (Harga Acuan Valuasi Daur Ulang per Kg)
-- ----------------------------------------------------------------------------
create table if not exists public.ewaste_prices (
  id text primary key,
  name text not null,
  price_per_kg integer not null default 0 check (price_per_kg >= 0),
  compartment_slot smallint,
  is_default boolean not null default false,
  updated_at timestamptz not null default now()
);

-- ----------------------------------------------------------------------------
-- 6. TABEL RECYCLING_PARTNERS (Mitra Daur Ulang E-Waste)
-- ----------------------------------------------------------------------------
create table if not exists public.recycling_partners (
  id bigserial primary key,
  name text not null,
  badges text[] not null default '{}',
  pic text not null,
  phone text not null,
  phone_clean text not null,
  email text not null,
  created_at timestamptz not null default now()
);

-- ----------------------------------------------------------------------------
-- 7. TABEL HARDWARE_COMMAND_LOGS (Audit Perintah Ping, Tare, Uji Servo)
-- ----------------------------------------------------------------------------
create table if not exists public.hardware_command_logs (
  id bigserial primary key,
  station_id uuid references public.stations(id) on delete cascade,
  command text not null,
  target_node text not null,
  status text not null default 'SUCCESS',
  message text,
  executed_by text,
  created_at timestamptz not null default now()
);

create index if not exists idx_hardware_logs_time on public.hardware_command_logs(created_at desc);

-- ----------------------------------------------------------------------------
-- 8. TRIGGERS OTOMATIS: Sinkronisasi Snapshot Kompartemen & Heartbeat Stasiun
-- ----------------------------------------------------------------------------
create or replace function public.sync_compartment_after_telemetry()
returns trigger
language plpgsql
security definer
as $$
begin
  update public.compartments
  set
    ultrasonic_cm = new.ultrasonic_cm,
    capacity_percent = coalesce(new.capacity_percent, capacity_percent),
    weight_kg = round((new.weight_grams / 1000.0)::numeric, 3),
    sensor_status = new.sensor_status,
    updated_at = new.recorded_at
  where id = new.compartment_id;

  update public.stations
  set
    esp32_status = case when new.sensor_status = 'SENSOR_ERROR' then 'ERROR' else 'ONLINE' end,
    last_heartbeat_at = new.recorded_at,
    updated_at = now()
  where id = new.station_id;

  return new;
end;
$$;

drop trigger if exists trg_sync_compartment_after_telemetry on public.telemetry_logs;
create trigger trg_sync_compartment_after_telemetry
after insert on public.telemetry_logs
for each row
execute function public.sync_compartment_after_telemetry();

create or replace function public.sync_units_after_detection()
returns trigger
language plpgsql
security definer
as $$
begin
  if new.status = 'VALID' and new.compartment_id is not null then
    update public.compartments
    set
      total_units = total_units + 1,
      updated_at = new.created_at
    where id = new.compartment_id;
  end if;

  update public.stations
  set
    rpi_status = 'ONLINE',
    last_heartbeat_at = new.created_at,
    updated_at = now()
  where id = new.station_id;

  return new;
end;
$$;

drop trigger if exists trg_sync_units_after_detection on public.detection_events;
create trigger trg_sync_units_after_detection
after insert on public.detection_events
for each row
execute function public.sync_units_after_detection();

-- ----------------------------------------------------------------------------
-- 9. ROW LEVEL SECURITY (RLS)
--    - Admin terautentikasi (authenticated) dapat membaca & mengelola data
--    - Backend API / Raspberry Pi (service_role) otomatis melewati RLS untuk ingest
-- ----------------------------------------------------------------------------
alter table public.stations enable row level security;
alter table public.compartments enable row level security;
alter table public.telemetry_logs enable row level security;
alter table public.detection_events enable row level security;
alter table public.ewaste_prices enable row level security;
alter table public.recycling_partners enable row level security;
alter table public.hardware_command_logs enable row level security;

drop policy if exists "Admin full access stations" on public.stations;
create policy "Admin full access stations"
  on public.stations for all
  to authenticated
  using (true)
  with check (true);

drop policy if exists "Admin full access compartments" on public.compartments;
create policy "Admin full access compartments"
  on public.compartments for all
  to authenticated
  using (true)
  with check (true);

drop policy if exists "Admin read telemetry_logs" on public.telemetry_logs;
create policy "Admin read telemetry_logs"
  on public.telemetry_logs for select
  to authenticated
  using (true);

drop policy if exists "Admin read detection_events" on public.detection_events;
create policy "Admin read detection_events"
  on public.detection_events for select
  to authenticated
  using (true);

drop policy if exists "Admin full access ewaste_prices" on public.ewaste_prices;
create policy "Admin full access ewaste_prices"
  on public.ewaste_prices for all
  to authenticated
  using (true)
  with check (true);

drop policy if exists "Admin full access recycling_partners" on public.recycling_partners;
create policy "Admin full access recycling_partners"
  on public.recycling_partners for all
  to authenticated
  using (true)
  with check (true);

drop policy if exists "Admin full access hardware_command_logs" on public.hardware_command_logs;
create policy "Admin full access hardware_command_logs"
  on public.hardware_command_logs for all
  to authenticated
  using (true)
  with check (true);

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
