import { onUnmounted, ref } from 'vue'
import { liveApi } from '@/api/live'
import { useLiveStorage } from '@/composables/useLiveStorage'
import { useLiveStore } from '@/stores/live'
import { useSettingsStore } from '@/stores/settings'
import type { Coordinates, LiveReport, LiveReportCategory } from '@/types'
import { extractApiError } from '@/utils/errors'

const POLL_INTERVAL_MS = 25000

const TTL_MS: Record<LiveReportCategory, number | null> = {
  slowdown: 30 * 60 * 1000,
  danger: 2 * 60 * 60 * 1000,
  roadworks: 24 * 60 * 60 * 1000,
  radar: null,
}

export function useLiveReports() {
  const storage = useLiveStorage()
  const liveStore = useLiveStore()
  const settings = useSettingsStore()

  const reports = ref<LiveReport[]>([])
  const currentBbox = ref<[number, number, number, number] | null>(null)
  const submitting = ref(false)
  const loading = ref(false)

  let pollTimer: number | null = null
  let lastFetchAt = 0
  let unmounted = false

  async function fetchReports(force = false): Promise<void> {
    if (unmounted) return
    if (typeof navigator !== 'undefined' && !navigator.onLine) return
    const now = Date.now()
    if (!force && now - lastFetchAt < 4000) return
    lastFetchAt = now
    loading.value = true
    try {
      const serverReports = await liveApi.listReports(currentBbox.value)
      const localOptimistic = reports.value.filter(
        (r) => r.id < 0 && (r.expires_at === null || new Date(r.expires_at).getTime() > now),
      )
      reports.value = [...serverReports, ...localOptimistic]
    } catch {
      // Keep last known reports on transient errors
    } finally {
      loading.value = false
    }
  }

  function updateBbox(bbox: [number, number, number, number]): void {
    currentBbox.value = bbox
    void fetchReports(false)
  }

  function startPolling(): void {
    stopPolling()
    void fetchReports(true)
    pollTimer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void fetchReports(true)
      }
    }, POLL_INTERVAL_MS)
  }

  function stopPolling(): void {
    if (pollTimer !== null) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  async function submitReport(
    category: LiveReportCategory,
    coords: Coordinates,
    note?: string,
  ): Promise<{ queuedOffline: boolean }> {
    submitting.value = true
    const clientCreatedAt = new Date().toISOString()
    const cleanNote = category === 'radar' ? null : (note?.trim() || null)
    const payload = {
      category,
      latitude: coords.latitude,
      longitude: coords.longitude,
      note: cleanNote,
      client_created_at: clientCreatedAt,
    }

    try {
      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        throw new TypeError('Offline')
      }
      const created = await liveApi.createReport(payload)
      reports.value = [created, ...reports.value.filter((r) => r.id !== created.id)]
      settings.notify('Signalement publié.', 'success')
      return { queuedOffline: false }
    } catch (err) {
      const info = extractApiError(err)
      if (info.isNetwork || (typeof navigator !== 'undefined' && !navigator.onLine)) {
        const tempId = -Date.now()
        await storage.enqueuePendingReport({
          id: `report-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          createdAt: clientCreatedAt,
          payload,
        })
        await liveStore.refreshPendingCounts()
        const ttl = TTL_MS[category]
        reports.value = [
          {
            id: tempId,
            category,
            latitude: coords.latitude,
            longitude: coords.longitude,
            note: cleanNote,
            author_name: 'Vous (en attente)',
            is_mine: true,
            created_at: clientCreatedAt,
            expires_at: ttl != null ? new Date(Date.now() + ttl).toISOString() : null,
          },
          ...reports.value,
        ]
        settings.notify('Signalement mis en file d’attente hors-ligne.', 'info')
        return { queuedOffline: true }
      }
      throw err
    } finally {
      submitting.value = false
    }
  }

  async function removeReport(reportId: number): Promise<void> {
    if (reportId < 0) {
      reports.value = reports.value.filter((r) => r.id !== reportId)
      return
    }
    await liveApi.deleteReport(reportId)
    reports.value = reports.value.filter((r) => r.id !== reportId)
    settings.notify('Signalement retiré.', 'info')
  }

  onUnmounted(() => {
    unmounted = true
    stopPolling()
  })

  return {
    reports,
    loading,
    submitting,
    updateBbox,
    fetchReports,
    startPolling,
    stopPolling,
    submitReport,
    removeReport,
  }
}
