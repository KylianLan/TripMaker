import { api } from './client'
import type {
  LiveReport,
  LiveReportCreatePayload,
  LiveRoutePayload,
  LiveRouteResult,
} from '@/types'

function unwrapData<T>(payload: unknown): T {
  if (payload && typeof payload === 'object' && 'data' in payload) {
    return (payload as { data: T }).data
  }
  return payload as T
}

export const liveApi = {
  async computeRoute(payload: LiveRoutePayload): Promise<LiveRouteResult> {
    const { data } = await api.post<unknown>('/live/route', payload)
    return unwrapData<LiveRouteResult>(data)
  },

  async listReports(bbox?: [number, number, number, number] | null): Promise<LiveReport[]> {
    const params = bbox
      ? {
          min_lng: bbox[0],
          min_lat: bbox[1],
          max_lng: bbox[2],
          max_lat: bbox[3],
        }
      : undefined
    const { data } = await api.get<unknown>('/live/reports', { params })
    const unwrapped = unwrapData<LiveReport[]>(data)
    return Array.isArray(unwrapped) ? unwrapped : []
  },

  async createReport(payload: LiveReportCreatePayload): Promise<LiveReport> {
    const { data } = await api.post<unknown>('/live/reports', payload)
    return unwrapData<LiveReport>(data)
  },

  async deleteReport(id: number): Promise<void> {
    await api.delete(`/live/reports/${id}`)
  },
}
