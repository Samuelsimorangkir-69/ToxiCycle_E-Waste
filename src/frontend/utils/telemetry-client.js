'use client'

import { useCallback, useEffect, useState } from 'react'

const DEFAULT_STATION = 'TC-PBL-01'

/**
 * Shared client hook for polling and manually refreshing live telemetry from /api/telemetry.
 * Gracefully reports isLive = false when Supabase is not configured in .env.
 */
export function useLiveTelemetry({ stationCode = DEFAULT_STATION, pollIntervalMs = 30000 } = {}) {
  const [payload, setPayload] = useState(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState(null)
  const [lastSyncedAt, setLastSyncedAt] = useState(null)

  const fetchTelemetry = useCallback(async () => {
    try {
      const res = await fetch(`/api/telemetry?station=${encodeURIComponent(stationCode)}`, {
        cache: 'no-store',
      })
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`)
      }
      const json = await res.json()
      setPayload(json)
      setError(null)
      setLastSyncedAt(new Date())
      return json
    } catch (err) {
      setError(err?.message || 'Gagal memuat telemetri')
      return null
    } finally {
      setIsLoading(false)
    }
  }, [stationCode])

  useEffect(() => {
    fetchTelemetry()
    if (!pollIntervalMs) return undefined
    const timer = setInterval(fetchTelemetry, pollIntervalMs)
    return () => clearInterval(timer)
  }, [fetchTelemetry, pollIntervalMs])

  const isLive = Boolean(payload?.configured && Array.isArray(payload?.compartments))

  return {
    payload,
    isLive,
    isLoading,
    error,
    lastSyncedAt,
    refresh: fetchTelemetry,
  }
}

export function formatTimeShort(isoString) {
  if (!isoString) return '—'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function mapSlotToPriceId(compartment) {
  const slug = String(compartment?.slug || '').toLowerCase()
  const name = String(compartment?.name || '').toLowerCase()
  if (compartment?.slot_number === 1 || slug.includes('baterai') || name.includes('baterai')) {
    return 'battery-powerbank'
  }
  if (compartment?.slot_number === 2 || slug.includes('pcb') || name.includes('pcb')) {
    return 'pcb'
  }
  if (slug.includes('keyboard') || name.includes('keyboard')) return 'keyboard-mouse'
  if (slug.includes('kabel') || name.includes('kabel')) return 'cable'
  if (slug.includes('charger') || name.includes('charger')) return 'charger-adapter'
  return slug || `slot-${compartment?.slot_number}`
}

export function getShortChamberLabel(compartment) {
  const slot = compartment?.slot_number
  const name = String(compartment?.name || '')
  if (name.toLowerCase().includes('baterai')) return 'Baterai'
  if (name.toLowerCase().includes('pcb')) return 'PCB'
  const parts = name.split('—')
  if (parts.length > 1) return parts[1].trim()
  return `Komp ${slot ?? ''}`.trim()
}
