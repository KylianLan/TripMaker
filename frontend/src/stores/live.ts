import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { liveApi } from '@/api/live'
import { tripsApi } from '@/api/trips'
import { useLiveStorage } from '@/composables/useLiveStorage'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import type {
  GeoPlace,
  LiveRecordingSession,
  LiveRecordingStatus,
  RecordedGpsPoint,
  TransportMode,
  ValhallaResponse,
} from '@/types'
import { extractApiError } from '@/utils/errors'

export const useLiveStore = defineStore('live', () => {
  const storage = useLiveStorage()
  const settings = useSettingsStore()
  const tripsStore = useTripsStore()

  const status = ref<LiveRecordingStatus>('idle')
  const sessionId = ref<string | null>(null)
  const startedAt = ref<string | null>(null)
  const activeDurationMs = ref(0)
  const distanceMeters = ref(0)
  const points = ref<RecordedGpsPoint[]>([])
  const transportMode = ref<TransportMode>('car')
  const avoidHighways = ref(false)
  const avoidTolls = ref(false)
  const startLabel = ref<string | null>(null)
  const endLabel = ref<string | null>(null)
  const routeStops = ref<GeoPlace[]>([])
  const valhallaResponse = ref<ValhallaResponse | null>(null)

  const pendingTripsCount = ref(0)
  const pendingReportsCount = ref(0)
  const syncingPending = ref(false)
  const hydrated = ref(false)

  const trackCoords = computed<[number, number][]>(() =>
    points.value.map((p) => [p.lng, p.lat]),
  )

  const durationSeconds = computed(() => Math.max(0, Math.round(activeDurationMs.value / 1000)))

  const averageSpeedKmh = computed(() => {
    const hours = activeDurationMs.value / 3600000
    if (hours <= 0.001 || distanceMeters.value <= 0) return 0
    return Math.round((distanceMeters.value / 1000) / hours)
  })

  const totalPendingSync = computed(() => pendingTripsCount.value + pendingReportsCount.value)

  function toSessionSnapshot(): LiveRecordingSession {
    return {
      id: sessionId.value ?? `live-${Date.now()}`,
      status: status.value,
      startedAt: startedAt.value ?? new Date().toISOString(),
      activeDurationMs: activeDurationMs.value,
      distanceMeters: distanceMeters.value,
      points: points.value,
      transportMode: transportMode.value,
      avoidHighways: avoidHighways.value,
      avoidTolls: avoidTolls.value,
      startLabel: startLabel.value,
      endLabel: endLabel.value,
      stops: routeStops.value,
      valhallaResponse: valhallaResponse.value,
    }
  }

  function resetSession(): void {
    status.value = 'idle'
    sessionId.value = null
    startedAt.value = null
    activeDurationMs.value = 0
    distanceMeters.value = 0
    points.value = []
    startLabel.value = null
    endLabel.value = null
    routeStops.value = []
    valhallaResponse.value = null
  }

  async function refreshPendingCounts(): Promise<void> {
    const [trips, reports] = await Promise.all([
      storage.listPendingTrips(),
      storage.listPendingReports(),
    ])
    pendingTripsCount.value = trips.length
    pendingReportsCount.value = reports.length
  }

  async function hydrateFromStorage(): Promise<boolean> {
    await refreshPendingCounts()
    if (hydrated.value) return false
    hydrated.value = true
    const saved = await storage.loadActiveSession()
    if (!saved || saved.status === 'idle') return false

    sessionId.value = saved.id
    startedAt.value = saved.startedAt
    activeDurationMs.value = saved.activeDurationMs ?? 0
    distanceMeters.value = saved.distanceMeters ?? 0
    points.value = Array.isArray(saved.points) ? saved.points : []
    transportMode.value = saved.transportMode ?? 'car'
    avoidHighways.value = Boolean(saved.avoidHighways)
    avoidTolls.value = Boolean(saved.avoidTolls)
    startLabel.value = saved.startLabel ?? null
    endLabel.value = saved.endLabel ?? null
    routeStops.value = Array.isArray(saved.stops) ? saved.stops : []
    valhallaResponse.value = saved.valhallaResponse ?? null
    // Restore active recording in paused state so user explicitly resumes
    status.value = saved.status === 'review' ? 'review' : 'paused'
    return true
  }

  async function flushPendingSync(): Promise<void> {
    if (syncingPending.value || (typeof navigator !== 'undefined' && !navigator.onLine)) return
    syncingPending.value = true
    let syncedTrips = 0
    try {
      const pendingTrips = await storage.listPendingTrips()
      for (const item of pendingTrips) {
        try {
          await tripsApi.createFromRecording(item.payload)
          await storage.removePendingTrip(item.id)
          syncedTrips += 1
        } catch (err) {
          const info = extractApiError(err)
          if (info.isNetwork) {
            break
          }
          // Non-recoverable validation error: drop stuck item
          if (info.status === 422 || info.status === 400) {
            await storage.removePendingTrip(item.id)
          }
        }
      }

      const pendingReports = await storage.listPendingReports()
      for (const item of pendingReports) {
        try {
          await liveApi.createReport(item.payload)
          await storage.removePendingReport(item.id)
        } catch (err) {
          const info = extractApiError(err)
          if (info.isNetwork) {
            break
          }
          // Drop expired or invalid queued report
          if (info.status === 422 || info.status === 400) {
            await storage.removePendingReport(item.id)
          }
        }
      }

      await refreshPendingCounts()
      if (syncedTrips > 0) {
        settings.notify(
          syncedTrips === 1
            ? '1 trajet enregistré hors-ligne a été synchronisé.'
            : `${syncedTrips} trajets enregistrés hors-ligne ont été synchronisés.`,
          'success',
        )
        void tripsStore.fetchTrips().catch(() => undefined)
      }
    } finally {
      syncingPending.value = false
    }
  }

  return {
    status,
    sessionId,
    startedAt,
    activeDurationMs,
    distanceMeters,
    points,
    transportMode,
    avoidHighways,
    avoidTolls,
    startLabel,
    endLabel,
    routeStops,
    valhallaResponse,
    pendingTripsCount,
    pendingReportsCount,
    syncingPending,
    trackCoords,
    durationSeconds,
    averageSpeedKmh,
    totalPendingSync,
    toSessionSnapshot,
    resetSession,
    refreshPendingCounts,
    hydrateFromStorage,
    flushPendingSync,
  }
})
