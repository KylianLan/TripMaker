<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertCircle,
  Ban,
  Building2,
  ChevronDown,
  Droplets,
  Home,
  Landmark,
  Map as MapIcon,
  MapPin,
  Mountain,
  Plus,
  Receipt,
  Repeat,
  ShieldAlert,
  SlidersHorizontal,
  Store,
  Trash2,
  Trees,
  Waves,
  Wheat,
} from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import AppModal from '@/components/common/AppModal.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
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

interface CustomStopDraft {
  placeLabel: string
  customName: string
  latitude: number
  longitude: number
}

const mode = ref<TransportMode>('car')
const carCapacity = ref<number>(auth.user?.default_car_capacity ?? 5)
const startPlace = ref<GeoPlace | null>(null)
const endPlace = ref<GeoPlace | null>(null)
const isLoop = ref(true)
const showAdvanced = ref(false)
const customStops = ref<CustomStopDraft[]>([])
const customStopDraft = ref<GeoPlace | null>(null)
const showPointPicker = ref(false)
const limitDistance = ref(true)
const maxDistanceKm = ref(90)
const limitDuration = ref(false)
const maxDurationMinutes = ref(210)
const avoidZones = ref<AvoidZoneInput[]>([])
const selectedThemes = ref<TripTheme[]>([])
const avoidHighways = ref(false)
const avoidTolls = ref(false)

function setLimitDistance(enabled: boolean): void {
  limitDistance.value = enabled
  if (!enabled && !limitDuration.value) {
    limitDuration.value = true
  }
}

function setLimitDuration(enabled: boolean): void {
  limitDuration.value = enabled
  if (!enabled && !limitDistance.value) {
    limitDistance.value = true
  }
}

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

function pickAutoThemes(count = 2): TripTheme[] {
  const pool = TRIP_THEMES.map((t) => t.value)
  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[pool[i], pool[j]] = [pool[j], pool[i]]
  }
  return pool.slice(0, Math.min(count, 4))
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
  const hasDist = typeof p.max_distance_km === 'number' && p.max_distance_km > 0
  const hasDur = typeof p.max_duration_minutes === 'number'
  if (hasDist) {
    limitDistance.value = true
    maxDistanceKm.value = Math.round(p.max_distance_km!)
  } else if (hasDur) {
    limitDistance.value = false
  } else {
    limitDistance.value = true
  }
  if (hasDur) {
    limitDuration.value = true
    maxDurationMinutes.value = Math.round(p.max_duration_minutes!)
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
    customStops.value = p.custom_stops.slice(0, 5).map((s) => ({
      placeLabel: s.label,
      customName: '',
      latitude: s.latitude,
      longitude: s.longitude,
    }))
  } else {
    customStops.value = []
  }
  showAdvanced.value =
    selectedThemes.value.length > 0 ||
    avoidZones.value.length > 0 ||
    customStops.value.length > 0 ||
    limitDuration.value ||
    !limitDistance.value
  replaceFailedJobId.value = draft.replaceFailedJobId ?? null
  activeJob.value = false
  formError.value = null
  tripsStore.clearDraftGenerate()
}

function addCustomStop(place: GeoPlace | null): void {
  if (!place) return
  if (customStops.value.length >= 5) {
    settings.notify('Maximum 5 points de passage souhaités', 'warning')
    customStopDraft.value = null
    return
  }
  const exists = customStops.value.some(
    (s) => Math.abs(s.latitude - place.latitude) < 1e-4 && Math.abs(s.longitude - place.longitude) < 1e-4,
  )
  if (!exists) {
    customStops.value = [
      ...customStops.value,
      {
        placeLabel: place.label,
        customName: '',
        latitude: place.latitude,
        longitude: place.longitude,
      },
    ]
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

  const themesToSend =
    selectedThemes.value.length > 0 ? selectedThemes.value : pickAutoThemes(2)

  const parsed = generateTripSchema.safeParse({
    transport_mode: mode.value,
    car_capacity: mode.value === 'car' ? carCapacity.value : undefined,
    start: startPlace.value,
    end: finalEnd,
    max_distance_km: limitDistance.value ? maxDistanceKm.value : null,
    max_duration_minutes: limitDuration.value ? maxDurationMinutes.value : null,
    avoid_zones: avoidZones.value,
    themes: themesToSend,
    avoid_highways: mode.value !== 'bike' ? avoidHighways.value : false,
    avoid_tolls: mode.value !== 'bike' ? avoidTolls.value : false,
    custom_stops: customStops.value.map((s) => ({
      label: s.customName.trim() || s.placeLabel,
      latitude: s.latitude,
      longitude: s.longitude,
    })),
  })

  if (!parsed.success) {
    formError.value = parsed.error.issues[0]?.message ?? 'Veuillez compléter les champs requis'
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
        settings.notify('Votre itinéraire est prêt', 'success')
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
    formError.value = extractApiError(err, 'Impossible de lancer la génération').message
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
            <span class="loop-pill" :class="{ active: isLoop }">
              <Repeat :size="16" :stroke-width="1.5" />
              Boucle
            </span>
          </label>
        </div>

        <PlaceAutocomplete
          id="gen-start"
          v-model="startPlace"
          label="Point de départ"
          placeholder="Clermont-Ferrand"
        />

        <PlaceAutocomplete
          v-if="!isLoop"
          id="gen-end"
          v-model="endPlace"
          label="Point d’arrivée"
          placeholder="Destination"
        />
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
            class="theme-chip"
            :class="{ active: avoidHighways }"
            :aria-pressed="avoidHighways"
            @click="avoidHighways = !avoidHighways"
          >
            <Ban :size="16" :stroke-width="1.5" />
            <span>Éviter les autoroutes</span>
          </button>
          <button
            type="button"
            class="theme-chip"
            :class="{ active: avoidTolls }"
            :aria-pressed="avoidTolls"
            @click="avoidTolls = !avoidTolls"
          >
            <Receipt :size="16" :stroke-width="1.5" />
            <span>Éviter les péages</span>
          </button>
        </div>
      </section>

      <!-- Advanced settings toggle -->
      <section class="card form-section advanced-toggle-card">
        <button
          type="button"
          class="advanced-toggle-row"
          :aria-expanded="showAdvanced"
          @click="showAdvanced = !showAdvanced"
        >
          <div class="advanced-toggle-left">
            <SlidersHorizontal :size="18" :stroke-width="1.5" class="advanced-icon" />
            <div>
              <h2>Paramètres avancés</h2>
              <p class="section-sub">
                Thèmes, points de passage, distance/temps max et zones à éviter
              </p>
            </div>
          </div>
          <ChevronDown
            :size="20"
            :stroke-width="1.5"
            class="advanced-chevron"
            :class="{ rotated: showAdvanced }"
          />
        </button>
      </section>

      <Transition name="skeleton-handoff">
        <div v-if="showAdvanced" class="advanced-stack">
          <!-- Themes -->
          <section class="card form-section">
            <div class="section-head">
              <div>
                <h2>Thèmes du voyage</h2>
                <p class="section-sub">Optionnel — sélection automatique si vide (jusqu’à 4 ambiances)</p>
              </div>
              <span v-if="selectedThemes.length > 0" class="section-count mono">
                {{ selectedThemes.length }} / 4
              </span>
            </div>

            <div class="themes-grid">
              <button
                v-for="theme in TRIP_THEMES"
                :key="theme.value"
                type="button"
                class="theme-chip"
                :class="{ active: selectedThemes.includes(theme.value) }"
                :disabled="!selectedThemes.includes(theme.value) && selectedThemes.length >= 4"
                @click="toggleTheme(theme.value)"
              >
                <component :is="themeIcons[theme.value]" :size="16" :stroke-width="1.5" />
                <span>{{ theme.label }}</span>
              </button>
            </div>
          </section>

          <!-- Custom must-visit waypoints -->
          <section class="card form-section">
            <div class="section-head">
              <div>
                <h2>Points de passage manuels</h2>
                <p class="section-sub">Optionnel — jusqu’à 5 étapes imposées sur le trajet</p>
              </div>
              <AppButton
                variant="secondary"
                size="sm"
                :disabled="customStops.length >= 5"
                @click="showPointPicker = true"
              >
                <MapIcon :size="16" :stroke-width="1.5" />
                Sur la carte
              </AppButton>
            </div>

            <PlaceAutocomplete
              v-if="customStops.length < 5"
              id="gen-custom-stop"
              :model-value="customStopDraft"
              label="Ajouter un lieu"
              placeholder="Ville, village ou site"
              @update:model-value="addCustomStop"
            />

            <ul v-if="customStops.length > 0" class="zones-list">
              <li
                v-for="(stop, idx) in customStops"
                :key="`${stop.latitude}-${stop.longitude}-${idx}`"
                class="zone-row stop-row"
              >
                <div class="stop-row-head">
                  <MapPin :size="16" :stroke-width="1.5" class="custom-pin" />
                  <div class="zone-text">
                    <span class="zone-label">{{ stop.placeLabel }}</span>
                    <span class="zone-meta mono">{{ stop.latitude.toFixed(4) }}, {{ stop.longitude.toFixed(4) }}</span>
                  </div>
                  <button
                    type="button"
                    class="zone-del"
                    aria-label="Retirer le point de passage"
                    @click="removeCustomStop(idx)"
                  >
                    <Trash2 :size="16" :stroke-width="1.5" />
                  </button>
                </div>
                <input
                  v-model="stop.customName"
                  type="text"
                  class="input stop-name-input"
                  maxlength="120"
                  placeholder="Nom personnalisé (optionnel)"
                  aria-label="Nom personnalisé du point de passage"
                />
              </li>
            </ul>
            <p v-else class="empty-zones">
              <MapPin :size="16" :stroke-width="1.5" />
              Aucun point de passage imposé
            </p>
          </section>

          <!-- Constraints -->
          <section class="card form-section">
            <div>
              <h2>Contraintes du parcours</h2>
              <p class="section-sub">Choisissez une distance maximale, un temps maximum, ou les deux</p>
            </div>

            <div class="duration-toggle-row">
              <div>
                <div class="duration-title">Distance maximale</div>
                <div class="field-hint">
                  {{ limitDistance ? `Limite fixée à ${maxDistanceKm} km` : 'Aucune limite de distance imposée' }}
                </div>
              </div>
              <ToggleSwitch
                :model-value="limitDistance"
                aria-label="Limiter la distance du voyage"
                @update:model-value="setLimitDistance"
              />
            </div>

            <Transition name="skeleton-handoff">
              <div v-if="limitDistance" class="slider-field">
                <div class="slider-head">
                  <label class="field-label" for="gen-distance">Distance maximale</label>
                  <span class="slider-value mono">{{ maxDistanceKm }} km</span>
                </div>
                <input
                  id="gen-distance"
                  v-model.number="maxDistanceKm"
                  type="range"
                  min="15"
                  max="350"
                  step="5"
                />
                <div class="slider-bounds mono">
                  <span>15 km</span>
                  <span>350 km</span>
                </div>
              </div>
            </Transition>

            <div class="duration-toggle-row">
              <div>
                <div class="duration-title">Temps maximum</div>
                <div class="field-hint">
                  {{ limitDuration ? `Limite fixée à ${formatDurationMinutes(maxDurationMinutes)}` : 'Aucune limite de durée imposée' }}
                </div>
              </div>
              <ToggleSwitch
                :model-value="limitDuration"
                aria-label="Limiter la durée du voyage"
                @update:model-value="setLimitDuration"
              />
            </div>

            <Transition name="skeleton-handoff">
              <div v-if="limitDuration" class="slider-field">
                <div class="slider-head">
                  <label class="field-label" for="gen-duration">Temps maximum</label>
                  <span class="slider-value mono">{{ formatDurationMinutes(maxDurationMinutes) }}</span>
                </div>
                <input
                  id="gen-duration"
                  v-model.number="maxDurationMinutes"
                  type="range"
                  min="45"
                  max="600"
                  step="15"
                />
                <div class="slider-bounds mono">
                  <span>45 min</span>
                  <span>10 h</span>
                </div>
              </div>
            </Transition>
          </section>

          <!-- Avoid zones -->
          <section class="card form-section">
            <div class="section-head">
              <div>
                <h2>Zones à éviter</h2>
                <p class="section-sub">Optionnel — travaux, cols fermés ou zones dangereuses</p>
              </div>
              <AppButton variant="secondary" size="sm" @click="showZoneModal = true">
                <Plus :size="16" :stroke-width="1.5" />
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
                  <Trash2 :size="16" :stroke-width="1.5" />
                </button>
              </li>
            </ul>
            <p v-else class="empty-zones">
              <ShieldAlert :size="16" :stroke-width="1.5" />
              Aucune zone exclue pour ce trajet
            </p>
          </section>
        </div>
      </Transition>

      <AppButton
        type="submit"
        variant="primary"
        size="lg"
        block
        :loading="submitting"
      >
        Générer le roadtrip
      </AppButton>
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
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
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

.section-count {
  font-size: 13px;
  color: var(--text-muted);
  white-space: nowrap;
}

.section-sub {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 4px;
}

.loop-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 36px;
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
  gap: 12px;
  padding: 12px;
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
  width: 36px;
  height: 36px;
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
  color: var(--text-muted);
  flex-shrink: 0;
}

.duration-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.duration-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--text);
}

.gen-active-stack,
.advanced-stack {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.advanced-toggle-card {
  padding: 16px;
}

@media (min-width: 640px) {
  .advanced-toggle-card {
    padding: 16px 20px;
  }
}

.advanced-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.advanced-toggle-left {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.advanced-icon {
  color: var(--text-muted);
  flex-shrink: 0;
}

.advanced-chevron {
  color: var(--text-muted);
  flex-shrink: 0;
  transition: transform var(--t-fast) var(--ease);
}

.advanced-chevron.rotated {
  transform: rotate(180deg);
}

.stop-row {
  flex-direction: column;
  align-items: stretch;
  gap: 8px;
}

.stop-row-head {
  display: flex;
  align-items: center;
  gap: 12px;
}

.stop-name-input {
  min-height: 38px;
  font-size: 13px;
  background: var(--surface);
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
  gap: 8px;
  transition:
    color var(--t-fast) var(--ease),
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease);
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
