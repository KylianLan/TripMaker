import { ref } from 'vue'
import type { Coordinates } from '@/types'
import { isAndroid, isIOS, isTauri } from '@/utils/platform'

export function useGps() {
  const position = ref<Coordinates | null>(null)
  const error = ref<string | null>(null)
  const loading = ref(false)

  let webWatchId: number | null = null
  let tauriWatchId: number | null = null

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
    minIntervalMs = 3000,
  ): Promise<void> {
    await clearWatch()
    error.value = null
    let lastEmitAt = 0

    function emitPosition(coords: Coordinates): void {
      const now = Date.now()
      if (lastEmitAt !== 0 && now - lastEmitAt < minIntervalMs) {
        return
      }
      lastEmitAt = now
      position.value = coords
      onUpdate(coords)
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
          { enableHighAccuracy: true, timeout: 10000, maximumAge: 3000 },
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
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 3000 },
    )
  }

  async function clearWatch(): Promise<void> {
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
