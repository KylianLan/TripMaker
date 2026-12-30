<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RotateCcw, Trash2 } from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import TripMap from '@/components/map/TripMap.vue'
import { verticesToClosedPolygon } from '@/composables/useMapLibre'
import { AVOID_REASON_COLORS, AVOID_REASON_LABELS } from '@/utils/format'
import type { AvoidReasonCategory, AvoidZone, AvoidZoneInput, GeoJsonLineString, TripStop } from '@/types'

const props = withDefaults(
  defineProps<{
    existingZones?: AvoidZone[]
    routeGeoJson?: GeoJsonLineString | string | null
    stops?: TripStop[]
    initialZone?: AvoidZone | null
    saving?: boolean
    submitLabel?: string
  }>(),
  {
    existingZones: () => [],
    routeGeoJson: null,
    stops: () => [],
    initialZone: null,
    saving: false,
    submitLabel: 'Enregistrer la zone',
  },
)

const emit = defineEmits<{
  save: [payload: AvoidZoneInput]
  cancel: []
}>()

const label = ref(props.initialZone?.label ?? '')
const reason = ref<AvoidReasonCategory>(props.initialZone?.reason_category ?? 'roadworks')
const details = ref(props.initialZone?.reason_details ?? '')
const vertices = ref<[number, number][]>([])

const reasonOptions: AvoidReasonCategory[] = ['danger', 'roadworks', 'weather', 'traffic', 'other']

const draftColor = computed(() => AVOID_REASON_COLORS[reason.value])
const canSave = computed(() => vertices.value.length >= 3)

watch(
  () => props.initialZone,
  (z) => {
    label.value = z?.label ?? ''
    reason.value = z?.reason_category ?? 'roadworks'
    details.value = z?.reason_details ?? ''
    if (z?.polygon_geojson?.coordinates?.[0]) {
      const ring = z.polygon_geojson.coordinates[0]
      const copy = ring.map((p) => [p[0], p[1]] as [number, number])
      if (copy.length > 1 && copy[0][0] === copy[copy.length - 1][0] && copy[0][1] === copy[copy.length - 1][1]) {
        copy.pop()
      }
      vertices.value = copy
    } else {
      vertices.value = []
    }
  },
  { immediate: true },
)

function onMapClick(lngLat: [number, number]): void {
  vertices.value = [...vertices.value, lngLat]
}

function undoVertex(): void {
  vertices.value = vertices.value.slice(0, -1)
}

function clearVertices(): void {
  vertices.value = []
}

function handleSave(): void {
  const polygon = verticesToClosedPolygon(vertices.value)
  if (!polygon) return
  emit('save', {
    label: label.value.trim() || null,
    reason_category: reason.value,
    reason_details: details.value.trim() || null,
    polygon_geojson: polygon,
  })
}
</script>

<template>
  <div class="zone-editor">
    <TripMap
      height="280px"
      :route-geo-json="routeGeoJson"
      :stops="stops"
      :avoid-zones="existingZones"
      :drawing-mode="true"
      :draft-vertices="vertices"
      :draft-color="draftColor"
      @map-click="onMapClick"
    />

    <div class="vertex-toolbar">
      <span class="vertex-count tabular">
        {{ vertices.length }} sommet{{ vertices.length > 1 ? 's' : '' }}
        <span v-if="vertices.length < 3" class="muted">(minimum 3)</span>
      </span>
      <div class="vertex-actions">
        <AppButton variant="secondary" size="sm" :disabled="vertices.length === 0" @click="undoVertex">
          <RotateCcw :size="14" :stroke-width="1.5" />
          Annuler le point
        </AppButton>
        <AppButton variant="ghost" size="sm" :disabled="vertices.length === 0" @click="clearVertices">
          <Trash2 :size="14" :stroke-width="1.5" />
          Effacer
        </AppButton>
      </div>
    </div>

    <div class="field">
      <span class="field-label">Motif de l’évitement</span>
      <div class="reason-pills">
        <button
          v-for="cat in reasonOptions"
          :key="cat"
          type="button"
          class="reason-pill toggle-squash"
          :class="{ active: reason === cat }"
          :style="
            reason === cat
              ? { borderColor: AVOID_REASON_COLORS[cat], color: AVOID_REASON_COLORS[cat] }
              : undefined
          "
          @click="reason = cat"
        >
          <span class="reason-dot" :style="{ background: AVOID_REASON_COLORS[cat] }" />
          {{ AVOID_REASON_LABELS[cat] }}
        </button>
      </div>
    </div>

    <div class="field">
      <label class="field-label" for="zone-label">Nom (optionnel)</label>
      <input
        id="zone-label"
        v-model="label"
        type="text"
        class="input"
        placeholder="Ex. Travaux D941"
        maxlength="150"
      />
    </div>

    <div class="field">
      <label class="field-label" for="zone-details">Précision pour les amis (optionnel)</label>
      <textarea
        id="zone-details"
        v-model="details"
        class="textarea"
        placeholder="Route barrée, verglas, déviation..."
        maxlength="500"
      />
    </div>

    <div class="editor-footer">
      <AppButton variant="ghost" @click="emit('cancel')">Annuler</AppButton>
      <AppButton variant="primary" :disabled="!canSave" :loading="saving" @click="handleSave">
        {{ submitLabel }}
      </AppButton>
    </div>
  </div>
</template>

<style scoped>
.zone-editor {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.vertex-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.vertex-count {
  font-size: 13px;
  font-weight: 500;
}

.vertex-actions {
  display: flex;
  gap: 6px;
}

.reason-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.reason-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  padding: 0 12px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
}

.reason-pill.active {
  background: var(--surface);
}

.reason-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.editor-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 4px;
}
</style>
