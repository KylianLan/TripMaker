<script setup lang="ts">
import { Bike, Car, ChevronRight, Clock, Download, Route } from 'lucide-vue-next'
import type { TripSummary } from '@/types'
import { formatDate, formatDistance, formatDuration, formatTransportMode, formatTripStatus, formatTripTheme } from '@/utils/format'

withDefaults(
  defineProps<{
    trip: TripSummary
    offline?: boolean
    showCompletedDate?: boolean
  }>(),
  {
    offline: false,
    showCompletedDate: false,
  },
)
</script>

<template>
  <RouterLink :to="`/trips/${trip.id}`" class="trip-card card">
    <div v-if="trip.cover_image_url" class="trip-cover">
      <img :src="trip.cover_image_url" :alt="trip.title" loading="lazy" />
    </div>
    <div class="trip-body">
      <div class="trip-top">
        <span class="chip chip-accent">
          <Car v-if="trip.transport_mode === 'car'" :size="14" :stroke-width="1.5" />
          <Bike v-else-if="trip.transport_mode === 'bike'" :size="14" :stroke-width="1.5" />
          <svg
            v-else
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <circle cx="5.5" cy="16.5" r="3" />
            <circle cx="18.5" cy="16.5" r="3" />
            <path d="M8.5 16.5h4.5l2.5-5.5h-4L9 13.5" />
            <path d="M13 8h3l2.5 5.5" />
          </svg>
          {{ formatTransportMode(trip.transport_mode) }}
        </span>
        <span v-if="trip.source === 'live_recorded'" class="chip">
          Enregistré
        </span>
        <span v-if="offline" class="chip chip-success">
          <Download :size="14" :stroke-width="1.5" />
          Hors-ligne
        </span>
        <span v-else-if="trip.status === 'in_progress'" class="chip chip-warning">
          {{ formatTripStatus(trip.status) }}
        </span>
        <span v-else-if="showCompletedDate && trip.completed_at" class="trip-date mono">
          {{ formatDate(trip.completed_at) }}
        </span>
      </div>

      <div class="trip-titles">
        <h3 class="trip-title">{{ trip.title }}</h3>
        <p class="trip-route">
          {{ trip.start_label }}
          <template v-if="trip.end_label && trip.end_label !== trip.start_label">
            → {{ trip.end_label }}
          </template>
          <template v-else>
            · Boucle
          </template>
        </p>
        <p v-if="trip.themes && trip.themes.length > 0" class="trip-themes">
          {{
            trip.themes.slice(0, 3).map(formatTripTheme).join(' · ')
          }}<template v-if="trip.themes.length > 3">
            · +{{ trip.themes.length - 3 }}
          </template>
        </p>
      </div>

      <div class="trip-meta">
        <span class="meta-item mono">
          <Route :size="16" :stroke-width="1.5" />
          {{ formatDistance(trip.total_distance_meters) }}
        </span>
        <span class="meta-item mono">
          <Clock :size="16" :stroke-width="1.5" />
          {{ formatDuration(trip.total_duration_seconds) }}
        </span>
        <ChevronRight :size="16" :stroke-width="1.5" class="trip-chevron" />
      </div>
    </div>
  </RouterLink>
</template>

<style scoped>
.trip-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  text-decoration: none;
  color: inherit;
  transition:
    border-color var(--t-fast) var(--ease),
    transform var(--t-fast) var(--ease);
}

@media (hover: hover) and (pointer: fine) {
  .trip-card:hover {
    border-color: var(--border-strong);
    text-decoration: none;
  }
}

.trip-card:active {
  transform: scale(0.99);
}

.trip-cover {
  height: 136px;
  background: var(--surface-raised);
  overflow: hidden;
}

.trip-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.trip-body {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  flex: 1;
}

.trip-top {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.trip-date {
  margin-left: auto;
  font-size: 12px;
  color: var(--text-muted);
}

.trip-titles {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.trip-title {
  font-size: 15px;
  font-weight: 500;
  color: var(--text);
  line-height: 1.3;
}

.trip-route {
  font-size: 13px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.trip-themes {
  font-size: 12px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.trip-meta {
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--border);
  display: flex;
  align-items: center;
  gap: 16px;
  font-size: 13px;
  color: var(--text-secondary);
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.trip-chevron {
  margin-left: auto;
  color: var(--text-muted);
}
</style>
