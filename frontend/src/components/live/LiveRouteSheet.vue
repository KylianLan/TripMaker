<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowDown, ArrowUp, Loader2, LocateFixed, Play, Plus, Trash2 } from 'lucide-vue-next'
import AppModal from '@/components/common/AppModal.vue'
import AppButton from '@/components/common/AppButton.vue'
import VehicleSelector from '@/components/common/VehicleSelector.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
import PlaceAutocomplete from '@/components/trip/PlaceAutocomplete.vue'
import { liveApi } from '@/api/live'
import type { Coordinates, GeoPlace, LiveRouteResult, TransportMode } from '@/types'
import { extractApiError } from '@/utils/errors'
import { formatDistance, formatDuration } from '@/utils/format'

export interface LiveRouteLaunchPayload {
  origin: GeoPlace
  destination: GeoPlace
  waypoints: GeoPlace[]
  transportMode: TransportMode
  avoidHighways: boolean
  avoidTolls: boolean
  recordTrip: boolean
  simulate: boolean
  route: LiveRouteResult
}

const props = withDefaults(
  defineProps<{
    open: boolean
    dark?: boolean
    currentPosition?: Coordinates | null
    initialMode?: TransportMode
  }>(),
  {
    dark: true,
    currentPosition: null,
    initialMode: 'car',
  },
)

const emit = defineEmits<{
  close: []
  launch: [payload: LiveRouteLaunchPayload]
}>()

const useCustomOrigin = ref(false)
const customOrigin = ref<GeoPlace | null>(null)
const destination = ref<GeoPlace | null>(null)
const waypoints = ref<{ id: number; place: GeoPlace | null }[]>([])
const transportMode = ref<TransportMode>(props.initialMode)
const avoidHighways = ref(false)
const avoidTolls = ref(false)
const recordTrip = ref(true)

const preview = ref<LiveRouteResult | null>(null)
const previewLoading = ref(false)
const previewError = ref<string | null>(null)

let nextWaypointId = 1
let debounceTimer: number | null = null

const isBike = computed(() => transportMode.value === 'bike')

const effectiveOrigin = computed<GeoPlace | null>(() => {
  if (useCustomOrigin.value) return customOrigin.value
  if (props.currentPosition) {
    return {
      label: 'Ma position actuelle',
      latitude: props.currentPosition.latitude,
      longitude: props.currentPosition.longitude,
    }
  }
  return null
})

const validWaypoints = computed<GeoPlace[]>(() =>
  waypoints.value.map((w) => w.place).filter((p): p is GeoPlace => p !== null),
)

const canCompute = computed(() => Boolean(effectiveOrigin.value && destination.value))

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen && !preview.value && canCompute.value) {
      schedulePreview()
    }
  },
)

watch(isBike, (bike) => {
  if (bike) {
    avoidHighways.value = false
    avoidTolls.value = false
  }
})

watch(
  [effectiveOrigin, destination, validWaypoints, transportMode, avoidHighways, avoidTolls],
  () => {
    schedulePreview()
  },
  { deep: true },
)

function schedulePreview(): void {
  if (debounceTimer !== null) clearTimeout(debounceTimer)
  previewError.value = null
  if (!canCompute.value) {
    preview.value = null
    return
  }
  debounceTimer = window.setTimeout(() => {
    void fetchPreview()
  }, 320)
}

async function fetchPreview(): Promise<void> {
  if (!effectiveOrigin.value || !destination.value) return
  previewLoading.value = true
  previewError.value = null
  try {
    preview.value = await liveApi.computeRoute({
      origin: {
        label: effectiveOrigin.value.label,
        latitude: effectiveOrigin.value.latitude,
        longitude: effectiveOrigin.value.longitude,
      },
      destination: {
        label: destination.value.label,
        latitude: destination.value.latitude,
        longitude: destination.value.longitude,
      },
      waypoints: validWaypoints.value.map((w) => ({
        label: w.label,
        latitude: w.latitude,
        longitude: w.longitude,
      })),
      transport_mode: transportMode.value,
      avoid_highways: isBike.value ? false : avoidHighways.value,
      avoid_tolls: isBike.value ? false : avoidTolls.value,
    })
  } catch (err) {
    preview.value = null
    previewError.value = extractApiError(err, 'Impossible de calculer cet itinéraire.').message
  } finally {
    previewLoading.value = false
  }
}

function addWaypoint(): void {
  if (waypoints.value.length >= 5) return
  waypoints.value.push({ id: nextWaypointId++, place: null })
}

function removeWaypoint(id: number): void {
  waypoints.value = waypoints.value.filter((w) => w.id !== id)
}

function moveWaypoint(index: number, delta: -1 | 1): void {
  const target = index + delta
  if (target < 0 || target >= waypoints.value.length) return
  const copy = [...waypoints.value]
  const [item] = copy.splice(index, 1)
  copy.splice(target, 0, item)
  waypoints.value = copy
}

function handleLaunch(simulate: boolean): void {
  if (!effectiveOrigin.value || !destination.value || !preview.value) return
  emit('launch', {
    origin: effectiveOrigin.value,
    destination: destination.value,
    waypoints: validWaypoints.value,
    transportMode: transportMode.value,
    avoidHighways: isBike.value ? false : avoidHighways.value,
    avoidTolls: isBike.value ? false : avoidTolls.value,
    recordTrip: recordTrip.value,
    simulate,
    route: preview.value,
  })
}
</script>

<template>
  <AppModal
    :open="open"
    :dark="dark"
    width="540px"
    title="Choisir un itinéraire"
    @close="emit('close')"
  >
    <div :class="['route-sheet', { 'live-dark-scope': dark }]">
      <!-- Origin -->
      <div class="origin-block">
        <div v-if="!useCustomOrigin" class="origin-gps-row">
          <div class="origin-gps-info">
            <LocateFixed :size="16" :stroke-width="1.75" class="accent-icon" />
            <div>
              <div class="origin-title">Départ : Ma position actuelle</div>
              <div v-if="!currentPosition" class="origin-warn">
                En attente du signal GPS — ou saisissez un départ manuel
              </div>
            </div>
          </div>
          <button
            type="button"
            class="link-btn"
            @click="useCustomOrigin = true"
          >
            Modifier
          </button>
        </div>
        <div v-else class="origin-custom">
          <PlaceAutocomplete
            id="live-origin"
            v-model="customOrigin"
            label="Point de départ"
            placeholder="Adresse ou ville de départ"
          />
          <button
            v-if="currentPosition"
            type="button"
            class="link-btn"
            @click="useCustomOrigin = false"
          >
            Utiliser ma position GPS
          </button>
        </div>
      </div>

      <!-- Intermediate waypoints -->
      <div v-if="waypoints.length > 0" class="waypoints-list">
        <div v-for="(wp, idx) in waypoints" :key="wp.id" class="waypoint-row">
          <div class="waypoint-input">
            <PlaceAutocomplete
              :id="`live-wp-${wp.id}`"
              v-model="wp.place"
              :label="`Étape ${idx + 1}`"
              placeholder="Ajouter un lieu d’étape"
            />
          </div>
          <div class="waypoint-actions">
            <button
              type="button"
              class="wp-btn"
              :disabled="idx === 0"
              aria-label="Monter l’étape"
              @click="moveWaypoint(idx, -1)"
            >
              <ArrowUp :size="15" :stroke-width="1.75" />
            </button>
            <button
              type="button"
              class="wp-btn"
              :disabled="idx === waypoints.length - 1"
              aria-label="Descendre l’étape"
              @click="moveWaypoint(idx, 1)"
            >
              <ArrowDown :size="15" :stroke-width="1.75" />
            </button>
            <button
              type="button"
              class="wp-btn wp-del"
              aria-label="Supprimer l’étape"
              @click="removeWaypoint(wp.id)"
            >
              <Trash2 :size="15" :stroke-width="1.75" />
            </button>
          </div>
        </div>
      </div>

      <button
        v-if="waypoints.length < 5"
        type="button"
        class="add-wp-btn"
        @click="addWaypoint"
      >
        <Plus :size="15" :stroke-width="2" />
        Ajouter une étape intermédiaire
      </button>

      <!-- Destination -->
      <PlaceAutocomplete
        id="live-destination"
        v-model="destination"
        label="Destination"
        placeholder="Où voulez-vous aller ?"
        :allow-gps="false"
      />

      <!-- Transport mode -->
      <VehicleSelector v-model="transportMode" :show-capacity="false" />

      <!-- Routing options -->
      <div class="options-group">
        <div class="option-row" :class="{ disabled: isBike }">
          <div>
            <div class="option-title">Éviter les autoroutes</div>
            <div class="option-sub">Privilégier le réseau secondaire</div>
          </div>
          <ToggleSwitch
            v-model="avoidHighways"
            :disabled="isBike"
            aria-label="Éviter les autoroutes"
          />
        </div>
        <div class="option-row" :class="{ disabled: isBike }">
          <div>
            <div class="option-title">Éviter les péages</div>
            <div class="option-sub">Itinéraire sans section à péage</div>
          </div>
          <ToggleSwitch
            v-model="avoidTolls"
            :disabled="isBike"
            aria-label="Éviter les péages"
          />
        </div>
        <div class="option-row option-highlight">
          <div>
            <div class="option-title">Enregistrer ce trajet</div>
            <div class="option-sub">Capture votre trace réelle pendant le guidage</div>
          </div>
          <ToggleSwitch
            v-model="recordTrip"
            aria-label="Enregistrer ce trajet"
          />
        </div>
      </div>

      <!-- Preview summary -->
      <div v-if="previewLoading" class="preview-box">
        <Loader2 :size="16" :stroke-width="1.75" class="spin" />
        <span>Calcul de l’itinéraire…</span>
      </div>
      <div v-else-if="previewError" class="preview-box preview-error">
        {{ previewError }}
      </div>
      <div v-else-if="preview" class="preview-box preview-ready">
        <div class="preview-stat">
          <span class="preview-val mono">{{ formatDistance(preview.total_distance_meters) }}</span>
          <span class="preview-lbl">distance</span>
        </div>
        <div class="preview-stat">
          <span class="preview-val mono">{{ formatDuration(preview.total_duration_seconds) }}</span>
          <span class="preview-lbl">durée estimée</span>
        </div>
      </div>
    </div>

    <template #footer>
      <AppButton
        :variant="dark ? 'nav' : 'secondary'"
        :disabled="!preview || previewLoading"
        @click="handleLaunch(true)"
      >
        <Play :size="15" :stroke-width="1.75" />
        Simuler
      </AppButton>
      <AppButton
        variant="primary"
        :disabled="!preview || previewLoading"
        @click="handleLaunch(false)"
      >
        Démarrer
      </AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.route-sheet {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.live-dark-scope {
  --surface: var(--nav-card);
  --surface-raised: var(--nav-raised);
  --surface-active: var(--nav-active);
  --text: var(--nav-text);
  --text-secondary: var(--nav-secondary);
  --text-muted: var(--nav-muted);
  --border: var(--nav-border);
  --border-strong: rgba(239, 233, 222, 0.22);
  --accent: var(--nav-accent);
  --accent-soft: var(--nav-accent-soft);
}

.origin-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.origin-gps-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.origin-gps-info {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.accent-icon {
  color: var(--accent);
  flex-shrink: 0;
}

.origin-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--text);
}

.origin-warn {
  font-size: 12px;
  color: var(--nav-warning);
}

.origin-custom {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.link-btn {
  border: none;
  background: transparent;
  color: var(--accent);
  font-size: 12px;
  font-weight: 600;
  padding: 4px;
  align-self: flex-start;
  cursor: pointer;
}

.waypoints-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.waypoint-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.waypoint-input {
  flex: 1;
  min-width: 0;
}

.waypoint-actions {
  display: inline-flex;
  gap: 4px;
  padding-bottom: 4px;
}

.wp-btn {
  width: 34px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.wp-btn:disabled {
  opacity: 0.35;
}

.wp-del {
  color: var(--danger);
}

.live-dark-scope .wp-del {
  color: var(--nav-danger);
}

.add-wp-btn {
  align-self: flex-start;
  height: 34px;
  padding: 0 12px;
  border-radius: 8px;
  border: 1px dashed var(--border-strong);
  background: transparent;
  color: var(--accent);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.options-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.option-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.option-row.disabled {
  opacity: 0.5;
}

.option-row.option-highlight {
  background: var(--accent-soft);
  border-color: var(--accent);
}

.option-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--text);
}

.option-sub {
  font-size: 12px;
  color: var(--text-muted);
}

.preview-box {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
  font-size: 13px;
  color: var(--text-secondary);
}

.preview-ready {
  justify-content: space-around;
}

.preview-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.preview-val {
  font-size: 18px;
  font-weight: 600;
  color: var(--text);
}

.preview-lbl {
  font-size: 11px;
  color: var(--text-muted);
}

.preview-error {
  color: var(--danger);
  border-color: rgba(184, 50, 39, 0.35);
}

.live-dark-scope .preview-error {
  color: var(--nav-danger);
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
