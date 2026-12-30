<script setup lang="ts">
import { computed } from 'vue'
import { Download, ExternalLink, MapPin, Navigation, Share2 } from 'lucide-vue-next'
import AppModal from '@/components/common/AppModal.vue'
import AppButton from '@/components/common/AppButton.vue'
import { useExternalGps } from '@/composables/useExternalGps'
import type { TripDetail } from '@/types'

const props = defineProps<{
  open: boolean
  trip: TripDetail
}>()

const emit = defineEmits<{
  close: []
}>()

const { exporting, downloadGpx, shareGpx, openExternal, buildFallbackGpsLinks } = useExternalGps()

const links = computed(() => buildFallbackGpsLinks(props.trip))

const targets = computed(() => [
  { label: 'Google Maps', url: links.value.google_maps_url, desc: 'Itinéraire complet avec étapes' },
  { label: 'Waze', url: links.value.waze_url, desc: 'Navigation vers la première étape' },
  { label: 'OsmAnd', url: links.value.osmand_url, desc: 'Ouverture sur carte open-source' },
  { label: 'Apple Plans', url: links.value.apple_maps_url, desc: 'Guidage sur iOS et macOS' },
  { label: 'Application GPS (geo:)', url: links.value.geo_uri, desc: 'Ouvrir dans votre GPS par défaut' },
])
</script>

<template>
  <AppModal :open="open" title="Export et GPS externe" @close="emit('close')">
    <div class="gpx-row">
      <AppButton variant="primary" block :loading="exporting" @click="downloadGpx(trip)">
        <Download :size="16" :stroke-width="1.5" />
        Télécharger GPX
      </AppButton>
      <AppButton variant="secondary" block :loading="exporting" @click="shareGpx(trip)">
        <Share2 :size="16" :stroke-width="1.5" />
        Partager GPX
      </AppButton>
    </div>

    <hr class="divider" />

    <div class="gps-list">
      <p class="section-hint">Ouvrir directement dans une application tierce</p>
      <button
        v-for="item in targets"
        :key="item.label"
        type="button"
        class="gps-item"
        :disabled="!item.url"
        @click="openExternal(item.url, item.label)"
      >
        <span class="gps-icon">
          <Navigation v-if="item.label === 'Waze' || item.label === 'Google Maps'" :size="16" :stroke-width="1.5" />
          <MapPin v-else :size="16" :stroke-width="1.5" />
        </span>
        <span class="gps-text">
          <span class="gps-label">{{ item.label }}</span>
          <span class="gps-desc">{{ item.desc }}</span>
        </span>
        <ExternalLink :size="15" :stroke-width="1.5" class="gps-ext" />
      </button>
    </div>
  </AppModal>
</template>

<style scoped>
.gpx-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.section-hint {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.gps-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.gps-item {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 52px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  text-align: left;
  color: var(--text);
  transition: border-color var(--t-fast) var(--ease);
}

@media (hover: hover) and (pointer: fine) {
  .gps-item:hover:not(:disabled) {
    border-color: var(--accent);
    background: var(--accent-soft);
  }
}

.gps-icon {
  width: 32px;
  height: 32px;
  border-radius: var(--radius-chip);
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.gps-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  flex: 1;
}

.gps-label {
  font-size: 14px;
  font-weight: 500;
}

.gps-desc {
  font-size: 12px;
  color: var(--text-muted);
}

.gps-ext {
  color: var(--text-muted);
  flex-shrink: 0;
}
</style>
