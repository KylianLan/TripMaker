<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertCircle,
  Ban,
  Building2,
  Check,
  Droplets,
  Home,
  Landmark,
  Loader2,
  Map as MapIcon,
  MapPin,
  Mountain,
  Plus,
  Receipt,
  Repeat,
  ShieldAlert,
  Store,
  Trash2,
  Trees,
  Waves,
  Wheat,
} from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import AppModal from '@/components/common/AppModal.vue'
import VehicleSelector from '@/components/common/VehicleSelector.vue'
import PlaceAutocomplete from '@/components/trip/PlaceAutocomplete.vue'
import PointPickerModal from '@/components/trip/PointPickerModal.vue'
import AvoidZoneEditor from '@/components/trip/AvoidZoneEditor.vue'
import GenerationProgress from '@/components/trip/GenerationProgress.vue'
import TripDetailSkeleton from '@/components/trip/TripDetailSkeleton.vue'
import { geoApi } from '@/api/geo'
import { tripsApi } from '@/api/trips'
import { useGps } from '@/composables/useGps'
import { notifyTripGenerated } from '@/composables/useNotifications'
import { useTripStream } from '@/composables/useTripStream'
import { generateTripSchema } from '@/schemas/trip'
import { useAuthStore } from '@/stores/auth'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import type { AvoidZone, AvoidZoneInput, GeoPlace, TransportMode, TripTheme } from '@/types'
import { extractApiError } from '@/utils/errors'
import { AVOID_REASON_COLORS, AVOID_REASON_LABELS, TRIP_THEMES, formatDurationMinutes } from '@/utils/format'

const router = useRouter()
const auth = useAuthStore()
const settings = useSettingsStore()
const tripsStore = useTripsStore()
const stream = useTripStream()
const gps = useGps()

const mode = ref<TransportMode>('car')
const carCapacity = ref<number>(auth.user?.default_car_capacity ?? 5)
const startPlace = ref<GeoPlace | null>(null)
const endPlace = ref<GeoPlace | null>(null)
const isLoop = ref(true)
const customStops = ref<GeoPlace[]>([])
const customStopDraft = ref<GeoPlace | null>(null)
const showPointPicker = ref(false)
const maxDistanceKm = ref(90)
const limitDuration = ref(false)
const maxDurationMinutes = ref(210)
const scheduledEndAt = ref('')
const avoidZones = ref<AvoidZoneInput[]>([])
const selectedThemes = ref<TripTheme[]>([])
const avoidHighways = ref(false)
const avoidTolls = ref(false)

const themeIcons: Record<TripTheme, unknown> = {
  forest: Trees,
  countryside: Wheat,
  big_cities: Building2,
  small_towns: Store,
  villages: Home,
  sea: Waves,
  mountains: Mountain,
  heritage: Landmark,
  lakes_rivers: Droplets,
}

function toggleTheme(theme: TripTheme): void {
  if (selectedThemes.value.includes(theme)) {
    selectedThemes.value = selectedThemes.value.filter((t) => t !== theme)
    return
  }
  if (selectedThemes.value.length >= 4) {
    return
  }
  selectedThemes.value = [...selectedThemes.value, theme]
}

const showZoneModal = ref(false)
const submitting = ref(false)
const formError = ref<string | null>(null)
const activeJob = ref(false)
const currentJobId = ref<string | null>(null)
const replaceFailedJobId = ref<string | null>(null)

function applyDraftFromStore(): void {
  const draft = tripsStore.draftGenerate
  if (!draft) return
  const p = draft.payload
  if (p.transport_mode === 'car' || p.transport_mode === 'motorcycle' || p.transport_mode === 'bike') {
    mode.value = p.transport_mode
  }
  if (typeof p.car_capacity === 'number') {
    carCapacity.value = p.car_capacity
  }
  if (p.start && typeof p.start.latitude === 'number' && typeof p.start.longitude === 'number') {
    startPlace.value = {
      label: p.start.label ?? '',
      latitude: p.start.latitude,
      longitude: p.start.longitude,
    }
  }
  if (p.end && typeof p.end.latitude === 'number' && typeof p.end.longitude === 'number') {
    const endGeo: GeoPlace = {
      label: p.end.label ?? '',
      latitude: p.end.latitude,
      longitude: p.end.longitude,
    }
    const sameCoords =
      startPlace.value &&
      Math.abs(startPlace.value.latitude - endGeo.latitude) < 1e-4 &&
      Math.abs(startPlace.value.longitude - endGeo.longitude) < 1e-4
    isLoop.value = Boolean(sameCoords || (startPlace.value && startPlace.value.label === endGeo.label))
    endPlace.value = endGeo
  }
  if (typeof p.max_distance_km === 'number') {
    maxDistanceKm.value = Math.round(p.max_distance_km)
  }
  if (typeof p.max_duration_minutes === 'number') {
    limitDuration.value = true
    maxDurationMinutes.value = Math.round(p.max_duration_minutes)
  } else {
    limitDuration.value = false
  }
  if (Array.isArray(p.avoid_zones)) {
    avoidZones.value = p.avoid_zones.map((z) => ({ ...z }))
  }
  if (Array.isArray(p.themes)) {
    selectedThemes.value = p.themes.slice(0, 4) as TripTheme[]
  } else {
    selectedThemes.value = []
  }
  avoidHighways.value = Boolean(p.avoid_highways)
  avoidTolls.value = Boolean(p.avoid_tolls)
  if (Array.isArray(p.custom_stops)) {
    customStops.value = p.custom_stops.slice(0, 5).map((s) => ({ ...s }))
  } else {
    customStops.value = []
  }
  replaceFailedJobId.value = draft.replaceFailedJobId ?? null
  activeJob.value = false
  formError.value = null
  tripsStore.clearDraftGenerate()
}

function addCustomStop(place: GeoPlace | null): void {
  if (!place) return
  if (customStops.value.length >= 5) {
    settings.notify('Maximum 5 points de passage souhaités.', 'warning')
    customStopDraft.value = null
    return
  }
  const exists = customStops.value.some(
    (s) => Math.abs(s.latitude - place.latitude) < 1e-4 && Math.abs(s.longitude - place.longitude) < 1e-4,
  )
  if (!exists) {
    customStops.value = [...customStops.value, place]
  }
  customStopDraft.value = null
}

function handlePointPicked(place: GeoPlace): void {
  addCustomStop(place)
  showPointPicker.value = false
}

function removeCustomStop(index: number): void {
  customStops.value = customStops.value.filter((_, idx) => idx !== index)
}

async function initCurrentDeparture(): Promise<void> {
  if (startPlace.value) return
  try {
    const coords = await gps.getCurrentPosition()
    if (startPlace.value) return
    let label = `Ma position (${coords.latitude.toFixed(4)}, ${coords.longitude.toFixed(4)})`
    try {
      const rev = await geoApi.reverse(coords.latitude, coords.longitude)
      if (rev.label) label = rev.label
    } catch {
      // Fallback to coordinates label
    }
    if (!startPlace.value) {
      startPlace.value = {
        label,
        latitude: coords.latitude,
        longitude: coords.longitude,
      }
    }
  } catch {
    // Silently ignore GPS errors/denials on auto-init
  }
}

onMounted(() => {
  applyDraftFromStore()
  if (!startPlace.value) {
    void initCurrentDeparture()
  }
})

watch(
  () => tripsStore.draftGenerate,
  (val) => {
    if (val) applyDraftFromStore()
  },
)

watch([isLoop, startPlace], ([loop, start]) => {
  if (loop) {
    endPlace.value = start
  }
})

function addZone(payload: AvoidZoneInput): void {
  avoidZones.value.push(payload)
  showZoneModal.value = false
}

function removeZone(index: number): void {
  avoidZones.value.splice(index, 1)
}

async function handleGenerate(): Promise<void> {
  formError.value = null
  const finalEnd = isLoop.value ? startPlace.value : endPlace.value

  const parsed = generateTripSchema.safeParse({
    transport_mode: mode.value,
    car_capacity: mode.value === 'car' ? carCapacity.value : undefined,
    start: startPlace.value,
    end: finalEnd,
    max_distance_km: maxDistanceKm.value,
    max_duration_minutes: limitDuration.value ? maxDurationMinutes.value : null,
    scheduled_end_at: scheduledEndAt.value ? new Date(scheduledEndAt.value).toISOString() : null,
    avoid_zones: avoidZones.value,
    themes: selectedThemes.value,
    avoid_highways: mode.value !== 'bike' ? avoidHighways.value : false,
    avoid_tolls: mode.value !== 'bike' ? avoidTolls.value : false,
    custom_stops: customStops.value,
  })

  if (!parsed.success) {
    formError.value = parsed.error.issues[0]?.message ?? 'Veuillez compléter les champs requis.'
    return
  }

  submitting.value = true
  try {
    const job = await tripsApi.generate(parsed.data)
    if (replaceFailedJobId.value) {
      const oldId = replaceFailedJobId.value
      replaceFailedJobId.value = null
      void tripsStore.dismissGenerationJob(oldId).catch(() => undefined)
    }
    currentJobId.value = job.id
    void tripsStore.fetchGenerationJobs().catch(() => undefined)
    activeJob.value = true
    window.scrollTo({ top: 0, behavior: 'smooth' })
    void stream.start(job.id, {
      onCompleted: (tripId) => {
        currentJobId.value = null
        void tripsStore.fetchGenerationJobs().catch(() => undefined)
        void notifyTripGenerated(job.id, startPlace.value?.label)
        settings.notify('Votre itinéraire est prêt.', 'success')
        window.setTimeout(() => {
          void router.replace(`/trips/${tripId}`)
        }, 420)
      },
      onFailed: (msg) => {
        formError.value = msg
        void tripsStore.fetchGenerationJobs().catch(() => undefined)
      },
    })
  } catch (err) {
    formError.value = extractApiError(err, 'Impossible de lancer la génération.').message
  } finally {
    submitting.value = false
  }
}

function handleCancelStream(): void {
  stream.stop()
  activeJob.value = false
}

function handleBackground(): void {
  stream.stop()
  activeJob.value = false
  void router.push('/')
}

function handleGoTrips(): void {
  stream.stop()
  activeJob.value = false
  void router.push('/')
}

function handleRetry(): void {
  stream.stop()
  activeJob.value = false
  if (currentJobId.value) {
    replaceFailedJobId.value = currentJobId.value
  }
}

const existingZonesForEditor = (): AvoidZone[] =>
  avoidZones.value.map((z, idx) => ({
    ...z,
    id: -(idx + 1),
    trip_id: 0,
  }))
</script>

<template>
  <div class="generator-page">
    <Transition name="skeleton-handoff" mode="out-in">
      <div v-if="activeJob" key="generating" class="gen-active-stack">
        <!-- Morphed button-to-progress bar -->
        <div
          class="gen-cta-shell is-progress"
          :class="{
            'is-done': stream.status.value === 'completed',
            'is-failed': stream.status.value === 'failed',
          }"
          role="progressbar"
          :aria-valuenow="Math.round(stream.progress.value)"
          aria-valuemin="0"
          aria-valuemax="100"
        >
          <div
            class="gen-cta-fill"
            :style="{ width: `${Math.max(6, Math.min(100, stream.progress.value))}%` }"
          />
          <div class="gen-cta-content">
            <Check v-if="stream.status.value === 'completed'" :size="17" :stroke-width="2" />
            <AlertCircle v-else-if="stream.status.value === 'failed'" :size="17" :stroke-width="1.75" />
            <Loader2 v-else :size="16" :stroke-width="1.75" class="spin" />
            <span class="gen-cta-label">
              {{
                stream.status.value === 'completed'
                  ? 'Itinéraire prêt'
                  : stream.status.value === 'failed'
                    ? 'Échec de la génération'
                    : stream.message.value || 'Génération en cours...'
              }}
            </span>
            <span class="gen-cta-pct tabular">{{ Math.round(stream.progress.value) }} %</span>
          </div>
        </div>

        <GenerationProgress
          :status="stream.status.value"
          :progress="stream.progress.value"
          :message="stream.message.value"
          :error="stream.error.value"
          :using-polling="stream.usingPolling.value"
          @cancel="handleCancelStream"
          @retry="handleRetry"
          @background="handleBackground"
          @go-trips="handleGoTrips"
        />

        <TripDetailSkeleton
          v-if="stream.status.value !== 'failed'"
          :stage="stream.status.value"
        />
      </div>

      <form v-else key="form" class="gen-form" @submit.prevent="handleGenerate">
      <div v-if="formError" class="banner banner-danger">
        <AlertCircle :size="16" :stroke-width="1.5" />
        <span>{{ formError }}</span>
      </div>

      <!-- Places -->
      <section class="card form-section">
        <div class="section-head">
          <h2>Départ et arrivée</h2>
          <label class="loop-toggle">
            <input v-model="isLoop" type="checkbox" class="sr-only" />
            <span class="loop-pill toggle-squash" :class="{ active: isLoop }">
              <Repeat :size="13" :stroke-width="1.5" />
              Boucle
            </span>
          </label>
        </div>

        <PlaceAutocomplete
          id="gen-start"
          v-model="startPlace"
          label="Point de départ"
          placeholder="Ex. Clermont-Ferrand"
        />

        <PlaceAutocomplete
          v-if="!isLoop"
          id="gen-end"
          v-model="endPlace"
          label="Point d’arrivée"
          placeholder="Destination"
        />
      </section>

      <!-- Custom must-visit waypoints -->
      <section class="card form-section">
        <div class="section-head">
          <div>
            <h2>Points de passage souhaités</h2>
            <p class="section-sub">Optionnel — jusqu’à 5 étapes imposées sur le trajet.</p>
          </div>
          <AppButton
            variant="secondary"
            size="sm"
            :disabled="customStops.length >= 5"
            @click="showPointPicker = true"
          >
            <MapIcon :size="15" :stroke-width="1.5" />
            Sur la carte
          </AppButton>
        </div>

        <PlaceAutocomplete
          v-if="customStops.length < 5"
          id="gen-custom-stop"
          :model-value="customStopDraft"
          label="Ajouter un lieu"
          placeholder="Rechercher une ville, un village, un site..."
          @update:model-value="addCustomStop"
        />

        <ul v-if="customStops.length > 0" class="zones-list">
          <li v-for="(stop, idx) in customStops" :key="`${stop.latitude}-${stop.longitude}-${idx}`" class="zone-row">
            <MapPin :size="15" :stroke-width="1.5" class="custom-pin" />
            <div class="zone-text">
              <span class="zone-label">{{ stop.label }}</span>
              <span class="zone-meta tabular">{{ stop.latitude.toFixed(4) }}, {{ stop.longitude.toFixed(4) }}</span>
            </div>
            <button
              type="button"
              class="zone-del"
              aria-label="Retirer le point de passage"
              @click="removeCustomStop(idx)"
            >
              <Trash2 :size="15" :stroke-width="1.5" />
            </button>
          </li>
        </ul>
        <p v-else class="empty-zones">
          <MapPin :size="15" :stroke-width="1.5" />
          Aucun point de passage imposé.
        </p>
      </section>

      <!-- Vehicle & capacity -->
      <section class="card form-section">
        <h2>Mode de transport</h2>
        <VehicleSelector
          v-model="mode"
          v-model:car-capacity="carCapacity"
        />
        <div v-if="mode !== 'bike'" class="route-prefs-row">
          <button
            type="button"
            class="theme-chip toggle-squash"
            :class="{ active: avoidHighways }"
            :aria-pressed="avoidHighways"
            @click="avoidHighways = !avoidHighways"
          >
            <Ban :size="15" :stroke-width="1.5" />
            <span>Éviter les autoroutes</span>
          </button>
          <button
            type="button"
            class="theme-chip toggle-squash"
            :class="{ active: avoidTolls }"
            :aria-pressed="avoidTolls"
            @click="avoidTolls = !avoidTolls"
          >
            <Receipt :size="15" :stroke-width="1.5" />
            <span>Éviter les péages</span>
          </button>
        </div>
      </section>

      <!-- Themes -->
      <section class="card form-section">
        <div class="section-head">
          <div>
            <h2>Thèmes du voyage</h2>
            <p class="section-sub">Optionnel — choisissez jusqu’à 4 ambiances.</p>
          </div>
          <span v-if="selectedThemes.length > 0" class="chip chip-accent tabular">
            {{ selectedThemes.length }} / 4
          </span>
        </div>

        <div class="themes-grid">
          <button
            v-for="theme in TRIP_THEMES"
            :key="theme.value"
            type="button"
            class="theme-chip toggle-squash"
            :class="{ active: selectedThemes.includes(theme.value) }"
            :disabled="!selectedThemes.includes(theme.value) && selectedThemes.length >= 4"
            @click="toggleTheme(theme.value)"
          >
            <component :is="themeIcons[theme.value]" :size="15" :stroke-width="1.5" />
            <span>{{ theme.label }}</span>
          </button>
        </div>
      </section>

      <!-- Constraints -->
      <section class="card form-section">
        <h2>Contraintes du parcours</h2>

        <div class="slider-field">
          <div class="slider-head">
            <label class="field-label" for="gen-distance">Distance maximale</label>
            <span class="slider-value tabular">{{ maxDistanceKm }} km</span>
          </div>
          <input
            id="gen-distance"
            v-model.number="maxDistanceKm"
            type="range"
            min="15"
            max="350"
            step="5"
          />
          <div class="slider-bounds tabular">
            <span>15 km</span>
            <span>350 km</span>
          </div>
        </div>

        <div class="duration-toggle-row">
          <div>
            <div class="duration-title">Temps maximum (optionnel)</div>
            <div class="field-hint">
              {{ limitDuration ? 'Limite appliquée en plus de la distance' : 'Aucune limite de durée imposée' }}
            </div>
          </div>
          <button
            type="button"
            class="tm-switch"
            :class="{ on: limitDuration }"
            role="switch"
            :aria-checked="limitDuration"
            aria-label="Limiter la durée du voyage"
            @click="limitDuration = !limitDuration"
          >
            <span class="tm-switch-thumb" />
          </button>
        </div>

        <Transition name="skeleton-handoff">
          <div v-if="limitDuration" class="slider-field">
            <div class="slider-head">
              <label class="field-label" for="gen-duration">Temps maximum</label>
              <span class="slider-value tabular">{{ formatDurationMinutes(maxDurationMinutes) }}</span>
            </div>
            <input
              id="gen-duration"
              v-model.number="maxDurationMinutes"
              type="range"
              min="45"
              max="600"
              step="15"
            />
            <div class="slider-bounds tabular">
              <span>45 min</span>
              <span>10 h</span>
            </div>
          </div>
        </Transition>

        <div class="field">
          <label class="field-label" for="gen-end-date">Fin prévue (optionnel)</label>
          <input
            id="gen-end-date"
            v-model="scheduledEndAt"
            type="datetime-local"
            class="input tabular"
          />
          <span class="field-hint">
            Passée cette date, le voyage est automatiquement archivé dans vos souvenirs (+1 mois).
          </span>
        </div>
      </section>

      <!-- Avoid zones -->
      <section class="card form-section">
        <div class="section-head">
          <div>
            <h2>Zones à éviter</h2>
            <p class="section-sub">Optionnel — travaux, cols fermés ou zones dangereuses.</p>
          </div>
          <AppButton variant="secondary" size="sm" @click="showZoneModal = true">
            <Plus :size="15" :stroke-width="1.5" />
            Tracer
          </AppButton>
        </div>

        <ul v-if="avoidZones.length > 0" class="zones-list">
          <li v-for="(zone, idx) in avoidZones" :key="idx" class="zone-row">
            <span class="zone-dot" :style="{ background: AVOID_REASON_COLORS[zone.reason_category] }" />
            <div class="zone-text">
              <span class="zone-label">
                {{ zone.label || AVOID_REASON_LABELS[zone.reason_category] }}
              </span>
              <span class="zone-meta">
                {{ AVOID_REASON_LABELS[zone.reason_category] }}
                <template v-if="zone.reason_details"> · {{ zone.reason_details }}</template>
              </span>
            </div>
            <button
              type="button"
              class="zone-del"
              aria-label="Retirer la zone"
              @click="removeZone(idx)"
            >
              <Trash2 :size="15" :stroke-width="1.5" />
            </button>
          </li>
        </ul>
        <p v-else class="empty-zones">
          <ShieldAlert :size="15" :stroke-width="1.5" />
          Aucune zone exclue pour ce trajet.
        </p>
      </section>

      <button
        type="submit"
        class="gen-cta-shell"
        :class="{ 'is-progress': submitting }"
        :disabled="submitting"
      >
        <div v-if="submitting" class="gen-cta-fill is-indeterminate" />
        <span class="gen-cta-content">
          <Loader2 v-if="submitting" :size="16" :stroke-width="1.75" class="spin" />
          <span>{{ submitting ? 'Lancement...' : 'Générer le roadtrip' }}</span>
        </span>
      </button>
    </form>
    </Transition>

    <AppModal
      :open="showZoneModal"
      title="Tracer une zone à éviter"
      width="560px"
      @close="showZoneModal = false"
    >
      <AvoidZoneEditor
        :existing-zones="existingZonesForEditor()"
        submit-label="Ajouter la zone"
        @save="addZone"
        @cancel="showZoneModal = false"
      />
    </AppModal>

    <PointPickerModal
      :open="showPointPicker"
      @close="showPointPicker = false"
      @select="handlePointPicked"
    />
  </div>
</template>

<style scoped>
.generator-page {
  max-width: 720px;
  margin: 0 auto;
}

.gen-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.form-section {
  padding: 18px 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

@media (min-width: 640px) {
  .form-section {
    padding: 20px;
  }
}

.section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.section-sub {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 2px;
}

.loop-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 34px;
  padding: 0 12px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}

.loop-pill.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.slider-field {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.slider-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.slider-value {
  font-size: 15px;
  font-weight: 600;
  color: var(--accent);
}

.slider-bounds {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--text-muted);
}

.zones-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.zone-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.zone-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

.zone-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
  flex: 1;
  min-width: 0;
}

.zone-label {
  font-size: 13px;
  font-weight: 500;
}

.zone-meta {
  font-size: 12px;
  color: var(--text-muted);
}

.zone-del {
  width: 34px;
  height: 34px;
  border-radius: var(--radius-chip);
  border: none;
  background: transparent;
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .zone-del:hover {
    background: var(--danger-soft);
    color: var(--danger);
  }
}

.empty-zones {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--text-muted);
}

.custom-pin {
  color: var(--accent);
  flex-shrink: 0;
}

.duration-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.duration-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--text);
}

.gen-active-stack {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* Button-to-progress morph */
.gen-cta-shell {
  position: relative;
  width: 100%;
  min-height: 48px;
  padding: 0 18px;
  border: none;
  border-radius: var(--radius-control);
  background: var(--accent);
  color: var(--accent-text);
  font-size: 15px;
  font-weight: 600;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  transition:
    border-radius 280ms var(--ease-spring),
    background-color 240ms var(--ease),
    min-height 240ms var(--ease),
    transform 160ms var(--ease-spring);
}

.gen-cta-shell:active:not(:disabled) {
  transform: scale(0.98);
}

.gen-cta-shell.is-progress {
  border-radius: 999px;
  background: var(--surface-raised);
  color: var(--text);
  border: 1px solid var(--border-strong);
  min-height: 44px;
  cursor: default;
}

.gen-cta-shell.is-done {
  border-color: var(--success);
  color: var(--success);
}

.gen-cta-shell.is-failed {
  border-color: var(--danger);
  color: var(--danger);
}

.gen-cta-fill {
  position: absolute;
  inset: 0 auto 0 0;
  background: var(--accent-soft);
  transition: width 360ms var(--ease), background-color 240ms var(--ease);
}

.gen-cta-shell.is-done .gen-cta-fill {
  background: var(--success-soft);
}

.gen-cta-shell.is-failed .gen-cta-fill {
  background: var(--danger-soft);
}

.gen-cta-fill.is-indeterminate {
  width: 45%;
  background: var(--accent-soft);
  animation: gen-indeterminate 1.1s var(--ease) infinite;
}

@keyframes gen-indeterminate {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(260%);
  }
}

.gen-cta-content {
  position: relative;
  z-index: 1;
  width: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.gen-cta-shell.is-progress .gen-cta-content {
  justify-content: space-between;
  font-size: 13px;
  font-weight: 500;
}

.gen-cta-label {
  flex: 1;
  min-width: 0;
  text-align: left;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gen-cta-pct {
  font-weight: 600;
  flex-shrink: 0;
}

.spin {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.themes-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.route-prefs-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 2px;
}

.theme-chip {
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition:
    color var(--t-fast) var(--ease),
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease),
    transform 200ms var(--ease-spring);
}

@media (hover: hover) and (pointer: fine) {
  .theme-chip:hover:not(:disabled) {
    border-color: var(--border-strong);
    color: var(--text);
  }
}

.theme-chip.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}
</style>
