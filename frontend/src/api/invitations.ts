import { api } from './client'
import type { PendingTripInvitation } from '@/types'

function unwrapList<T>(raw: unknown): T[] {
  if (Array.isArray(raw)) return raw as T[]
  if (raw && typeof raw === 'object' && 'data' in raw) {
    const d = (raw as { data: unknown }).data
    if (Array.isArray(d)) return d as T[]
  }
  return []
}

export const invitationsApi = {
  async listPending(): Promise<PendingTripInvitation[]> {
    try {
      const { data } = await api.get<unknown>('/invitations')
      return unwrapList<PendingTripInvitation>(data)
    } catch {
      return []
    }
  },

  async shareViewer(tripId: number, friendUserId: number): Promise<void> {
    await api.post(`/trips/${tripId}/share`, { friend_user_id: friendUserId })
  },

  async inviteTraveler(tripId: number, friendUserId: number): Promise<void> {
    await api.post(`/trips/${tripId}/invitations`, { friend_user_id: friendUserId })
  },

  async accept(tripId: number): Promise<void> {
    await api.post(`/trips/${tripId}/invitations/accept`)
  },

  async decline(tripId: number): Promise<void> {
    await api.post(`/trips/${tripId}/invitations/decline`)
  },

  async revokeMember(tripId: number, userId: number): Promise<void> {
    await api.delete(`/trips/${tripId}/members/${userId}`)
  },
}
