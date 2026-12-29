<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertCircle, Eye, UserMinus, UserPlus, Users } from 'lucide-vue-next'
import AppModal from '@/components/common/AppModal.vue'
import AppButton from '@/components/common/AppButton.vue'
import { invitationsApi } from '@/api/invitations'
import { useFriendsStore } from '@/stores/friends'
import { useSettingsStore } from '@/stores/settings'
import type { TripDetail } from '@/types'
import { extractApiError } from '@/utils/errors'
import { formatMaxPassengers, formatMemberRole } from '@/utils/format'

const props = defineProps<{
  open: boolean
  trip: TripDetail
}>()

const emit = defineEmits<{
  close: []
  updated: []
}>()

const friendsStore = useFriendsStore()
const settings = useSettingsStore()

const busyKey = ref<string | null>(null)
const capacityError = ref<string | null>(null)

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      capacityError.value = null
      void friendsStore.fetchFriends().catch(() => {})
    }
  },
)

const activeMembers = computed(() =>
  (props.trip.members ?? []).filter(
    (m) => m.status === 'accepted' || m.status === 'pending',
  ),
)

const activeTravelersCount = computed(
  () =>
    1 +
    activeMembers.value.filter((m) => m.role === 'traveler').length,
)

const seatsRemaining = computed(() => {
  if (props.trip.max_passengers == null) return null
  return Math.max(0, props.trip.max_passengers - activeTravelersCount.value)
})

const memberIds = computed(() => new Set(activeMembers.value.map((m) => m.user_id)))

const availableFriends = computed(() =>
  friendsStore.accepted.filter((f) => !memberIds.value.has(f.user.id)),
)

async function shareViewer(friendId: number): Promise<void> {
  busyKey.value = `view-${friendId}`
  capacityError.value = null
  try {
    await invitationsApi.shareViewer(props.trip.id, friendId)
    settings.notify('Itinéraire partagé en lecture.', 'success')
    emit('updated')
  } catch (err) {
    settings.notify(extractApiError(err, 'Partage impossible.').message, 'danger')
  } finally {
    busyKey.value = null
  }
}

async function inviteTraveler(friendId: number): Promise<void> {
  busyKey.value = `inv-${friendId}`
  capacityError.value = null
  try {
    await invitationsApi.inviteTraveler(props.trip.id, friendId)
    settings.notify('Invitation envoyée.', 'success')
    emit('updated')
  } catch (err) {
    const info = extractApiError(err, 'Invitation impossible.')
    if (info.status === 409) {
      capacityError.value = info.message
    } else {
      settings.notify(info.message, 'danger')
    }
  } finally {
    busyKey.value = null
  }
}

async function revoke(userId: number): Promise<void> {
  busyKey.value = `rev-${userId}`
  try {
    await invitationsApi.revokeMember(props.trip.id, userId)
    settings.notify('Accès retiré.', 'info')
    emit('updated')
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible de retirer ce membre.').message, 'danger')
  } finally {
    busyKey.value = null
  }
}
</script>

<template>
  <AppModal :open="open" title="Partager ou inviter" @close="emit('close')">
    <div class="capacity-box">
      <div class="capacity-left">
        <Users :size="16" :stroke-width="1.5" />
        <span class="tabular">
          {{ activeTravelersCount }} voyageur{{ activeTravelersCount > 1 ? 's' : '' }}
          · {{ formatMaxPassengers(trip.transport_mode, trip.max_passengers) }}
        </span>
      </div>
      <span v-if="seatsRemaining !== null" class="chip" :class="seatsRemaining === 0 ? 'chip-warning' : 'chip-accent'">
        <template v-if="seatsRemaining === 0">Complet</template>
        <template v-else>{{ seatsRemaining }} place{{ seatsRemaining > 1 ? 's' : '' }} libre{{ seatsRemaining > 1 ? 's' : '' }}</template>
      </span>
      <span v-else class="chip chip-accent">Places illimitées</span>
    </div>

    <div v-if="capacityError" class="banner banner-warning">
      <AlertCircle :size="16" :stroke-width="1.5" />
      <span>{{ capacityError }}</span>
    </div>

    <section class="section">
      <h4 class="section-title">Inviter un ami</h4>
      <p v-if="friendsStore.accepted.length === 0" class="muted-note">
        Ajoutez des amis dans l’onglet Amis pour partager ce voyage.
      </p>
      <p v-else-if="availableFriends.length === 0" class="muted-note">
        Tous vos amis ont déjà accès à ce voyage.
      </p>
      <div v-else class="list">
        <div v-for="entry in availableFriends" :key="entry.user.id" class="row">
          <div class="row-info">
            <span class="row-name">{{ entry.user.name }}</span>
            <span class="row-meta">{{ entry.user.email }}</span>
          </div>
          <div class="row-actions">
            <AppButton
              variant="secondary"
              size="sm"
              :loading="busyKey === `view-${entry.user.id}`"
              @click="shareViewer(entry.user.id)"
            >
              <Eye :size="14" :stroke-width="1.5" />
              Partager
            </AppButton>
            <AppButton
              variant="primary"
              size="sm"
              :disabled="seatsRemaining === 0"
              :loading="busyKey === `inv-${entry.user.id}`"
              @click="inviteTraveler(entry.user.id)"
            >
              <UserPlus :size="14" :stroke-width="1.5" />
              Inviter
            </AppButton>
          </div>
        </div>
      </div>
    </section>

    <hr v-if="activeMembers.length > 0" class="divider" />

    <section v-if="activeMembers.length > 0" class="section">
      <h4 class="section-title">Participants et lecteurs</h4>
      <div class="list">
        <div v-for="m in activeMembers" :key="m.user_id" class="row">
          <div class="row-info">
            <span class="row-name">{{ m.name }}</span>
            <span class="row-meta">
              {{ formatMemberRole(m.role) }}
              <template v-if="m.status === 'pending'"> · En attente</template>
            </span>
          </div>
          <AppButton
            variant="danger"
            size="sm"
            :loading="busyKey === `rev-${m.user_id}`"
            @click="revoke(m.user_id)"
          >
            <UserMinus :size="14" :stroke-width="1.5" />
            Retirer
          </AppButton>
        </div>
      </div>
    </section>
  </AppModal>
</template>

<style scoped>
.capacity-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
  font-size: 13px;
  flex-wrap: wrap;
}

.capacity-left {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--text-secondary);
}

.section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.section-title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
}

.muted-note {
  font-size: 13px;
  color: var(--text-muted);
}

.list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
  flex-wrap: wrap;
}

.row-info {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.row-name {
  font-size: 14px;
  font-weight: 500;
}

.row-meta {
  font-size: 12px;
  color: var(--text-muted);
}

.row-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}
</style>
