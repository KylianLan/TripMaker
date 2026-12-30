<script setup lang="ts">
import {
  ArrowDown,
  ArrowUp,
  Clock,
  ExternalLink,
  Loader2,
  RefreshCw,
  Trash2,
} from 'lucide-vue-next'
import type { TripStop } from '@/types'
import { formatDistance, formatDuration, formatStopCategory } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    stops: TripStop[]
    editable?: boolean
    busyStopId?: number | null
    reordering?: boolean
  }>(),
  {
    editable: false,
    busyStopId: null,
    reordering: false,
  },
)

const emit = defineEmits<{
  moveUp: [index: number]
  moveDown: [index: number]
  regenerate: [stop: TripStop]
  remove: [stop: TripStop]
  focus: [stop: TripStop]
}>()

function isBusy(stopId: number): boolean {
  return props.busyStopId === stopId || props.reordering
}
</script>

<template>
  <ol class="roadbook">
    <li
      v-for="(stop, idx) in stops"
      :key="stop.id"
      class="roadbook-item"
    >
      <!-- Signature continuous vertical route line connecting numbered nodes -->
      <div class="rail-col" aria-hidden="true">
        <span class="rail-line rail-line-top" :class="{ hidden: idx === 0 }" />
        <button
          type="button"
          class="stop-node tabular"
          :aria-label="`Voir l'étape ${stop.position} sur la carte`"
          @click="emit('focus', stop)"
        >
          {{ stop.position }}
        </button>
        <span
          class="rail-line rail-line-bottom"
          :class="{ hidden: idx === stops.length - 1 }"
        />
      </div>

      <article class="stop-card card">
        <div v-if="stop.image_url" class="stop-media">
          <img :src="stop.image_url" :alt="stop.name" loading="lazy" />
        </div>

        <div class="stop-content">
          <div class="stop-header">
            <div class="stop-title-group">
              <span class="stop-cat">{{ formatStopCategory(stop.category) }}</span>
              <h3 class="stop-name">{{ stop.name }}</h3>
            </div>
            <div v-if="stop.suggested_duration_minutes" class="stop-duration tabular">
              <Clock :size="13" :stroke-width="1.5" />
              {{ stop.suggested_duration_minutes }} min
            </div>
          </div>

          <div
            v-if="(stop.distance_from_prev_meters ?? 0) > 0 || (stop.duration_from_prev_seconds ?? 0) > 0"
            class="leg-meta tabular"
          >
            Depuis l’étape précédente :
            {{ formatDistance(stop.distance_from_prev_meters) }}
            · {{ formatDuration(stop.duration_from_prev_seconds) }}
          </div>

          <p v-if="stop.ai_story" class="stop-story">
            {{ stop.ai_story }}
          </p>

          <div class="stop-footer">
            <a
              v-if="stop.wikipedia_url"
              :href="stop.wikipedia_url"
              target="_blank"
              rel="noopener noreferrer"
              class="wiki-link"
            >
              Wikipedia
              <ExternalLink :size="13" :stroke-width="1.5" />
            </a>
            <span v-else />

            <div v-if="editable" class="stop-actions">
              <button
                type="button"
                class="icon-btn"
                title="Monter"
                aria-label="Monter l'étape"
                :disabled="idx === 0 || isBusy(stop.id)"
                @click="emit('moveUp', idx)"
              >
                <ArrowUp :size="15" :stroke-width="1.5" />
              </button>
              <button
                type="button"
                class="icon-btn"
                title="Descendre"
                aria-label="Descendre l'étape"
                :disabled="idx === stops.length - 1 || isBusy(stop.id)"
                @click="emit('moveDown', idx)"
              >
                <ArrowDown :size="15" :stroke-width="1.5" />
              </button>
              <button
                type="button"
                class="icon-btn"
                title="Remplacer cette étape"
                aria-label="Remplacer cette étape"
                :disabled="isBusy(stop.id)"
                @click="emit('regenerate', stop)"
              >
                <Loader2 v-if="busyStopId === stop.id" :size="15" :stroke-width="1.5" class="spin" />
                <RefreshCw v-else :size="15" :stroke-width="1.5" />
              </button>
              <button
                type="button"
                class="icon-btn icon-btn-danger"
                title="Supprimer cette étape"
                aria-label="Supprimer cette étape"
                :disabled="isBusy(stop.id)"
                @click="emit('remove', stop)"
              >
                <Trash2 :size="15" :stroke-width="1.5" />
              </button>
            </div>
          </div>
        </div>
      </article>
    </li>
  </ol>
</template>

<style scoped>
.roadbook {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.roadbook-item {
  display: grid;
  grid-template-columns: 36px 1fr;
  gap: 12px;
}

.rail-col {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.rail-line {
  width: 2px;
  background: var(--border-strong);
  flex: 1;
}

.rail-line-top {
  flex: 0 0 18px;
}

.rail-line-bottom {
  min-height: 16px;
}

.rail-line.hidden {
  background: transparent;
}

.stop-node {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: 2px solid var(--surface);
  background: var(--accent);
  color: var(--accent-text);
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 0 0 1px var(--accent);
  padding: 0;
}

@media (hover: hover) and (pointer: fine) {
  .stop-node:hover {
    background: var(--accent-hover);
  }
}

.stop-card {
  margin-bottom: 14px;
  overflow: hidden;
}

.stop-media {
  height: 152px;
  background: var(--surface-raised);
  overflow: hidden;
}

.stop-media img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.stop-content {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.stop-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.stop-title-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.stop-cat {
  font-size: 12px;
  font-weight: 500;
  color: var(--accent);
}

.stop-name {
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
}

.stop-duration {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--text-muted);
  white-space: nowrap;
  padding-top: 2px;
}

.leg-meta {
  font-size: 12px;
  color: var(--text-muted);
}

.stop-story {
  font-size: 13.5px;
  line-height: 1.5;
  color: var(--text-secondary);
}

.stop-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 6px;
  border-top: 1px solid var(--border);
  min-height: 36px;
}

.wiki-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 500;
  color: var(--accent);
}

.stop-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.icon-btn {
  width: 34px;
  height: 34px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .icon-btn:hover:not(:disabled) {
    color: var(--text);
    border-color: var(--border-strong);
  }

  .icon-btn-danger:hover:not(:disabled) {
    background: var(--danger-soft);
    border-color: rgba(184, 50, 39, 0.24);
    color: var(--danger);
  }
}

.spin {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
