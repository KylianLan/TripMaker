import { api } from './client'
import type { AvoidZoneInput, TripDetail } from '@/types'

function unwrap<T>(raw: unknown): T {
  if (raw && typeof raw === 'object' && 'data' in raw) {
    return (raw as { data: T }).data
  }
  return raw as T
}

export const avoidZonesApi = {
  async create(tripId: number, payload: AvoidZoneInput): Promise<TripDetail> {
    const { data } = await api.post<unknown>(`/trips/${tripId}/avoid-zones`, payload)
    return unwrap<TripDetail>(data)
  },

  async update(
    tripId: number,
    zoneId: number,
    payload: Partial<AvoidZoneInput>,
  ): Promise<TripDetail> {
    const { data } = await api.patch<unknown>(`/trips/${tripId}/avoid-zones/${zoneId}`, payload)
    return unwrap<TripDetail>(data)
  },

  async remove(tripId: number, zoneId: number): Promise<TripDetail> {
    const { data } = await api.delete<unknown>(`/trips/${tripId}/avoid-zones/${zoneId}`)
    return unwrap<TripDetail>(data)
  },
}
