import { api } from './client'
import type { FriendEntry, FriendsOverview } from '@/types'

function normalizeFriends(raw: unknown): FriendsOverview {
  const data =
    raw && typeof raw === 'object' && 'data' in raw
      ? (raw as { data: Record<string, unknown> }).data
      : (raw as Record<string, unknown>)

  if (Array.isArray(data)) {
    const list = data as FriendEntry[]
    return {
      accepted: list.filter((f) => f.status === 'accepted'),
      incoming: list.filter((f) => f.status === 'pending' && f.direction === 'incoming'),
      outgoing: list.filter((f) => f.status === 'pending' && f.direction === 'outgoing'),
    }
  }

  return {
    accepted: Array.isArray(data?.accepted) ? (data.accepted as FriendEntry[]) : [],
    incoming: Array.isArray(data?.incoming)
      ? (data.incoming as FriendEntry[])
      : Array.isArray(data?.pending_received)
        ? (data.pending_received as FriendEntry[])
        : [],
    outgoing: Array.isArray(data?.outgoing)
      ? (data.outgoing as FriendEntry[])
      : Array.isArray(data?.pending_sent)
        ? (data.pending_sent as FriendEntry[])
        : [],
  }
}

export const friendsApi = {
  async list(): Promise<FriendsOverview> {
    const { data } = await api.get<unknown>('/friends')
    return normalizeFriends(data)
  },

  async sendRequest(email: string): Promise<void> {
    await api.post('/friends/requests', { email })
  },

  async acceptRequest(requestId: number): Promise<void> {
    await api.post(`/friends/requests/${requestId}/accept`)
  },

  async declineRequest(requestId: number): Promise<void> {
    await api.post(`/friends/requests/${requestId}/decline`)
  },

  async removeFriend(userId: number): Promise<void> {
    await api.delete(`/friends/${userId}`)
  },
}
