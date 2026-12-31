<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import NavigationLayout from '@/layouts/NavigationLayout.vue'
import TripMap from '@/components/map/TripMap.vue'
import LiveHud from '@/components/live/LiveHud.vue'
import LiveRouteSheet, { type LiveRouteLaunchPayload } from '@/components/live/LiveRouteSheet.vue'
import LiveReportModal from '@/components/live/LiveReportModal.vue'
import LiveSaveModal from '@/components/live/LiveSaveModal.vue'
import AppModal from '@/components/common/AppModal.vue'
import AppButton from '@/components/common/AppButton.vue'
import { liveApi } from '@/api/live'
import { useGps } from '@/composables/useGps'
import { useLiveRecording } from '@/composables/useLiveRecording'
import { useLiveReports } from '@/composables/useLiveReports'
import { useNavigation } from '@/composables/useNavigation'
import { useLiveStore } from '@/stores/live'
import { useNavigationStore } from '@/stores/navigation'
import { useSettingsStore } from '@/stores/settings'
import { setKeepScreenOn, setSystemBarsDark } from '@/native/android'
import type {
  Coordinates,
  GeoPlace,
  LiveReportCategory,
  TransportMode,
  TripStop,
} from '@/types'
import { extractApiError } from '@/utils/errors'
import { isManeuverInTunnel, isNightAt } from '@/utils/sunAndTunnel'

const router = useRouter()
const liveStore = useLiveStore()
const navStore = useNavigationStore()
const settings = useSettingsStore()
const gps = useGps()
const liveRecording = useLiveRecording()
const liveReports = useLiveReports()

const mapRef = ref<InstanceType<typeof TripMap> | null>(null)
const currentPosition = ref<Coordinates | null>(null)
const gpsError = ref<string | null>(null)
const isFollowing = ref(true)
const is3d = ref(true)
const mapBearing = ref(0)
const isNight = ref(false)
const inTunnelFromMap = ref(false)
const isOffline = ref(typeof navigator !== 'undefined' ? !navigator.onLine : false)

const routeSheetOpen = ref(false)
const reportModalOpen = ref(false)
const saveModalOpen = ref(false)
const savingTrip = ref(false)

// Active ad-hoc route metadata for rerouting
const isGuiding = ref(false)
const activeDestination = ref<GeoPlace | null>(null)
const activeMode = ref<TransportMode>('car')
const activeAvoidHighways = ref(false)
const activeAvoidTolls = ref(false)

let solarTimer: number | null = null

const inTunnelFromManeuver = computed(() =>
  isGuiding.value
    ? isManeuverInTunnel(
        navStore.currentManeuver?.instruction,
        navStore.currentManeuver?.street_names,
      )
    : false,
)

const isDarkMode = computed(
  () => isNight.value || inTunnelFromMap.value || inTunnelFromManeuver.value,
)

const navigation = useNavigation({
  customReroute: async (coords: Coordinates, remainingStops: TripStop[]) => {
    if (!activeDestination.value) {
      throw new Error('Aucune destination active.')
    }
    const res = await liveApi.computeRoute({
      origin: {
        label: 'Position actuelle',
        latitude: coords.latitude,
        longitude: coords.longitude,
      },
      destination: {
        label: activeDestination.value.label,
        latitude: activeDestination.value.latitude,
        longitude: activeDestination.value.longitude,
      },
      waypoints: remainingStops.map((s) => ({
        label: s.name,
        latitude: s.latitude,
        longitude: s.longitude,
      })),
      transport_mode: activeMode.value,
      avoid_highways: activeMode.value === 'bike' ? false : activeAvoidHighways.value,
      avoid_tolls: activeMode.value === 'bike' ? false : activeAvoidTolls.value,
    })
    return {
      valhalla_response: res.valhalla_response,
      route_geojson: res.route_geojson,
      total_distance_meters: res.total_distance_meters,
      total_duration_seconds: res.total_duration_seconds,
      stops: res.stops,
    }
  },
  onPositionFix: (coords: Coordinates) => {
    currentPosition.value = coords
    if (liveStore.status === 'recording') {
      liveRecording.recordFix(coords)
    }
  },
})

const displayedRouteCoords = computed<[number, number][]>(() =>
  isGuiding.value ? navigation.displayedRouteCoords.value : [],
)

const displayedStops = computed<TripStop[]>(() =>
  isGuiding.value ? navigation.visibleStops.value : [],
)

function updateSolarMode(): void {
  const pos = currentPosition.value
  if (pos) {
    isNight.value = isNightAt(pos.latitude, pos.longitude, new Date())
    return
  }
  isNight.value = isNightAt(46.5, 2.5, new Date())
}

function handleOnlineState(): void {
  isOffline.value = !navigator.onLine
  if (navigator.onLine) {
    void liveStore.flushPendingSync()
    void liveReports.fetchReports(true)
  }
}

watch(
  isDarkMode,
  (val) => {
    setSystemBarsDark(val)
  },
  { immediate: true },
)

watch(
  () => [currentPosition.value?.latitude, currentPosition.value?.longitude],
  () => {
    if (currentPosition.value) {
      isNight.value = isNightAt(
        currentPosition.value.latitude,
        currentPosition.value.longitude,
        new Date(),
      )
    }
  },
)

async function startSharedGpsWatch(): Promise<void> {
  if (navStore.isSimulating) return
  gpsError.value = null
  await gps.watchPosition(
    (coords) => {
      if (navStore.isSimulating) return
      currentPosition.value = coords
      navStore.currentSpeedKmh =
        coords.speed != null && !Number.isNaN(coords.speed) && coords.speed >= 0
          ? Math.round(coords.speed * 3.6)
          : 0

      if (isGuiding.value && !navStore.isPaused) {
        navigation.processExternalFix(coords)
      } else if (liveStore.status === 'recording') {
        liveRecording.recordFix(coords)
      }
    },
    (msg) => {
      gpsError.value = msg
    },
  )
}

async function handleBack(): Promise<void> {
  if (window.history.length > 1) {
    router.back()
  } else {
    void router.push('/')
  }
}

function handleStartRecord(): void {
  liveRecording.startRecording({
    transportMode: activeMode.value,
    avoidHighways: activeAvoidHighways.value,
    avoidTolls: activeAvoidTolls.value,
    initialPosition: currentPosition.value,
  })
  settings.notify('Enregistrement démarré.', 'success', 2000)
}

function handleStopRecord(): void {
  liveRecording.stopToReview()
  saveModalOpen.value = true
}

function handleCloseSaveModal(): void {
  saveModalOpen.value = false
  if (liveStore.status === 'review') {
    liveRecording.continueFromReview()
  }
}

async function handleDiscardRecording(): Promise<void> {
  saveModalOpen.value = false
  await liveRecording.discardRecording()
  settings.notify('Trajet supprimé.', 'info')
}

async function handleSaveRecording(payload: {
  title: string
  archiveDirectly: boolean
}): Promise<void> {
  savingTrip.value = true
  try {
    const res = await liveRecording.saveRecording({
      title: payload.title,
      archiveDirectly: payload.archiveDirectly,
      fallbackPosition: currentPosition.value,
    })
    saveModalOpen.value = false
    if (!res.queuedOffline && res.trip) {
      settings.notify(
        payload.archiveDirectly
          ? 'Trajet archivé dans vos souvenirs.'
          : 'Trajet enregistré dans vos voyages.',
        'success',
        4000,
      )
    }
  } catch (err) {
    settings.notify(extractApiError(err, 'Impossible d’enregistrer le trajet.').message, 'danger')
  } finally {
    savingTrip.value = false
  }
}

async function handleRouteLaunch(payload: LiveRouteLaunchPayload): Promise<void> {
  routeSheetOpen.value = false
  activeDestination.value = payload.destination
  activeMode.value = payload.transportMode
  activeAvoidHighways.value = payload.avoidHighways
  activeAvoidTolls.value = payload.avoidTolls
  isGuiding.value = true

  navigation.loadBundle({
    trip_id: 0,
    title: payload.destination.label,
    transport_mode: payload.transportMode,
    bbox: payload.route.bbox ?? null,
    total_distance_meters: payload.route.total_distance_meters,
    total_duration_seconds: payload.route.total_duration_seconds,
    valhalla_response: payload.route.valhalla_response,
    route_geojson: payload.route.route_geojson,
    stops: payload.route.stops,
    avoid_zones: [],
  })

  if (payload.recordTrip && liveStore.status === 'idle') {
    liveRecording.startRecording({
      transportMode: payload.transportMode,
      avoidHighways: payload.avoidHighways,
      avoidTolls: payload.avoidTolls,
      startLabel: payload.origin.label,
      endLabel: payload.destination.label,
      stops: payload.waypoints,
      valhallaResponse: payload.route.valhalla_response,
      initialPosition: payload.simulate ? null : currentPosition.value,
    })
  } else if (payload.recordTrip && liveStore.status === 'paused') {
    liveRecording.resumeRecording()
  }

  navStore.isNavigating = true
  navStore.isPaused = false
  navStore.arrivedDestination = false
  navStore.arrivedStop = null

  if (payload.simulate) {
    await gps.clearWatch()
    await navigation.startSimulation()
  } else {
    navStore.isSimulating = false
    await startSharedGpsWatch()
  }
}

async function handleStartSim(): Promise<void> {
  if (!isGuiding.value) return
  await gps.clearWatch()
  await navigation.startSimulation()
}

async function handleExitRoute(): Promise<void> {
  await navigation.stop()
  isGuiding.value = false
  activeDestination.value = null
  await setKeepScreenOn(true)
  await startSharedGpsWatch()
}

async function handleArrivalStopRecording(): Promise<void> {
  navStore.arrivedDestination = false
  if (isGuiding.value) {
    await handleExitRoute()
  }
  handleStopRecord()
}

async function handleOpenReport(): Promise<void> {
  if (!currentPosition.value) {
    try {
      currentPosition.value = await gps.getCurrentPosition()
    } catch {
      settings.notify('Position GPS requise pour publier un signalement.', 'warning')
      return
    }
  }
  reportModalOpen.value = true
}

async function handleSubmitReport(payload: {
  category: LiveReportCategory
  note: string
}): Promise<void> {
  if (!currentPosition.value) {
    settings.notify('Position GPS indisponible.', 'warning')
    return
  }
  try {
    await liveReports.submitReport(payload.category, currentPosition.value, payload.note)
    reportModalOpen.value = false
  } catch (err) {
    settings.notify(
      extractApiError(err, 'Impossible de publier le signalement.').message,
      'danger',
    )
  }
}

async function handleDeleteReport(reportId: number): Promise<void> {
  try {
    await liveReports.removeReport(reportId)
  } catch (err) {
    settings.notify(
      extractApiError(err, 'Impossible de supprimer le signalement.').message,
      'danger',
    )
  }
}

onMounted(async () => {
  updateSolarMode()
  solarTimer = window.setInterval(updateSolarMode, 60000)
  window.addEventListener('online', handleOnlineState)
  window.addEventListener('offline', handleOnlineState)

  await setKeepScreenOn(true)

  const restored = await liveStore.hydrateFromStorage()
  if (restored) {
    if (liveStore.status === 'review') {
      saveModalOpen.value = true
    } else {
      settings.notify('Session d’enregistrement restaurée (en pause).', 'info')
    }
  }

  if (navigator.onLine) {
    void liveStore.flushPendingSync()
  }

  liveReports.startPolling()
  await startSharedGpsWatch()
})

onUnmounted(() => {
  if (solarTimer !== null) {
    clearInterval(solarTimer)
    solarTimer = null
  }
  window.removeEventListener('online', handleOnlineState)
  window.removeEventListener('offline', handleOnlineState)
  liveReports.stopPolling()
  setSystemBarsDark(false)
  void gps.clearWatch()
  void navigation.stop()
  void setKeepScreenOn(false)
})
</script>

<template>
  <NavigationLayout>
    <div class="live-screen" :class="{ 'live-screen-light': !isDarkMode }">
      <TripMap
        ref="mapRef"
        height="100%"
        variant="game"
        :dark="isDarkMode"
        :pitch3d="is3d"
        :follow-user="true"
        :locate-user="false"
        :hide-locate-button="true"
        :hide-side-controls="true"
        :route-coords="displayedRouteCoords"
        :stops="displayedStops"
        :traffic-controls="isGuiding ? navigation.displayedTrafficControls.value : []"
        :live-track-coords="liveStore.trackCoords"
        :live-reports="liveReports.reports.value"
        :user-position="currentPosition"
        @following-change="isFollowing = $event"
        @tunnel-change="inTunnelFromMap = $event"
        @bounds-change="liveReports.updateBbox"
        @bearing-change="mapBearing = $event"
        @delete-report="handleDeleteReport"
      />

      <div class="game-vignette" :class="{ 'vignette-light': !isDarkMode }" aria-hidden="true" />

      <div v-if="gpsError && !navStore.isSimulating" class="gps-banner">
        {{ gpsError }}
      </div>

      <LiveHud
        :dark="isDarkMode"
        :is3d="is3d"
        :bearing="mapBearing"
        :is-guiding="isGuiding"
        :show-recenter="!isFollowing"
        :is-offline="isOffline"
        :destination-label="activeDestination?.label ?? null"
        @back="handleBack"
        @toggle3d="is3d = !is3d"
        @reset-north="mapRef?.resetNorth()"
        @recenter="mapRef?.recenter()"
        @open-route="routeSheetOpen = true"
        @exit-route="handleExitRoute"
        @open-report="handleOpenReport"
        @start-record="handleStartRecord"
        @pause-record="liveRecording.pauseRecording()"
        @resume-record="liveRecording.resumeRecording()"
        @stop-record="handleStopRecord"
        @start-sim="handleStartSim"
        @toggle-sim-pause="navigation.togglePause"
        @set-sim-speed="navigation.setSpeed"
      />

      <LiveRouteSheet
        :open="routeSheetOpen"
        :dark="isDarkMode"
        :current-position="currentPosition"
        :initial-mode="activeMode"
        @close="routeSheetOpen = false"
        @launch="handleRouteLaunch"
      />

      <LiveReportModal
        :open="reportModalOpen"
        :dark="isDarkMode"
        :submitting="liveReports.submitting.value"
        @close="reportModalOpen = false"
        @submit="handleSubmitReport"
      />

      <LiveSaveModal
        :open="saveModalOpen"
        :dark="isDarkMode"
        :saving="savingTrip"
        @close="handleCloseSaveModal"
        @discard="handleDiscardRecording"
        @save="handleSaveRecording"
      />

      <!-- Intermediate waypoint reached -->
      <AppModal
        :open="Boolean(navStore.arrivedStop)"
        :dark="isDarkMode"
        title="Étape atteinte"
        @close="navigation.dismissStopArrival"
      >
        <p v-if="navStore.arrivedStop" class="arrival-text">
          Vous passez par <strong>{{ navStore.arrivedStop.name }}</strong>.
        </p>
        <template #footer>
          <AppButton variant="primary" @click="navigation.dismissStopArrival">
            Continuer
          </AppButton>
        </template>
      </AppModal>

      <!-- Final destination reached -->
      <AppModal
        :open="navStore.arrivedDestination"
        :dark="isDarkMode"
        title="Arrivée à destination"
        @close="navStore.arrivedDestination = false"
      >
        <p class="arrival-text">
          Vous êtes arrivé à <strong>{{ activeDestination?.label || 'destination' }}</strong>.
        </p>
        <template #footer>
          <AppButton :variant="isDarkMode ? 'nav' : 'secondary'" @click="handleExitRoute">
            Continuer en libre
          </AppButton>
          <AppButton
            v-if="liveStore.status === 'recording' || liveStore.status === 'paused'"
            variant="primary"
            @click="handleArrivalStopRecording"
          >
            Terminer et enregistrer
          </AppButton>
        </template>
      </AppModal>
    </div>
  </NavigationLayout>
</template>

<style scoped>
.live-screen {
  position: relative;
  width: 100%;
  height: 100%;
  background: #0a100e;
  overflow: hidden;
}

.live-screen-light {
  background: var(--bg);
}

.live-screen :deep(.trip-map-wrap) {
  border-radius: 0;
  border: none;
  height: 100% !important;
}

.game-vignette {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 4;
  background: radial-gradient(
    ellipse at center,
    transparent 56%,
    rgba(6, 12, 10, 0.42) 100%
  );
}

.game-vignette.vignette-light {
  background: radial-gradient(
    ellipse at center,
    transparent 65%,
    rgba(31, 27, 22, 0.14) 100%
  );
}

.gps-banner {
  position: absolute;
  top: calc(74px + var(--safe-top));
  left: 12px;
  right: 12px;
  max-width: 640px;
  margin: 0 auto;
  z-index: 25;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: rgba(28, 26, 24, 0.94);
  border: 1px solid rgba(212, 150, 58, 0.45);
  color: var(--nav-warning);
  font-size: 13px;
  text-align: center;
}

.arrival-text {
  font-size: 14px;
  line-height: 1.5;
  color: var(--nav-secondary);
}

.live-screen-light .arrival-text {
  color: var(--text-secondary);
}
</style>
