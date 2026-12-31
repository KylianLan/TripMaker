import { onUnmounted } from 'vue'
import { geoApi } from '@/api/geo'
import { tripsApi } from '@/api/trips'
import { useLiveStorage } from '@/composables/useLiveStorage'
import { useLiveStore } from '@/stores/live'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import type {
  Coordinates,
  CreateTripFromRecordingPayload,
  GeoPlace,
  TransportMode,
  TripDetail,
  ValhallaResponse,
} from '@/types'
import { extractApiError } from '@/utils/errors'
import { haversineMeters } from '@/utils/polyline'

export interface StartRecordingMeta {
  transportMode?: TransportMode
  avoidHighways?: boolean
  avoidTolls?: boolean
  startLabel?: string | null
  endLabel?: string | null
  stops?: GeoPlace[]
  valhallaResponse?: ValhallaResponse | null
  initialPosition?: Coordinates | null
}

export function useLiveRecording() {
  const liveStore = useLiveStore()
  const storage = useLiveStorage()
  const settings = useSettingsStore()
  const tripsStore = useTripsStore()

  let tickTimer: number | null = null
  let lastTickAt = 0
  let pointsSinceSave = 0

  function startTimer(): void {
    stopTimer()
    lastTickAt = Date.now()
    tickTimer = window.setInterval(() => {
      if (liveStore.status !== 'recording') return
      const now = Date.now()
      const delta = Math.max(0, now - lastTickAt)
      lastTickAt = now
      liveStore.activeDurationMs += delta
    }, 1000)
  }

  function stopTimer(): void {
    if (tickTimer !== null) {
      clearInterval(tickTimer)
      tickTimer = null
    }
  }

  function persistNow(): void {
    pointsSinceSave = 0
    if (liveStore.status === 'idle') return
    void storage.saveActiveSession(liveStore.toSessionSnapshot())
  }

  function recordFix(coords: Coordinates): void {
    if (liveStore.status !== 'recording') return
    const ts = coords.timestamp ?? Date.now()

    if (liveStore.points.length > 0 && coords.accuracy != null && coords.accuracy > 65) {
      return
    }

    if (liveStore.points.length > 0) {
      const last = liveStore.points[liveStore.points.length - 1]
      const dist = haversineMeters(last.lat, last.lng, coords.latitude, coords.longitude)
      // Filter stationary GPS jitter
      if (dist < 4) return
      const dtSec = Math.max(0, (ts - last.ts) / 1000)
      // Reject implausible jumps (> 324 km/h)
      if (dtSec > 0 && dist / dtSec > 90) return
      liveStore.distanceMeters += dist
    }

    liveStore.points.push({
      lng: Number(coords.longitude.toFixed(6)),
      lat: Number(coords.latitude.toFixed(6)),
      ts,
      speed: coords.speed ?? null,
    })

    pointsSinceSave += 1
    if (pointsSinceSave >= 3) {
      persistNow()
    }
  }

  function startRecording(meta?: StartRecordingMeta): void {
    liveStore.resetSession()
    liveStore.sessionId = `live-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
    liveStore.startedAt = new Date().toISOString()
    liveStore.status = 'recording'
    if (meta?.transportMode) liveStore.transportMode = meta.transportMode
    if (meta?.avoidHighways !== undefined) {
      liveStore.avoidHighways = meta.transportMode === 'bike' ? false : meta.avoidHighways
    }
    if (meta?.avoidTolls !== undefined) {
      liveStore.avoidTolls = meta.transportMode === 'bike' ? false : meta.avoidTolls
    }
    liveStore.startLabel = meta?.startLabel ?? null
    liveStore.endLabel = meta?.endLabel ?? null
    liveStore.routeStops = meta?.stops ? [...meta.stops] : []
    liveStore.valhallaResponse = meta?.valhallaResponse ?? null

    if (meta?.initialPosition) {
      recordFix(meta.initialPosition)
    }

    startTimer()
    persistNow()
  }

  function pauseRecording(): void {
    if (liveStore.status !== 'recording') return
    const now = Date.now()
    liveStore.activeDurationMs += Math.max(0, now - lastTickAt)
    liveStore.status = 'paused'
    stopTimer()
    persistNow()
  }

  function resumeRecording(): void {
    if (liveStore.status !== 'paused') return
    liveStore.status = 'recording'
    startTimer()
    persistNow()
  }

  function stopToReview(): void {
    if (liveStore.status === 'recording') {
      const now = Date.now()
      liveStore.activeDurationMs += Math.max(0, now - lastTickAt)
    }
    stopTimer()
    liveStore.status = 'review'
    persistNow()
  }

  function continueFromReview(): void {
    if (liveStore.status !== 'review') return
    liveStore.status = 'paused'
    persistNow()
  }

  async function discardRecording(): Promise<void> {
    stopTimer()
    liveStore.resetSession()
    await storage.clearActiveSession()
  }

  async function saveRecording(options: {
    title: string
    archiveDirectly: boolean
    carCapacity?: number | null
    fallbackPosition?: Coordinates | null
  }): Promise<{ trip?: TripDetail; queuedOffline: boolean }> {
    let coords: [number, number][] = liveStore.points.map((p) => [p.lng, p.lat])
    if (coords.length === 1) {
      coords = [coords[0], coords[0]]
    } else if (coords.length === 0 && options.fallbackPosition) {
      const pt: [number, number] = [
        Number(options.fallbackPosition.longitude.toFixed(6)),
        Number(options.fallbackPosition.latitude.toFixed(6)),
      ]
      coords = [pt, pt]
    }
    if (coords.length < 2) {
      throw new Error('Aucun point GPS enregistré pour sauvegarder ce trajet.')
    }

    let startLabel = liveStore.startLabel
    let endLabel = liveStore.endLabel
    if (typeof navigator !== 'undefined' && navigator.onLine) {
      if (!startLabel) {
        try {
          const rev = await geoApi.reverse(coords[0][1], coords[0][0])
          if (rev.label) startLabel = rev.label
        } catch {
          // Best-effort reverse geocoding
        }
      }
      if (!endLabel) {
        try {
          const last = coords[coords.length - 1]
          const rev = await geoApi.reverse(last[1], last[0])
          if (rev.label) endLabel = rev.label
        } catch {
          // Best-effort reverse geocoding
        }
      }
    }

    const payload: CreateTripFromRecordingPayload = {
      title: options.title.trim(),
      transport_mode: liveStore.transportMode,
      car_capacity: options.carCapacity ?? null,
      avoid_highways: liveStore.transportMode === 'bike' ? false : liveStore.avoidHighways,
      avoid_tolls: liveStore.transportMode === 'bike' ? false : liveStore.avoidTolls,
      status: options.archiveDirectly ? 'completed' : 'planned',
      coordinates: coords,
      total_distance_meters: Math.round(liveStore.distanceMeters),
      total_duration_seconds: liveStore.durationSeconds,
      start_label: startLabel,
      end_label: endLabel,
      stops: liveStore.routeStops.map((s) => ({
        label: s.label,
        latitude: s.latitude,
        longitude: s.longitude,
      })),
      valhalla_response: liveStore.valhallaResponse ?? null,
    }

    try {
      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        throw new TypeError('Offline')
      }
      const created = await tripsApi.createFromRecording(payload)
      stopTimer()
      liveStore.resetSession()
      await storage.clearActiveSession()
      void tripsStore.fetchTrips().catch(() => undefined)
      return { trip: created, queuedOffline: false }
    } catch (err) {
      const info = extractApiError(err)
      if (info.isNetwork || (typeof navigator !== 'undefined' && !navigator.onLine)) {
        const queueId = liveStore.sessionId ?? `pending-trip-${Date.now()}`
        await storage.enqueuePendingTrip({
          id: queueId,
          createdAt: new Date().toISOString(),
          payload,
        })
        stopTimer()
        liveStore.resetSession()
        await storage.clearActiveSession()
        await liveStore.refreshPendingCounts()
        settings.notify(
          'Trajet sauvegardé hors-ligne. Il sera synchronisé automatiquement.',
          'info',
          4500,
        )
        return { queuedOffline: true }
      }
      throw err
    }
  }

  onUnmounted(() => {
    stopTimer()
  })

  return {
    recordFix,
    startRecording,
    pauseRecording,
    resumeRecording,
    stopToReview,
    continueFromReview,
    discardRecording,
    saveRecording,
    resumeTimerIfActive: () => {
      if (liveStore.status === 'recording') startTimer()
    },
  }
}
