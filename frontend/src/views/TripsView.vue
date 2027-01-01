<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertCircle,
  Bike,
  Car,
  Check,
  Compass,
  History,
  Loader2,
  Mail,
  RefreshCw,
  RotateCw,
  SlidersHorizontal,
  Trash2,
  WifiOff,
  X,
} from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import TripCard from '@/components/trip/TripCard.vue'
import { notifyTripGenerated } from '@/composables/useNotifications'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { useOfflineStore } from '@/stores/offline'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import type { GenerationJobItem, TransportMode, TripSummary, TripTheme } from '@/types'
import { extractApiError } from '@/utils/errors'
import {
  TRIP_THEMES,
  formatDistance,
  formatDuration,
  formatDurationMinutes,
  formatTransportMode,
  formatTripTheme,
} from '@/utils/format'

const router = useRouter()
const tripsStore = useTripsStore()
const offlineStore = useOfflineStore()
const settings = useSettingsStore()
const { listOfflineTrips } = useOfflineSync()

const pageRef = ref<HTMLElement | null>(null)
const offlineTrips = ref<TripSummary[]>([])
const busyInviteId = ref<number | null>(null)
const busyJobId = ref<string | null>(null)

// Pull-to-refresh state
const PULL_THRESHOLD = 56
const pullDistance = ref(0)
const isDragging = ref(false)
const refreshing = ref(false)
let touchStartY = 0
let pullActive = false

// Auto-polling state for active generation jobs
let pollTimer: number | null = null
let prevActiveJobIds = new Set<string>()
let unmounted = false

const displayedTrips = computed(() =>
  tripsStore.isOfflineMode ? offlineTrips.value : tripsStore.trips,
)

// Trip filters state
const filtersOpen = ref(false)
const selectedTransportModes = ref<TransportMode[]>([])
const selectedThemes = ref<TripTheme[]>([])

const TRANSPORT_OPTIONS: { value: TransportMode; label: string }[] = [
  { value: 'car', label: 'Voiture' },
  { value: 'motorcycle', label: 'Moto' },
  { value: 'bike', label: 'Vélo' },
]

function toggleTransportMode(mode: TransportMode): void {
  if (selectedTransportModes.value.includes(mode)) {
    selectedTransportModes.value = selectedTransportModes.value.filter((m) => m !== mode)
  } else {
    selectedTransportModes.value = [...selectedTransportModes.value, mode]
  }
}

function toggleTheme(theme: TripTheme): void {
  if (selectedThemes.value.includes(theme)) {
    selectedThemes.value = selectedThemes.value.filter((t) => t !== theme)
  } else {
    selectedThemes.value = [...selectedThemes.value, theme]
  }
}

function resetFilters(): void {
  selectedTransportModes.value = []
  selectedThemes.value = []
}

const activeFilterCount = computed(
  () => selectedTransportModes.value.length + selectedThemes.value.length,
)

const hasActiveFilters = computed(() => activeFilterCount.value > 0)

const filteredTrips = computed(() =>
  displayedTrips.value.filter((trip) => {
    const matchesTransport =
      selectedTransportModes.value.length === 0 ||
      selectedTransportModes.value.includes(trip.transport_mode)
    const matchesTheme =
      selectedThemes.value.length === 0 ||
      selectedThemes.value.some((t) => trip.themes?.includes(t))
    return matchesTransport && matchesTheme
  }),
)

const activeJobs = computed(() =>
  tripsStore.generationJobs.filter((j) => j.status !== 'failed' && j.status !== 'completed'),
)

const pullProgress = computed(() => Math.min(1, pullDistance.value / PULL_THRESHOLD))

const pullLabel = computed(() => {
  if (refreshing.value) return 'Actualisation'
  if (pullDistance.value >= PULL_THRESHOLD) return 'Relâcher pour actualiser'
  return 'Tirer pour actualiser'
})

function isLoopJob(job: GenerationJobItem): boolean {
  return job.start_label.trim().toLowerCase() === job.end_label.trim().toLowerCase()
}

function schedulePolling(): void {
  if (pollTimer !== null) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
  if (unmounted || tripsStore.isOfflineMode || activeJobs.value.length === 0) return

  pollTimer = window.setTimeout(async () => {
    if (unmounted || tripsStore.isOfflineMode) return
    try {
      const latest = await tripsStore.fetchGenerationJobs()
      const currentActiveIds = new Set(
        latest.filter((j) => j.status !== 'failed' && j.status !== 'completed').map((j) => j.job_id),
      )
      const currentFailedIds = new Set(
        latest.filter((j) => j.status === 'failed').map((j) => j.job_id),
      )

      let anyCompleted = false
      let anyFailed = false
      const completedJobs: { id: string; label?: string }[] = []
      const previousLabels = new Map(tripsStore.generationJobs.map((j) => [j.job_id, j.start_label]))
      for (const id of prevActiveJobIds) {
        if (!currentActiveIds.has(id)) {
          if (currentFailedIds.has(id)) {
            anyFailed = true
          } else {
            anyCompleted = true
            completedJobs.push({ id, label: previousLabels.get(id) })
          }
        }
      }

      prevActiveJobIds = currentActiveIds

      if (anyCompleted) {
        for (const item of completedJobs) {
          void notifyTripGenerated(item.id, item.label)
        }
        await tripsStore.fetchTrips().catch(() => undefined)
        settings.notify('Votre itinéraire est prêt', 'success')
      } else if (anyFailed) {
        settings.notify('Une génération a échoué', 'warning')
      }
    } catch {
      // Ignore transient polling errors
    } finally {
      schedulePolling()
    }
  }, 3000)
}

watch(
  () => tripsStore.generationJobs,
  (jobs) => {
    const nextActive = new Set(
      jobs.filter((j) => j.status !== 'failed' && j.status !== 'completed').map((j) => j.job_id),
    )
    if (nextActive.size > 0 && pollTimer === null) {
      prevActiveJobIds = nextActive
      schedulePolling()
    } else if (nextActive.size === 0 && pollTimer !== null) {
      prevActiveJobIds = nextActive
      clearTimeout(pollTimer)
      pollTimer = null
    }
  },
)

async function load(): Promise<void> {
  offlineTrips.value = await listOfflineTrips()
  try {
    await tripsStore.fetchTrips()
    prevActiveJobIds = new Set(activeJobs.value.map((j) => j.job_id))
    schedulePolling()
  } catch {
    // Offline fallback already loaded
  }
}

async function triggerRefresh(): Promise<void> {
  if (refreshing.value) return
  refreshing.value = true
  pullDistance.value = 48
  const started = Date.now()
  try {
    await load()
  } finally {
    const elapsed = Date.now() - started
    const remaining = Math.max(0, 350 - elapsed)
    if (remaining > 0) {
      await new Promise((resolve) => window.setTimeout(resolve, remaining))
    }
    refreshing.value = false
    pullDistance.value = 0
  }
}

function onTouchStart(e: TouchEvent): void {
  if (refreshing.value || e.touches.length !== 1) return
  if (window.scrollY > 0) {
    pullActive = false
    return
  }
  touchStartY = e.touches[0].clientY
  pullActive = true
  isDragging.value = false
}

function onTouchMove(e: TouchEvent): void {
  if (!pullActive || refreshing.value || e.touches.length !== 1) return
  if (window.scrollY > 0) {
    pullActive = false
    isDragging.value = false
    pullDistance.value = 0
    return
  }
  const dy = e.touches[0].clientY - touchStartY
  if (dy < 0) {
    pullActive = false
    isDragging.value = false
    pullDistance.value = 0
    return
  }
  if (dy > 6) {
    e.preventDefault()
    isDragging.value = true
    pullDistance.value = Math.min(92, (dy - 6) * 0.48)
  }
}

function onTouchEnd(): void {
  if (!pullActive) return
  pullActive = false
  isDragging.value = false
  if (pullDistance.value >= PULL_THRESHOLD) {
    void triggerRefresh()
  } else {
    pullDistance.value = 0
  }
}

function onTouchCancel(): void {
  pullActive = false
  isDragging.value = false
  if (!refreshing.value) {
    pullDistance.value = 0
  }
}

async function retryJob(jobId: string): Promise<void> {
  busyJobId.value = jobId
  try {
    await tripsStore.retryGenerationJob(jobId)
    prevActiveJobIds = new Set(activeJobs.value.map((j) => j.job_id))
    schedulePolling()
    settings.notify('Génération relancée', 'info')
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible de relancer la génération').message, 'danger')
  } finally {
    busyJobId.value = null
  }
}

function editFailedJob(job: GenerationJobItem): void {
  tripsStore.prepareEditFailedJob(job)
  void router.push('/generate')
}

async function dismissJob(jobId: string): Promise<void> {
  busyJobId.value = jobId
  try {
    await tripsStore.dismissGenerationJob(jobId)
    prevActiveJobIds.delete(jobId)
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible de supprimer cette demande').message, 'danger')
  } finally {
    busyJobId.value = null
  }
}

async function acceptInvite(tripId: number): Promise<void> {
  busyInviteId.value = tripId
  try {
    await tripsStore.acceptInvitation(tripId)
    settings.notify('Invitation acceptée', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible d’accepter l’invitation').message, 'danger')
  } finally {
    busyInviteId.value = null
  }
}

async function declineInvite(tripId: number): Promise<void> {
  busyInviteId.value = tripId
  try {
    await tripsStore.declineInvitation(tripId)
    settings.notify('Invitation refusée', 'info')
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible de refuser l’invitation').message, 'danger')
  } finally {
    busyInviteId.value = null
  }
}

onMounted(() => {
  const el = pageRef.value
  if (el) {
    el.addEventListener('touchstart', onTouchStart, { passive: true })
    el.addEventListener('touchmove', onTouchMove, { passive: false })
    el.addEventListener('touchend', onTouchEnd, { passive: true })
    el.addEventListener('touchcancel', onTouchCancel, { passive: true })
  }
  void load()
})

onUnmounted(() => {
  unmounted = true
  if (pollTimer !== null) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
  const el = pageRef.value
  if (el) {
    el.removeEventListener('touchstart', onTouchStart)
    el.removeEventListener('touchmove', onTouchMove)
    el.removeEventListener('touchend', onTouchEnd)
    el.removeEventListener('touchcancel', onTouchCancel)
  }
})
</script>

<template>
  <div ref="pageRef" class="trips-page">
    <!-- Pull-to-refresh indicator -->
    <div
      class="pull-indicator"
      :class="{ 'is-dragging': isDragging }"
      :style="{
        height: `${pullDistance}px`,
        opacity: pullDistance > 8 || refreshing ? 1 : 0,
      }"
      aria-live="polite"
    >
      <div class="pull-inner">
        <RefreshCw
          :size="16"
          :stroke-width="1.5"
          :class="{ spin: refreshing }"
          :style="refreshing ? undefined : { transform: `rotate(${Math.round(pullProgress * 180)}deg)` }"
        />
        <span>{{ pullLabel }}</span>
      </div>
    </div>

    <div v-if="tripsStore.isOfflineMode" class="banner banner-warning">
      <WifiOff :size="16" :stroke-width="1.5" />
      <span>Mode hors-ligne actif. Affichage des voyages enregistrés sur cet appareil.</span>
    </div>

    <div v-if="tripsStore.error" class="banner banner-danger">
      <span>{{ tripsStore.error }}</span>
    </div>

    <!-- In-progress & failed generation jobs -->
    <section v-if="tripsStore.generationJobs.length > 0 && !tripsStore.isOfflineMode" class="section">
      <div class="section-head">
        <h2>En cours de création</h2>
        <span class="section-count mono">{{ tripsStore.generationJobs.length }}</span>
      </div>

      <div class="jobs-grid">
        <article
          v-for="job in tripsStore.generationJobs"
          :key="job.job_id"
          class="job-card card"
          :class="{ 'job-card-failed': job.status === 'failed' }"
        >
          <div class="job-top">
            <div class="job-badges">
              <span v-if="job.status === 'failed'" class="chip chip-danger">Échec</span>
              <span class="chip">{{ formatTransportMode(job.transport_mode) }}</span>
              <span
                v-for="theme in (job.themes ?? []).slice(0, 2)"
                :key="theme"
                class="chip"
              >
                {{ formatTripTheme(theme) }}
              </span>
            </div>
            <button
              v-if="job.status !== 'failed'"
              type="button"
              class="job-cancel-btn"
              aria-label="Annuler la création"
              title="Annuler la création"
              :disabled="busyJobId === job.job_id"
              @click="dismissJob(job.job_id)"
            >
              <X :size="16" :stroke-width="1.5" />
            </button>
          </div>

          <div class="job-route">
            <h3 class="job-title">
              {{ job.start_label }}
              <template v-if="!isLoopJob(job)"> → {{ job.end_label }}</template>
            </h3>
            <p class="job-meta mono">
              <span v-if="isLoopJob(job)">Boucle · </span>
              <template v-if="job.max_distance_km != null && job.max_distance_km > 0">
                {{ Math.round(job.max_distance_km) }} km
              </template>
              <template v-if="job.max_duration_minutes != null">
                <template v-if="job.max_distance_km != null && job.max_distance_km > 0"> · </template>
                {{ formatDurationMinutes(job.max_duration_minutes) }}
              </template>
            </p>
          </div>

          <template v-if="job.status === 'failed'">
            <div class="job-error">
              <AlertCircle :size="16" :stroke-width="1.5" class="job-error-icon" />
              <span>{{ job.error_message || 'La génération a échoué' }}</span>
            </div>
            <div class="job-actions">
              <AppButton
                variant="primary"
                size="sm"
                :loading="busyJobId === job.job_id"
                @click="retryJob(job.job_id)"
              >
                <RotateCw :size="16" :stroke-width="1.5" />
                Réessayer
              </AppButton>
              <AppButton
                variant="secondary"
                size="sm"
                :disabled="busyJobId === job.job_id"
                @click="editFailedJob(job)"
              >
                <SlidersHorizontal :size="16" :stroke-width="1.5" />
                Modifier
              </AppButton>
              <AppButton
                variant="ghost"
                size="sm"
                :disabled="busyJobId === job.job_id"
                @click="dismissJob(job.job_id)"
              >
                <Trash2 :size="16" :stroke-width="1.5" />
                Supprimer
              </AppButton>
            </div>
          </template>

          <template v-else>
            <div class="job-progress-head">
              <span class="job-status-msg">
                <Loader2 :size="16" :stroke-width="1.5" class="spin job-spinner" />
                {{ job.message }}
              </span>
              <span class="job-pct mono">{{ Math.round(job.progress) }} %</span>
            </div>
            <div class="job-progress-track" role="progressbar" :aria-valuenow="job.progress" aria-valuemin="0" aria-valuemax="100">
              <div class="job-progress-fill" :style="{ transform: `scaleX(${Math.max(0.04, Math.min(1, job.progress / 100))})` }" />
            </div>
          </template>
        </article>
      </div>
    </section>

    <!-- Pending traveler invitations -->
    <section v-if="tripsStore.pendingInvitations.length > 0 && !tripsStore.isOfflineMode" class="section">
      <div class="section-head">
        <h2>Invitations reçues</h2>
        <span class="section-count mono">{{ tripsStore.pendingInvitations.length }}</span>
      </div>
      <div class="invites-grid">
        <article
          v-for="inv in tripsStore.pendingInvitations"
          :key="inv.trip_id"
          class="invite-card card"
        >
          <div class="invite-top">
            <Mail :size="16" :stroke-width="1.5" class="invite-icon" />
            <span class="invite-meta">
              {{ inv.invited_by_name }} vous invite en tant que
              {{ inv.role === 'traveler' ? 'voyageur' : 'lecteur' }}
            </span>
          </div>
          <h3 class="invite-title">{{ inv.trip_title }}</h3>
          <p class="invite-stats mono">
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
              <Check :size="16" :stroke-width="1.5" />
              Accepter
            </AppButton>
            <AppButton
              variant="secondary"
              size="sm"
              :disabled="busyInviteId === inv.trip_id"
              @click="declineInvite(inv.trip_id)"
            >
              <X :size="16" :stroke-width="1.5" />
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
        <div class="head-actions">
          <RouterLink to="/recap" class="recap-link">
            <History :size="16" :stroke-width="1.5" />
            Souvenirs passés
          </RouterLink>
          <button
            v-if="displayedTrips.length > 0"
            type="button"
            class="filter-toggle-btn"
            :class="{ active: filtersOpen || hasActiveFilters }"
            aria-label="Filtrer les voyages"
            title="Filtrer les voyages"
            :aria-expanded="filtersOpen"
            @click="filtersOpen = !filtersOpen"
          >
            <SlidersHorizontal :size="16" :stroke-width="1.5" />
            <span v-if="hasActiveFilters" class="filter-badge mono">{{ activeFilterCount }}</span>
          </button>
          <button
            type="button"
            class="refresh-btn"
            aria-label="Actualiser les voyages"
            title="Actualiser les voyages"
            :disabled="refreshing"
            @click="triggerRefresh"
          >
            <RefreshCw :size="16" :stroke-width="1.5" :class="{ spin: refreshing }" />
          </button>
        </div>
      </div>

      <div v-if="filtersOpen && displayedTrips.length > 0" class="filters-panel card">
        <div class="filters-panel-head">
          <span class="filters-summary mono">
            {{ filteredTrips.length }} / {{ displayedTrips.length }}
            {{ displayedTrips.length > 1 ? 'voyages' : 'voyage' }}
          </span>
          <button
            v-if="hasActiveFilters"
            type="button"
            class="filters-reset-btn"
            @click="resetFilters"
          >
            <X :size="14" :stroke-width="1.5" />
            Réinitialiser
          </button>
        </div>

        <div class="filter-group">
          <span class="filter-group-label">Moyen de transport</span>
          <div class="filter-pills">
            <button
              v-for="opt in TRANSPORT_OPTIONS"
              :key="opt.value"
              type="button"
              class="filter-pill"
              :class="{ active: selectedTransportModes.includes(opt.value) }"
              :aria-pressed="selectedTransportModes.includes(opt.value)"
              @click="toggleTransportMode(opt.value)"
            >
              <Car v-if="opt.value === 'car'" :size="14" :stroke-width="1.5" />
              <Bike v-else-if="opt.value === 'bike'" :size="14" :stroke-width="1.5" />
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
              <span>{{ opt.label }}</span>
            </button>
          </div>
        </div>

        <div class="filter-group">
          <span class="filter-group-label">Thèmes de voyages</span>
          <div class="filter-pills">
            <button
              v-for="theme in TRIP_THEMES"
              :key="theme.value"
              type="button"
              class="filter-pill"
              :class="{ active: selectedThemes.includes(theme.value) }"
              :aria-pressed="selectedThemes.includes(theme.value)"
              @click="toggleTheme(theme.value)"
            >
              <span>{{ theme.label }}</span>
            </button>
          </div>
        </div>
      </div>

      <Transition name="skeleton-handoff" mode="out-in">
        <div
          v-if="tripsStore.loading && displayedTrips.length === 0 && tripsStore.generationJobs.length === 0"
          key="trips-skel"
          class="trips-skeleton-grid"
          aria-hidden="true"
        >
          <div v-for="i in 2" :key="i" class="card skel-trip-card">
            <div class="tm-skeleton skel-trip-cover" />
            <div class="skel-trip-body">
              <div class="tm-skeleton skel-trip-chip" />
              <div class="tm-skeleton skel-trip-title" />
              <div class="tm-skeleton skel-trip-sub" />
            </div>
          </div>
        </div>

        <EmptyState
          v-else-if="displayedTrips.length === 0 && tripsStore.generationJobs.length === 0"
          key="trips-empty"
          title="Aucun voyage en cours"
          :description="
            tripsStore.isOfflineMode
              ? 'Téléchargez un voyage en ligne pour y accéder sans réseau'
              : 'Créez un roadtrip adapté à votre voiture, moto ou vélo'
          "
        >
          <template #icon>
            <Compass :size="18" :stroke-width="1.5" />
          </template>
        </EmptyState>

        <EmptyState
          v-else-if="displayedTrips.length > 0 && filteredTrips.length === 0"
          key="trips-filtered-empty"
          title="Aucun voyage correspondant"
          description="Aucun itinéraire ne correspond aux filtres sélectionnés."
        >
          <template #icon>
            <SlidersHorizontal :size="18" :stroke-width="1.5" />
          </template>
          <template #action>
            <AppButton variant="secondary" size="sm" @click="resetFilters">
              Réinitialiser les filtres
            </AppButton>
          </template>
        </EmptyState>

        <div v-else-if="filteredTrips.length > 0" key="trips-grid" class="trips-grid">
          <TripCard
            v-for="trip in filteredTrips"
            :key="trip.id"
            :trip="trip"
            :offline="offlineStore.isCached(trip.id)"
          />
        </div>
      </Transition>
    </section>

    <div v-if="!tripsStore.isOfflineMode" class="generate-bottom-bar">
      <RouterLink to="/generate" class="generate-bottom-btn">
        <Compass :size="18" :stroke-width="1.5" />
        <span>Générer un voyage</span>
      </RouterLink>
    </div>
  </div>
</template>

<style scoped>
.trips-page {
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding-bottom: 80px;
}

.pull-indicator {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  height: 0;
  overflow: hidden;
  margin-bottom: -24px;
  pointer-events: none;
  transition: height 220ms var(--ease), opacity 180ms var(--ease);
}

.pull-indicator.is-dragging {
  transition: none;
}

.pull-inner {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding-bottom: 8px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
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

.section-count {
  font-size: 13px;
  color: var(--text-muted);
}

.head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.recap-link {
  display: inline-flex;
  align-items: center;
  gap: 8px;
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

.filter-toggle-btn {
  position: relative;
  width: 32px;
  height: 32px;
  padding: 0;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition:
    color var(--t-fast) var(--ease),
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease),
    transform var(--t-fast) var(--ease);
}

.filter-toggle-btn:active {
  background: var(--surface-raised);
  transform: scale(0.97);
}

@media (hover: hover) and (pointer: fine) {
  .filter-toggle-btn:hover {
    background: var(--surface-raised);
    color: var(--text);
  }
}

.filter-toggle-btn.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.filter-badge {
  position: absolute;
  top: -6px;
  right: -6px;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--accent);
  color: var(--accent-text);
  font-size: 11px;
  font-weight: 600;
  line-height: 18px;
  text-align: center;
}

.filters-panel {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.filters-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.filters-summary {
  font-size: 13px;
  color: var(--text-muted);
}

.filters-reset-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border: none;
  border-radius: var(--radius-chip);
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  transition: color var(--t-fast) var(--ease), background-color var(--t-fast) var(--ease);
}

@media (hover: hover) and (pointer: fine) {
  .filters-reset-btn:hover {
    background: var(--surface-raised);
    color: var(--text);
  }
}

.filter-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.filter-group-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
}

.filter-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.filter-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  transition:
    color var(--t-fast) var(--ease),
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease),
    transform var(--t-fast) var(--ease);
}

.filter-pill:active {
  transform: scale(0.98);
}

@media (hover: hover) and (pointer: fine) {
  .filter-pill:hover {
    border-color: var(--border-strong);
    color: var(--text);
  }
}

.filter-pill.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.refresh-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: color var(--t-fast) var(--ease), background-color var(--t-fast) var(--ease), transform var(--t-fast) var(--ease);
}

.refresh-btn:active:not(:disabled) {
  background: var(--surface-raised);
  transform: scale(0.97);
}

@media (hover: hover) and (pointer: fine) {
  .refresh-btn:hover:not(:disabled) {
    background: var(--surface-raised);
    color: var(--text);
  }
}

.jobs-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}

@media (min-width: 720px) {
  .jobs-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

.job-card {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.job-card-failed {
  border-color: rgba(184, 50, 39, 0.28);
}

.job-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.job-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.job-cancel-btn {
  width: 32px;
  height: 32px;
  margin: -4px -4px -4px 0;
  padding: 0;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: color var(--t-fast) var(--ease), background-color var(--t-fast) var(--ease);
}

.job-cancel-btn:active:not(:disabled) {
  background: var(--surface-raised);
  color: var(--text);
}

@media (hover: hover) and (pointer: fine) {
  .job-cancel-btn:hover:not(:disabled) {
    background: var(--surface-raised);
    color: var(--text);
  }
}

.job-route {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.job-title {
  font-size: 15px;
  font-weight: 500;
  line-height: 1.3;
}

.job-meta {
  font-size: 13px;
  color: var(--text-muted);
}

.job-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 12px;
  border-radius: var(--radius-control);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 13px;
  line-height: 1.4;
}

.job-error-icon {
  flex-shrink: 0;
  margin-top: 2px;
}

.job-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.job-progress-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.job-status-msg {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--text-secondary);
  min-width: 0;
}

.job-spinner {
  color: var(--accent);
  flex-shrink: 0;
}

.job-pct {
  font-size: 13px;
  font-weight: 600;
  color: var(--accent);
  flex-shrink: 0;
}

.job-progress-track {
  height: 6px;
  border-radius: 999px;
  background: var(--surface-raised);
  overflow: hidden;
}

.job-progress-fill {
  width: 100%;
  height: 100%;
  background: var(--accent);
  transform-origin: left;
  transition: transform var(--t-slow) var(--ease);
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
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.invite-top {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-secondary);
}

.invite-icon {
  color: var(--text-muted);
  flex-shrink: 0;
}

.invite-title {
  font-size: 15px;
  font-weight: 500;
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
  gap: 16px;
}

.trips-skeleton-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
}

.skel-trip-card {
  overflow: hidden;
}

.skel-trip-cover {
  height: 128px;
  border-radius: 0;
}

.skel-trip-body {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.skel-trip-chip {
  width: 72px;
  height: 24px;
  border-radius: var(--radius-chip);
}

.skel-trip-title {
  width: 74%;
  height: 20px;
  border-radius: var(--radius-chip);
}

.skel-trip-sub {
  width: 52%;
  height: 16px;
  border-radius: var(--radius-chip);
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

.generate-bottom-bar {
  position: fixed;
  left: 16px;
  right: 16px;
  bottom: calc(16px + var(--safe-bottom));
  z-index: 25;
  display: flex;
  justify-content: center;
  pointer-events: none;
}

@media (min-width: 901px) {
  .generate-bottom-bar {
    left: calc(var(--rail-w) + 24px);
    right: 24px;
  }
}

.generate-bottom-btn {
  pointer-events: auto;
  width: 100%;
  max-width: 440px;
  min-height: 48px;
  padding: 0 20px;
  border-radius: var(--radius-card);
  background: var(--accent);
  color: var(--accent-text);
  font-size: 15px;
  font-weight: 500;
  text-decoration: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  box-shadow: var(--shadow-float);
  transition: background-color var(--t-fast) var(--ease), transform var(--t-fast) var(--ease);
}

.generate-bottom-btn:active {
  background: var(--accent-hover);
  transform: scale(0.98);
  text-decoration: none;
}

@media (hover: hover) and (pointer: fine) {
  .generate-bottom-btn:hover {
    background: var(--accent-hover);
    text-decoration: none;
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
