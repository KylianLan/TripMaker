import { api } from './client'
import type { GeoPlace } from '@/types'

function normalizePlace(item: Record<string, unknown>): GeoPlace {
  const lat = Number(item.latitude ?? item.lat ?? 0)
  const lng = Number(item.longitude ?? item.lng ?? item.lon ?? 0)
  return {
    label: String(item.label ?? item.name ?? item.display_name ?? `${lat.toFixed(4)}, ${lng.toFixed(4)}`),
    latitude: lat,
    longitude: lng,
    city: item.city ? String(item.city) : null,
    region: item.region ? String(item.region) : null,
    country: item.country ? String(item.country) : null,
  }
}

export const geoApi = {
  async autocomplete(q: string, lat?: number, lng?: number): Promise<GeoPlace[]> {
    const params: Record<string, string | number> = { q }
    if (lat != null && lng != null) {
      params.lat = lat
      params.lng = lng
    }
    const { data } = await api.get<unknown>('/geo/autocomplete', { params })
    const rawList = Array.isArray(data)
      ? data
      : Array.isArray((data as { data?: unknown })?.data)
        ? (data as { data: unknown[] }).data
        : Array.isArray((data as { results?: unknown })?.results)
          ? (data as { results: unknown[] }).results
          : []
    return rawList.map((item) => normalizePlace(item as Record<string, unknown>))
  },

  async reverse(lat: number, lng: number): Promise<GeoPlace> {
    const { data } = await api.get<unknown>('/geo/reverse', { params: { lat, lng } })
    const raw =
      data && typeof data === 'object' && 'data' in data
        ? (data as { data: Record<string, unknown> }).data
        : (data as Record<string, unknown>)
    return normalizePlace(raw ?? { latitude: lat, longitude: lng })
  },
}
