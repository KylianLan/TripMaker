import { defineStore } from 'pinia'
import { ref } from 'vue'
import { friendsApi } from '@/api/friends'
import type { FriendEntry } from '@/types'

export const useFriendsStore = defineStore('friends', () => {
  const accepted = ref<FriendEntry[]>([])
  const incoming = ref<FriendEntry[]>([])
  const outgoing = ref<FriendEntry[]>([])
  const loading = ref(false)

  async function fetchFriends(): Promise<void> {
    loading.value = true
    try {
      const data = await friendsApi.list()
      accepted.value = data.accepted
      incoming.value = data.incoming
      outgoing.value = data.outgoing
    } finally {
      loading.value = false
    }
  }

  async function sendRequest(email: string): Promise<void> {
    await friendsApi.sendRequest(email)
    await fetchFriends()
  }

  async function acceptRequest(requestId: number): Promise<void> {
    await friendsApi.acceptRequest(requestId)
    await fetchFriends()
  }

  async function declineRequest(requestId: number): Promise<void> {
    await friendsApi.declineRequest(requestId)
    await fetchFriends()
  }

  async function removeFriend(userId: number): Promise<void> {
    await friendsApi.removeFriend(userId)
    accepted.value = accepted.value.filter((f) => f.user.id !== userId)
  }

  return {
    accepted,
    incoming,
    outgoing,
    loading,
    fetchFriends,
    sendRequest,
    acceptRequest,
    declineRequest,
    removeFriend,
  }
})
