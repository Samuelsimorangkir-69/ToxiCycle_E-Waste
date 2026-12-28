import { NextResponse } from 'next/server'
import {
  createAdminClient,
  isSupabaseAdminConfigured,
  verifyServerSession,
} from '@/backend/auth/supabase'

const DEFAULT_STATION_CODE = 'TC-PBL-01'

function isAuthorizedDeviceRequest(request) {
  const expectedKey = process.env.TOXICYCLE_DEVICE_API_KEY
  if (!expectedKey || expectedKey.includes('change-this')) {
    return true
  }
  const providedKey = request.headers.get('x-device-key')
  return Boolean(providedKey && providedKey === expectedKey)
}

function normalizeCompartmentTelemetry(reading, compartment) {
  const maxHeight = Number(compartment.max_height_cm || 100)
  const fullThreshold = Number(compartment.full_threshold_cm || 10)
  const rawDistance = reading?.ultrasonic_cm
  const rawWeightGrams = Number(reading?.weight_grams ?? 0)

  // Sesuai dokumen penyelarasan: nilai negatif HC-SR04 harus ditandai SENSOR_ERROR (bukan di-clamp)
  const isInvalidDistance =
    rawDistance === null ||
    rawDistance === undefined ||
    !Number.isFinite(Number(rawDistance)) ||
    Number(rawDistance) < 0 ||
    Number(rawDistance) > maxHeight * 1.5

  const weightGrams = Number.isFinite(rawWeightGrams) && rawWeightGrams >= 0 ? rawWeightGrams : 0

  if (isInvalidDistance) {
    return {
      ultrasonic_cm: null,
      capacity_percent: null,
      weight_grams: Number(weightGrams.toFixed(2)),
      is_full: false,
      sensor_status: 'SENSOR_ERROR',
    }
  }

  const distanceCm = Number(rawDistance)
  const clampedDepth = Math.min(maxHeight, Math.max(0, maxHeight - distanceCm))
  const capacityPercent = Number(((clampedDepth / maxHeight) * 100).toFixed(2))
  const isFull = Boolean(reading?.is_full) || distanceCm <= fullThreshold

  return {
    ultrasonic_cm: Number(distanceCm.toFixed(2)),
    capacity_percent: capacityPercent,
    weight_grams: Number(weightGrams.toFixed(2)),
    is_full: isFull,
    sensor_status: isFull ? 'FULL' : 'NORMAL',
  }
}

export async function GET(request) {
  const session = await verifyServerSession()
  if (!session.authenticated && !isAuthorizedDeviceRequest(request)) {
    return NextResponse.json({ error: 'Tidak memiliki akses.' }, { status: 401 })
  }

  if (!isSupabaseAdminConfigured()) {
    return NextResponse.json({
      configured: false,
      message: 'Supabase belum dikonfigurasi pada .env. Menjalankan mode data lokal.',
    })
  }

  const supabase = createAdminClient()
  const stationCode = request.nextUrl.searchParams.get('station') || DEFAULT_STATION_CODE

  const { data: station, error: stationErr } = await supabase
    .from('stations')
    .select('*')
    .eq('code', stationCode)
    .single()

  if (stationErr || !station) {
    return NextResponse.json(
      { configured: true, error: 'Stasiun tidak ditemukan di Supabase.' },
      { status: 404 }
    )
  }

  const [
    { data: compartments },
    { data: recentDetections },
    { data: recentTelemetry },
    { data: hardwareLogs },
  ] = await Promise.all([
    supabase
      .from('compartments')
      .select('*')
      .eq('station_id', station.id)
      .eq('is_active', true)
      .order('slot_number', { ascending: true }),
    supabase
      .from('detection_events')
      .select('*')
      .eq('station_id', station.id)
      .order('created_at', { ascending: false })
      .limit(25),
    supabase
      .from('telemetry_logs')
      .select('*')
      .eq('station_id', station.id)
      .order('recorded_at', { ascending: false })
      .limit(100),
    supabase
      .from('hardware_command_logs')
      .select('*')
      .eq('station_id', station.id)
      .order('created_at', { ascending: false })
      .limit(10),
  ])

  return NextResponse.json({
    configured: true,
    station,
    compartments: compartments ?? [],
    recentDetections: recentDetections ?? [],
    recentTelemetry: recentTelemetry ?? [],
    hardwareLogs: hardwareLogs ?? [],
  })
}

export async function POST(request) {
  if (!isAuthorizedDeviceRequest(request)) {
    return NextResponse.json({ error: 'Device key tidak valid.' }, { status: 401 })
  }

  let body
  try {
    body = await request.json()
  } catch {
    return NextResponse.json({ error: 'Payload JSON tidak valid.' }, { status: 400 })
  }

  if (!isSupabaseAdminConfigured()) {
    return NextResponse.json(
      {
        saved: false,
        configured: false,
        message: 'Supabase belum dikonfigurasi pada .env; payload diterima tanpa penyimpanan database.',
      },
      { status: 202 }
    )
  }

  const supabase = createAdminClient()
  const stationCode = body?.station_code || DEFAULT_STATION_CODE

  const { data: station, error: stationErr } = await supabase
    .from('stations')
    .select('id, code')
    .eq('code', stationCode)
    .single()

  if (stationErr || !station) {
    return NextResponse.json(
      { error: `Stasiun '${stationCode}' belum terdaftar. Jalankan database/seed.sql.` },
      { status: 404 }
    )
  }

  const { data: compartments, error: compErr } = await supabase
    .from('compartments')
    .select('id, slot_number, actuator_code, max_height_cm, full_threshold_cm')
    .eq('station_id', station.id)

  if (compErr || !compartments?.length) {
    return NextResponse.json(
      { error: 'Data kompartemen belum tersedia. Jalankan database/seed.sql.' },
      { status: 404 }
    )
  }

  const bySlot = new Map(compartments.map((c) => [c.slot_number, c]))
  const eventType = body?.event_type || 'telemetry'

  if (eventType === 'detection') {
    const slotNumber = Number(body?.kompartemen)
    const compartment = bySlot.get(slotNumber) || null
    const confidence = Math.min(1, Math.max(0, Number(body?.confidence ?? 0)))
    const status = body?.status === 'VALID' ? 'VALID' : 'REJECT'
    const actuatorCode = ['KOMP_1', 'KOMP_2', 'RETURN_TRAY'].includes(body?.kode_aktuator)
      ? body.kode_aktuator
      : 'RETURN_TRAY'

    const { error } = await supabase.from('detection_events').insert({
      station_id: station.id,
      compartment_id: compartment?.id ?? null,
      detected_class: body?.kelas ?? null,
      confidence: Number(confidence.toFixed(4)),
      status,
      actuator_code: actuatorCode,
      label: String(body?.label || 'UNKNOWN / BUKAN E-WASTE'),
    })

    if (error) {
      return NextResponse.json({ error: error.message }, { status: 500 })
    }

    return NextResponse.json({ saved: true, event_type: 'detection' })
  }

  // Default: event_type === 'telemetry' (pengiriman periodik 2 menit dari ESP32 -> Raspberry Pi)
  const readings = Array.isArray(body?.compartments) ? body.compartments : []
  if (!readings.length) {
    return NextResponse.json(
      { error: 'Field compartments harus berisi minimal 1 pembacaan sensor.' },
      { status: 400 }
    )
  }

  const rows = []
  for (const reading of readings) {
    const comp = bySlot.get(Number(reading?.slot_number))
    if (!comp) continue
    const normalized = normalizeCompartmentTelemetry(reading, comp)
    rows.push({
      station_id: station.id,
      compartment_id: comp.id,
      ...normalized,
    })
  }

  if (!rows.length) {
    return NextResponse.json({ error: 'Tidak ada slot kompartemen yang cocok.' }, { status: 400 })
  }

  const { error } = await supabase.from('telemetry_logs').insert(rows)
  if (error) {
    return NextResponse.json({ error: error.message }, { status: 500 })
  }

  return NextResponse.json({ saved: true, event_type: 'telemetry', count: rows.length })
}
