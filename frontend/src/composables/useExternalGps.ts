import { ref } from 'vue'
import { tripsApi } from '@/api/trips'
import { openUri, saveToDownloads, shareFile } from '@/native/android'
import { useSettingsStore } from '@/stores/settings'
import type { ExternalGpsLinks, TripDetail } from '@/types'
import { extractApiError } from '@/utils/errors'

function slugify(title: string): string {
  return title
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 60) || 'tripmaker-route'
}

export function buildFallbackGpsLinks(trip: TripDetail): ExternalGpsLinks {
  const existing = trip.external_gps_links ?? {}
  const firstStop = trip.stops?.[0]
  const lastStop = trip.stops?.[trip.stops.length - 1]
  const originLat = trip.start_lat ?? firstStop?.latitude
  const originLng = trip.start_lng ?? firstStop?.longitude
  const destLat = trip.end_lat ?? lastStop?.latitude ?? originLat
  const destLng = trip.end_lng ?? lastStop?.longitude ?? originLng

  const mode =
    trip.transport_mode === 'bike'
      ? 'bicycling'
      : 'driving'

  const waypoints = (trip.stops ?? [])
    .slice(0, 9)
    .map((s) => `${s.latitude},${s.longitude}`)
    .join('|')

  const googleFallback =
    originLat != null && originLng != null && destLat != null && destLng != null
      ? `https://www.google.com/maps/dir/?api=1&origin=${originLat},${originLng}&destination=${destLat},${destLng}${waypoints ? `&waypoints=${encodeURIComponent(waypoints)}` : ''}&travelmode=${mode}`
      : null

  const target = firstStop ?? (destLat != null && destLng != null ? { latitude: destLat, longitude: destLng, name: trip.end_label } : null)

  const wazeFallback = target
    ? `https://waze.com/ul?ll=${target.latitude},${target.longitude}&navigate=yes`
    : null

  const osmandFallback = target
    ? `https://osmand.net/map?pin=${target.latitude},${target.longitude}#14/${target.latitude}/${target.longitude}`
    : null

  const appleFallback =
    originLat != null && originLng != null && destLat != null && destLng != null
      ? `https://maps.apple.com/?saddr=${originLat},${originLng}&daddr=${destLat},${destLng}&dirflg=${trip.transport_mode === 'bike' ? 'c' : 'd'}`
      : null

  const geoFallback = target
    ? `geo:${target.latitude},${target.longitude}?q=${target.latitude},${target.longitude}(${encodeURIComponent(target.name)})`
    : null

  return {
    gpx_download_url: existing.gpx_download_url ?? `/api/v1/trips/${trip.id}/export/gpx`,
    google_maps_url: existing.google_maps_url ?? googleFallback,
    waze_url: existing.waze_url ?? wazeFallback,
    osmand_url: existing.osmand_url ?? osmandFallback,
    apple_maps_url: existing.apple_maps_url ?? appleFallback,
    geo_uri: existing.geo_uri ?? geoFallback,
  }
}

export function useExternalGps() {
  const settings = useSettingsStore()
  const exporting = ref(false)

  async function downloadGpx(trip: TripDetail): Promise<void> {
    exporting.value = true
    try {
      const gpx = await tripsApi.exportGpx(trip.id)
      const filename = `${slugify(trip.title)}.gpx`
      await saveToDownloads(filename, gpx, 'application/gpx+xml')
      settings.notify('Fichier GPX enregistré.', 'success')
    } catch (err) {
      settings.notify(extractApiError(err, 'Impossible de télécharger le GPX.').message, 'danger')
    } finally {
      exporting.value = false
    }
  }

  async function shareGpx(trip: TripDetail): Promise<void> {
    exporting.value = true
    try {
      const gpx = await tripsApi.exportGpx(trip.id)
      const filename = `${slugify(trip.title)}.gpx`
      await shareFile(filename, gpx, 'application/gpx+xml')
    } catch (err) {
      settings.notify(extractApiError(err, 'Impossible de partager le GPX.').message, 'danger')
    } finally {
      exporting.value = false
    }
  }

  async function openExternal(uri: string | null | undefined, label: string): Promise<void> {
    if (!uri) {
      settings.notify(`Lien ${label} indisponible pour ce voyage.`, 'warning')
      return
    }
    try {
      await openUri(uri)
    } catch {
      settings.notify(`Impossible d’ouvrir ${label}.`, 'danger')
    }
  }

  return {
    exporting,
    downloadGpx,
    shareGpx,
    openExternal,
    buildFallbackGpsLinks,
  }
}
