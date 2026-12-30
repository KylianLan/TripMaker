<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Check, Compass, History, Mail, WifiOff, X } from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import TripCard from '@/components/trip/TripCard.vue'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { useOfflineStore } from '@/stores/offline'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import type { TripSummary } from '@/types'
import { extractApiError } from '@/utils/errors'
import { formatDistance, formatDuration, formatTransportMode } from '@/utils/format'

const tripsStore = useTripsStore()
const offlineStore = useOfflineStore()
const settings = useSettingsStore()
const { listOfflineTrips } = useOfflineSync()

const offlineTrips = ref<TripSummary[]>([])
const busyInviteId = ref<number | null>(null)

const displayedTrips = computed(() =>
  tripsStore.isOfflineMode ? offlineTrips.value : tripsStore.trips,
)

async function load(): Promise<void> {
  offlineTrips.value = await listOfflineTrips()
  try {
    await tripsStore.fetchTrips()
  } catch {
    // Offline fallback already loaded
  }
}

async function acceptInvite(tripId: number): Promise<void> {
  busyInviteId.value = tripId
  try {
    await tripsStore.acceptInvitation(tripId)
    settings.notify('Invitation acceptée.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible d’accepter l’invitation.').message, 'danger')
  } finally {
    busyInviteId.value = null
  }
}

async function declineInvite(tripId: number): Promise<void> {
  busyInviteId.value = tripId
  try {
    await tripsStore.declineInvitation(tripId)
    settings.notify('Invitation refusée.', 'info')
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible de refuser l’invitation.').message, 'danger')
  } finally {
    busyInviteId.value = null
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="trips-page">
    <div v-if="tripsStore.isOfflineMode" class="banner banner-warning">
      <WifiOff :size="16" :stroke-width="1.5" />
      <span>Mode hors-ligne actif. Affichage des voyages enregistrés sur cet appareil.</span>
    </div>

    <div v-if="tripsStore.error" class="banner banner-danger">
      <span>{{ tripsStore.error }}</span>
    </div>

    <!-- Pending traveler invitations -->
    <section v-if="tripsStore.pendingInvitations.length > 0 && !tripsStore.isOfflineMode" class="section">
      <div class="section-head">
        <h2>Invitations reçues</h2>
        <span class="chip chip-accent tabular">{{ tripsStore.pendingInvitations.length }}</span>
      </div>
      <div class="invites-grid">
        <article
          v-for="inv in tripsStore.pendingInvitations"
          :key="inv.trip_id"
          class="invite-card card"
        >
          <div class="invite-top">
            <Mail :size="15" :stroke-width="1.5" class="invite-icon" />
            <span class="invite-meta">
              {{ inv.invited_by_name }} vous invite en tant que
              {{ inv.role === 'traveler' ? 'voyageur' : 'lecteur' }}
            </span>
          </div>
          <h3 class="invite-title">{{ inv.trip_title }}</h3>
          <p class="invite-stats tabular">
            {{ formatTransportMode(inv.transport_mode) }}
            · {{ formatDistance(inv.total_distance_meters) }}
            · {{ formatDuration(inv.total_duration_seconds) }}
          </p>
          <div class="invite-actions">
            <AppButton
              variant="primary"
              size="sm"
              :loading="busyInviteId === inv.trip_id"
              @click="acceptInvite(inv.trip_id)"
            >
              <Check :size="14" :stroke-width="1.5" />
              Accepter
            </AppButton>
            <AppButton
              variant="secondary"
              size="sm"
              :disabled="busyInviteId === inv.trip_id"
              @click="declineInvite(inv.trip_id)"
            >
              <X :size="14" :stroke-width="1.5" />
              Refuser
            </AppButton>
          </div>
        </article>
      </div>
    </section>

    <!-- Active trips -->
    <section class="section">
      <div class="section-head">
        <h2>Itinéraires actifs</h2>
        <RouterLink to="/recap" class="recap-link">
          <History :size="15" :stroke-width="1.5" />
          Souvenirs passés
        </RouterLink>
      </div>

      <LoadingSpinner v-if="tripsStore.loading && displayedTrips.length === 0" />

      <EmptyState
        v-else-if="displayedTrips.length === 0"
        title="Aucun voyage en cours"
        :description="
          tripsStore.isOfflineMode
            ? 'Téléchargez un voyage en ligne pour y accéder sans réseau.'
            : 'Créez un mini roadtrip adapté à votre voiture, moto ou vélo.'
        "
      >
        <template #icon>
          <Compass :size="20" :stroke-width="1.5" />
        </template>
        <template v-if="!tripsStore.isOfflineMode" #action>
          <RouterLink to="/generate" class="btn-link">
            <AppButton variant="primary">Générer un voyage</AppButton>
          </RouterLink>
        </template>
      </EmptyState>

      <div v-else class="trips-grid">
        <TripCard
          v-for="trip in displayedTrips"
          :key="trip.id"
          :trip="trip"
          :offline="offlineStore.isCached(trip.id)"
        />
      </div>
    </section>
  </div>
</template>

<style scoped>
.trips-page {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.recap-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
}

@media (hover: hover) and (pointer: fine) {
  .recap-link:hover {
    color: var(--accent);
    text-decoration: none;
  }
}

.invites-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}

@media (min-width: 720px) {
  .invites-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

.invite-card {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.invite-top {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-secondary);
}

.invite-icon {
  color: var(--accent);
  flex-shrink: 0;
}

.invite-title {
  font-size: 15px;
  font-weight: 600;
}

.invite-stats {
  font-size: 13px;
  color: var(--text-muted);
}

.invite-actions {
  display: flex;
  gap: 8px;
  margin-top: 4px;
}

.trips-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}

@media (min-width: 640px) {
  .trips-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (min-width: 1080px) {
  .trips-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}

.btn-link {
  text-decoration: none;
}
</style>
