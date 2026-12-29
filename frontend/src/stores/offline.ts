import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { TripDetail } from '@/types'

export interface CachedTripMeta {
  id: number
  title: string
  transport_mode: TripDetail['transport_mode']
  total_distance_meters: number
  total_duration_seconds: number
  updated_at: string
  has_tiles: boolean
  tiles_path: string | null
}

export const useOfflineStore = defineStore('offline', () => {
  const cachedTrips = ref<CachedTripMeta[]>([])
  const downloadingIds = ref<number[]>([])
  const syncing = ref(false)
  const lastSyncAt = ref<string | null>(localStorage.getItem('tm_offline_last_sync'))

  function setCachedTrips(list: CachedTripMeta[]): void {
    cachedTrips.value = list
  }

  function markDownloading(id: number, active: boolean): void {
    if (active) {
      if (!downloadingIds.value.includes(id)) downloadingIds.value.push(id)
    } else {
      downloadingIds.value = downloadingIds.value.filter((item) => item !== id)
    }
  }

  function isDownloading(id: number): boolean {
    return downloadingIds.value.includes(id)
  }

  function isCached(id: number): boolean {
    return cachedTrips.value.some((t) => t.id === id)
  }

  function setLastSync(iso: string): void {
    lastSyncAt.value = iso
    try {
      localStorage.setItem('tm_offline_last_sync', iso)
    } catch {
      // ignore
    }
  }

  return {
    cachedTrips,
    downloadingIds,
    syncing,
    lastSyncAt,
    setCachedTrips,
    markDownloading,
    isDownloading,
    isCached,
    setLastSync,
  }
})
