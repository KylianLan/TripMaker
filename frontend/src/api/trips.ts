import { api } from './client'
import type {
  CreateTripFromRecordingPayload,
  GenerateTripPayload,
  GenerationJob,
  GenerationJobItem,
  NavigationBundle,
  PastRecapResponse,
  TransportMode,
  TripDetail,
  TripSummary,
} from '@/types'

function unwrapData<T>(payload: unknown): T {
  if (payload && typeof payload === 'object' && 'data' in payload) {
    return (payload as { data: T }).data
  }
  return payload as T
}

export const tripsApi = {
  async list(updatedAfter?: string): Promise<TripSummary[]> {
    const params = updatedAfter ? { updated_after: updatedAfter } : undefined
    const { data } = await api.get<unknown>('/trips', { params })
    const unwrapped = unwrapData<TripSummary[]>(data)
    return Array.isArray(unwrapped) ? unwrapped : []
  },

  async get(id: number): Promise<TripDetail> {
    const { data } = await api.get<unknown>(`/trips/${id}`)
    return unwrapData<TripDetail>(data)
  },

  async generate(payload: GenerateTripPayload): Promise<GenerationJob> {
    const { data } = await api.post<unknown>('/trips/generate', payload)
    const raw = unwrapData<Record<string, unknown>>(data)
    const id = String(raw.id ?? raw.job_id ?? '')
    return {
      id,
      job_id: id,
      status: (raw.status as GenerationJob['status']) ?? 'queued',
      progress: typeof raw.progress === 'number' ? raw.progress : 0,
      message: raw.message ? String(raw.message) : null,
      trip_id: raw.trip_id != null ? Number(raw.trip_id) : null,
      error_message: raw.error_message ? String(raw.error_message) : null,
    }
  },

  async getJobStatus(jobId: string): Promise<GenerationJob> {
    const { data } = await api.get<unknown>(`/trips/generate/${jobId}`)
    const raw = unwrapData<Record<string, unknown>>(data)
    return {
      id: String(raw.id ?? raw.job_id ?? jobId),
      job_id: String(raw.job_id ?? raw.id ?? jobId),
      status: (raw.status as GenerationJob['status']) ?? 'queued',
      progress: typeof raw.progress === 'number' ? raw.progress : undefined,
      message: raw.message ? String(raw.message) : null,
      trip_id: raw.trip_id != null ? Number(raw.trip_id) : null,
      error_message: raw.error_message ? String(raw.error_message) : null,
    }
  },

  async listGenerationJobs(): Promise<GenerationJobItem[]> {
    const { data } = await api.get<unknown>('/trips/generation-jobs')
    const unwrapped = unwrapData<GenerationJobItem[]>(data)
    return Array.isArray(unwrapped) ? unwrapped : []
  },

  async retryGenerationJob(jobId: string): Promise<GenerationJob> {
    const { data } = await api.post<unknown>(`/trips/generation-jobs/${encodeURIComponent(jobId)}/retry`)
    const raw = unwrapData<Record<string, unknown>>(data)
    const id = String(raw.id ?? raw.job_id ?? '')
    return {
      id,
      job_id: id,
      status: (raw.status as GenerationJob['status']) ?? 'queued',
      progress: typeof raw.progress === 'number' ? raw.progress : 5,
      message: raw.message ? String(raw.message) : null,
      trip_id: raw.trip_id != null ? Number(raw.trip_id) : null,
      error_message: raw.error_message ? String(raw.error_message) : null,
    }
  },

  async deleteGenerationJob(jobId: string): Promise<void> {
    await api.delete(`/trips/generation-jobs/${encodeURIComponent(jobId)}`)
  },

  async update(
    id: number,
    payload: {
      title?: string
      transport_mode?: TransportMode
      car_capacity?: number | null
      avoid_highways?: boolean
      avoid_tolls?: boolean
    },
  ): Promise<TripDetail> {
    const { data } = await api.patch<unknown>(`/trips/${id}`, payload)
    return unwrapData<TripDetail>(data)
  },

  async complete(id: number): Promise<TripDetail | { message?: string }> {
    const { data } = await api.post<unknown>(`/trips/${id}/complete`)
    return unwrapData<TripDetail | { message?: string }>(data)
  },

  async remove(id: number): Promise<void> {
    await api.delete(`/trips/${id}`)
  },

  async createFromRecording(payload: CreateTripFromRecordingPayload): Promise<TripDetail> {
    const { data } = await api.post<unknown>('/trips/from-recording', payload)
    return unwrapData<TripDetail>(data)
  },

  async exportGpx(id: number): Promise<string> {
    const { data } = await api.get<string>(`/trips/${id}/export/gpx`, {
      responseType: 'text',
      headers: { Accept: 'application/gpx+xml, application/xml, text/xml' },
    })
    return data
  },

  async reorderStops(id: number, stopIds: number[]): Promise<TripDetail> {
    const { data } = await api.put<unknown>(`/trips/${id}/stops/reorder`, {
      stop_ids: stopIds,
    })
    return unwrapData<TripDetail>(data)
  },

  async deleteStop(id: number, stopId: number): Promise<TripDetail> {
    const { data } = await api.delete<unknown>(`/trips/${id}/stops/${stopId}`)
    return unwrapData<TripDetail>(data)
  },

  async regenerateStop(id: number, stopId: number): Promise<TripDetail> {
    const { data } = await api.post<unknown>(`/trips/${id}/stops/${stopId}/regenerate`, {}, {
      timeout: 120000,
    })
    return unwrapData<TripDetail>(data)
  },

  async getNavigationBundle(id: number): Promise<NavigationBundle> {
    const { data } = await api.get<unknown>(`/trips/${id}/navigation-bundle`)
    return unwrapData<NavigationBundle>(data)
  },

  async downloadTiles(id: number): Promise<ArrayBuffer> {
    const { data } = await api.get<ArrayBuffer>(`/trips/${id}/tiles`, {
      responseType: 'arraybuffer',
      timeout: 120000,
    })
    return data
  },

  async reroute(
    id: number,
    latitude: number,
    longitude: number,
    remainingStopIds?: number[],
  ): Promise<Partial<NavigationBundle>> {
    const body: { latitude: number; longitude: number; remaining_stop_ids?: number[] } = {
      latitude,
      longitude,
    }
    if (remainingStopIds !== undefined) {
      body.remaining_stop_ids = remainingStopIds
    }
    const { data } = await api.post<unknown>(`/trips/${id}/reroute`, body)
    return unwrapData<Partial<NavigationBundle>>(data)
  },

  async pastRecap(): Promise<PastRecapResponse> {
    const { data } = await api.get<unknown>('/trips/past-recap')
    const raw = unwrapData<unknown>(data)
    if (Array.isArray(raw)) {
      const trips = raw as TripSummary[]
      return {
        trips,
        total_count: trips.length,
        total_distance_meters: trips.reduce((sum, t) => sum + (t.total_distance_meters || 0), 0),
        total_duration_seconds: trips.reduce((sum, t) => sum + (t.total_duration_seconds || 0), 0),
      }
    }
    const obj = raw as Partial<PastRecapResponse>
    const trips = Array.isArray(obj.trips) ? obj.trips : []
    return {
      trips,
      total_count: obj.total_count ?? trips.length,
      total_distance_meters:
        obj.total_distance_meters ??
        trips.reduce((sum, t) => sum + (t.total_distance_meters || 0), 0),
      total_duration_seconds:
        obj.total_duration_seconds ??
        trips.reduce((sum, t) => sum + (t.total_duration_seconds || 0), 0),
    }
  },
}
