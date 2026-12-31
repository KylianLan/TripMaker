<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Check, UserMinus, UserPlus, Users, X } from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import { friendRequestSchema } from '@/schemas/social'
import { useFriendsStore } from '@/stores/friends'
import { useSettingsStore } from '@/stores/settings'
import { extractApiError } from '@/utils/errors'

const friendsStore = useFriendsStore()
const settings = useSettingsStore()

const emailInput = ref('')
const sending = ref(false)
const busyId = ref<number | null>(null)
const formError = ref<string | null>(null)

async function handleSendRequest(): Promise<void> {
  formError.value = null
  const parsed = friendRequestSchema.safeParse({ email: emailInput.value })
  if (!parsed.success) {
    formError.value = parsed.error.issues[0]?.message ?? 'Adresse e-mail invalide'
    return
  }

  sending.value = true
  try {
    await friendsStore.sendRequest(parsed.data.email)
    emailInput.value = ''
    settings.notify('Demande d’ami envoyée', 'success')
  } catch (err) {
    formError.value = extractApiError(err, 'Impossible d’envoyer la demande').message
  } finally {
    sending.value = false
  }
}

async function accept(id: number): Promise<void> {
  busyId.value = id
  try {
    await friendsStore.acceptRequest(id)
    settings.notify('Demande acceptée', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Action impossible').message, 'danger')
  } finally {
    busyId.value = null
  }
}

async function decline(id: number): Promise<void> {
  busyId.value = id
  try {
    await friendsStore.declineRequest(id)
    settings.notify('Demande refusée', 'info')
  } catch (err) {
    settings.notify(extractApiError(err, 'Action impossible').message, 'danger')
  } finally {
    busyId.value = null
  }
}

async function remove(userId: number): Promise<void> {
  busyId.value = userId
  try {
    await friendsStore.removeFriend(userId)
    settings.notify('Ami retiré de votre liste', 'info')
  } catch (err) {
    settings.notify(extractApiError(err, 'Suppression impossible').message, 'danger')
  } finally {
    busyId.value = null
  }
}

onMounted(() => {
  void friendsStore.fetchFriends().catch(() => {})
})
</script>

<template>
  <div class="friends-page">
    <!-- Add friend form -->
    <section class="card panel">
      <h2>Ajouter un ami</h2>
      <form class="add-form" novalidate @submit.prevent="handleSendRequest">
        <input
          v-model="emailInput"
          type="email"
          class="input"
          :class="{ 'has-error': formError }"
          placeholder="ami@exemple.fr"
          autocomplete="email"
        />
        <AppButton type="submit" variant="primary" :loading="sending">
          <UserPlus :size="16" :stroke-width="1.5" />
          Inviter
        </AppButton>
      </form>
      <span v-if="formError" class="field-error">{{ formError }}</span>
    </section>

    <LoadingSpinner v-if="friendsStore.loading && friendsStore.accepted.length === 0 && friendsStore.incoming.length === 0" />

    <template v-else>
      <!-- Incoming requests -->
      <section v-if="friendsStore.incoming.length > 0" class="card panel">
        <div class="panel-head">
          <h2>Demandes reçues</h2>
          <span class="section-count mono">{{ friendsStore.incoming.length }}</span>
        </div>
        <ul class="list">
          <li v-for="entry in friendsStore.incoming" :key="entry.id" class="row">
            <div class="row-info">
              <span class="row-name">{{ entry.user.name }}</span>
              <span class="row-meta">{{ entry.user.email }}</span>
            </div>
            <div class="row-actions">
              <AppButton variant="primary" size="sm" :loading="busyId === entry.id" @click="accept(entry.id)">
                <Check :size="16" :stroke-width="1.5" />
                Accepter
              </AppButton>
              <AppButton variant="secondary" size="sm" :disabled="busyId === entry.id" @click="decline(entry.id)">
                <X :size="16" :stroke-width="1.5" />
                Refuser
              </AppButton>
            </div>
          </li>
        </ul>
      </section>

      <!-- Outgoing pending -->
      <section v-if="friendsStore.outgoing.length > 0" class="card panel">
        <h2>Demandes envoyées</h2>
        <ul class="list">
          <li v-for="entry in friendsStore.outgoing" :key="entry.id" class="row">
            <div class="row-info">
              <span class="row-name">{{ entry.user.name }}</span>
              <span class="row-meta">{{ entry.user.email }}</span>
            </div>
            <span class="chip">En attente</span>
          </li>
        </ul>
      </section>

      <!-- Accepted friends -->
      <section class="panel-bare">
        <h2>Mes amis</h2>
        <EmptyState
          v-if="friendsStore.accepted.length === 0"
          title="Aucun ami pour le moment"
          description="Ajoutez vos compagnons de route par e-mail pour partager ou planifier des voyages ensemble"
        >
          <template #icon>
            <Users :size="18" :stroke-width="1.5" />
          </template>
        </EmptyState>
        <ul v-else class="list card list-card">
          <li v-for="entry in friendsStore.accepted" :key="entry.user.id" class="row">
            <div class="row-info">
              <span class="row-name">{{ entry.user.name }}</span>
              <span class="row-meta">{{ entry.user.email }}</span>
            </div>
            <AppButton
              variant="ghost"
              size="sm"
              :loading="busyId === entry.user.id"
              @click="remove(entry.user.id)"
            >
              <UserMinus :size="16" :stroke-width="1.5" />
              Retirer
            </AppButton>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.friends-page {
  max-width: 760px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.panel {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.panel-bare {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.section-count {
  font-size: 13px;
  color: var(--text-muted);
}

.add-form {
  display: flex;
  gap: 8px;
}

@media (max-width: 480px) {
  .add-form {
    flex-direction: column;
  }
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.list-card {
  padding: 12px;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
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
  gap: 8px;
}
</style>
