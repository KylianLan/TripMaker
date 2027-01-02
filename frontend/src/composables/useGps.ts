import { ref } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import type { Coordinates } from '@/types'
import { isAndroid, isIOS, isTauri } from '@/utils/platform'

export interface GpsWatchOptions {
  activeIntervalMs?: number
  batterySaverIntervalMs?: number
  backgroundIntervalMs?: number
}

export function useGps() {
  const settings = useSettingsStore()
  const position = ref<Coordinates | null>(null)
  const error = ref<string | null>(null)
  const loading = ref(false)

  let webWatchId: number | null = null
  let tauriWatchId: number | null = null
  let visibilityListener: (() => void) | null = null

  function mapGeoError(err: unknown): string {
    if (err && typeof err === 'object' && 'code' in err) {
      const code = Number((err as { code: number }).code)
      if (code === 1) return 'Accès à la position refusé. Autorisez la géolocalisation.'
      if (code === 2) return 'Position GPS indisponible pour le moment.'
      if (code === 3) return 'Délai dépassé lors de la récupération de la position.'
    }
    if (err instanceof Error && err.message) {
      if (err.message.toLowerCase().includes('denied') || err.message.toLowerCase().includes('permission')) {
        return 'Accès à la position refusé. Autorisez la géolocalisation.'
      }
      return err.message
    }
    return 'Impossible de récupérer la position GPS.'
  }

  async function ensureTauriPermission(): Promise<boolean> {
    const geo = await import('@tauri-apps/plugin-geolocation')
    let status = await geo.checkPermissions()
    if (status.location !== 'granted' && status.coarseLocation !== 'granted') {
      status = await geo.requestPermissions(['location'])
    }
    return status.location === 'granted' || status.coarseLocation === 'granted'
  }

  async function getCurrentPosition(): Promise<Coordinates> {
    loading.value = true
    error.value = null
    try {
      if (isTauri() && (isAndroid() || isIOS())) {
        const granted = await ensureTauriPermission()
        if (!granted) throw new Error('Permission GPS refusée.')
        const geo = await import('@tauri-apps/plugin-geolocation')
        const pos = await geo.getCurrentPosition({
          enableHighAccuracy: true,
          timeout: 12000,
          maximumAge: 5000,
        })
        const coords: Coordinates = {
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          heading: pos.coords.heading ?? null,
          speed: pos.coords.speed ?? null,
          accuracy: pos.coords.accuracy ?? null,
          timestamp: pos.timestamp,
        }
        position.value = coords
        return coords
      }

      if (!('geolocation' in navigator)) {
        throw new Error('La géolocalisation n’est pas disponible sur cet appareil.')
      }

      const coords = await new Promise<Coordinates>((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            resolve({
              latitude: pos.coords.latitude,
              longitude: pos.coords.longitude,
              heading: pos.coords.heading ?? null,
              speed: pos.coords.speed ?? null,
              accuracy: pos.coords.accuracy ?? null,
              timestamp: pos.timestamp,
            })
          },
          (err) => reject(err),
          { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 },
        )
      })
      position.value = coords
      return coords
    } catch (err) {
      const message = mapGeoError(err)
      error.value = message
      throw new Error(message)
    } finally {
      loading.value = false
    }
  }

  async function watchPosition(
    onUpdate: (coords: Coordinates) => void,
    onError?: (message: string) => void,
    options: GpsWatchOptions = {},
  ): Promise<void> {
    await clearWatch()
    error.value = null

    const activeIntervalMs = options.activeIntervalMs ?? 3000
    const batterySaverIntervalMs = options.batterySaverIntervalMs ?? 4000
    const backgroundIntervalMs = options.backgroundIntervalMs ?? 15000
    const maxAgeMs = Math.min(activeIntervalMs, 1000)

    let lastEmitAt = 0

    function getEffectiveIntervalMs(): number {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
        return backgroundIntervalMs
      }
      if (settings.batterySaverEnabled) {
        return batterySaverIntervalMs
      }
      return activeIntervalMs
    }

    function emitPosition(coords: Coordinates): void {
      const now = Date.now()
      if (lastEmitAt !== 0 && now - lastEmitAt < getEffectiveIntervalMs()) {
        return
      }
      lastEmitAt = now
      position.value = coords
      onUpdate(coords)
    }

    if (typeof document !== 'undefined') {
      visibilityListener = () => {
        if (document.visibilityState === 'visible') {
          lastEmitAt = 0
        }
      }
      document.addEventListener('visibilitychange', visibilityListener)
    }

    if (isTauri() && (isAndroid() || isIOS())) {
      try {
        const granted = await ensureTauriPermission()
        if (!granted) {
          const msg = 'Accès à la position refusé. Autorisez la géolocalisation.'
          error.value = msg
          onError?.(msg)
          return
        }
        const geo = await import('@tauri-apps/plugin-geolocation')
        tauriWatchId = await geo.watchPosition(
          { enableHighAccuracy: true, timeout: 10000, maximumAge: maxAgeMs },
          (pos, err) => {
            if (err) {
              const msg = mapGeoError(err)
              error.value = msg
              onError?.(msg)
              return
            }
            if (pos) {
              emitPosition({
                latitude: pos.coords.latitude,
                longitude: pos.coords.longitude,
                heading: pos.coords.heading ?? null,
                speed: pos.coords.speed ?? null,
                accuracy: pos.coords.accuracy ?? null,
                timestamp: pos.timestamp,
              })
            }
          },
        )
        return
      } catch {
        // Fallback to web geolocation
      }
    }

    if (!('geolocation' in navigator)) {
      const msg = 'La géolocalisation n’est pas disponible sur cet appareil.'
      error.value = msg
      onError?.(msg)
      return
    }

    webWatchId = navigator.geolocation.watchPosition(
      (pos) => {
        emitPosition({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          heading: pos.coords.heading ?? null,
          speed: pos.coords.speed ?? null,
          accuracy: pos.coords.accuracy ?? null,
          timestamp: pos.timestamp,
        })
      },
      (err) => {
        const msg = mapGeoError(err)
        error.value = msg
        onError?.(msg)
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: maxAgeMs },
    )
  }

  async function clearWatch(): Promise<void> {
    if (visibilityListener && typeof document !== 'undefined') {
      document.removeEventListener('visibilitychange', visibilityListener)
      visibilityListener = null
    }
    if (webWatchId !== null && 'geolocation' in navigator) {
      navigator.geolocation.clearWatch(webWatchId)
      webWatchId = null
    }
    if (tauriWatchId !== null) {
      try {
        const geo = await import('@tauri-apps/plugin-geolocation')
        await geo.clearWatch(tauriWatchId)
      } catch {
        // ignore
      }
      tauriWatchId = null
    }
  }

  return {
    position,
    error,
    loading,
    getCurrentPosition,
    watchPosition,
    clearWatch,
  }
}
