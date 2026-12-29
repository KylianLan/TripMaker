<script setup lang="ts">
import { onMounted } from 'vue'
import { History, Info } from 'lucide-vue-next'
import EmptyState from '@/components/common/EmptyState.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import TripCard from '@/components/trip/TripCard.vue'
import { useTripsStore } from '@/stores/trips'
import { formatDistance, formatDuration } from '@/utils/format'

const tripsStore = useTripsStore()

onMounted(() => {
  void tripsStore.fetchPastRecap().catch(() => {})
})
</script>

<template>
  <div class="recap-page">
    <div class="banner banner-info">
      <Info :size="16" :stroke-width="1.5" />
      <span>
        Pour préserver le souvenir, les voyages terminés n’apparaissent dans ce récapitulatif qu’un mois après leur fin effective.
      </span>
    </div>

    <LoadingSpinner v-if="tripsStore.loading && !tripsStore.pastRecap" />

    <template v-else-if="tripsStore.pastRecap">
      <div class="stats-grid">
        <div class="stat-card card">
          <span class="stat-value tabular">{{ tripsStore.pastRecap.total_count }}</span>
          <span class="stat-label">Voyages passés</span>
        </div>
        <div class="stat-card card">
          <span class="stat-value tabular">{{ formatDistance(tripsStore.pastRecap.total_distance_meters) }}</span>
          <span class="stat-label">Distance parcourue</span>
        </div>
        <div class="stat-card card">
          <span class="stat-value tabular">{{ formatDuration(tripsStore.pastRecap.total_duration_seconds) }}</span>
          <span class="stat-label">Temps sur la route</span>
        </div>
      </div>

      <EmptyState
        v-if="tripsStore.pastRecap.trips.length === 0"
        title="Aucun voyage à afficher pour le moment"
        description="Vos itinéraires terminés depuis plus d’un mois seront regroupés ici."
      >
        <template #icon>
          <History :size="20" :stroke-width="1.5" />
        </template>
      </EmptyState>

      <div v-else class="recap-grid">
        <TripCard
          v-for="trip in tripsStore.pastRecap.trips"
          :key="trip.id"
          :trip="trip"
          :show-completed-date="true"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.recap-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

@media (max-width: 560px) {
  .stats-grid {
    grid-template-columns: 1fr;
  }
}

.stat-card {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-value {
  font-size: 24px;
  font-weight: 600;
  line-height: 1.1;
  color: var(--text);
}

.stat-label {
  font-size: 12px;
  color: var(--text-muted);
}

.recap-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}

@media (min-width: 640px) {
  .recap-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (min-width: 1080px) {
  .recap-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}
</style>
