<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import NavigationLayout from '@/layouts/NavigationLayout.vue'
import TripMap from '@/components/map/TripMap.vue'
import NavHud from '@/components/navigation/NavHud.vue'
import AppModal from '@/components/common/AppModal.vue'
import AppButton from '@/components/common/AppButton.vue'
import { tripsApi } from '@/api/trips'
import { useNavigation } from '@/composables/useNavigation'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { useNavigationStore } from '@/stores/navigation'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import { setSystemBarsDark } from '@/native/android'
import type { NavigationBundle } from '@/types'
import { formatStopCategory } from '@/utils/format'
import { isManeuverInTunnel, isNightAt } from '@/utils/sunAndTunnel'

const route = useRoute()
const router = useRouter()
const navStore = useNavigationStore()
const tripsStore = useTripsStore()
const settings = useSettingsStore()
const navigation = useNavigation()
const { getOfflineTrip, readTilesBuffer } = useOfflineSync()

const mapRef = ref<InstanceType<typeof TripMap> | null>(null)
const isFollowing = ref(true)
const isNight = ref(isNightAt(46.5, 2.5, new Date()))
const inTunnelFromMap = ref(false)
const bundle = ref<NavigationBundle | null>(null)
const offlineTilesBuffer = ref<ArrayBuffer | null>(null)
const loading = ref(true)
const completing = ref(false)
let solarTimer: number | null = null

const inTunnelFromManeuver = computed(() =>
  isManeuverInTunnel(
    navStore.currentManeuver?.instruction,
    navStore.currentManeuver?.street_names,
  ),
)

const isDarkMode = computed(
  () => isNight.value || inTunnelFromMap.value || inTunnelFromManeuver.value,
)

function updateSolarMode(): void {
  const pos = navStore.currentPosition
  if (pos) {
    isNight.value = isNightAt(pos.latitude, pos.longitude, new Date())
    return
  }
  const firstCoord = navigation.routeCoords.value[0]
  if (firstCoord) {
    isNight.value = isNightAt(firstCoord[1], firstCoord[0], new Date())
    return
  }
  // Fallback to France approximate coordinates
  isNight.value = isNightAt(46.5, 2.5, new Date())
}

watch(
  isDarkMode,
  (val) => {
    setSystemBarsDark(val)
  },
  { immediate: true },
)

watch(
  () => [navStore.currentPosition?.latitude, navStore.currentPosition?.longitude],
  () => {
    if (navStore.currentPosition) {
      isNight.value = isNightAt(
        navStore.currentPosition.latitude,
        navStore.currentPosition.longitude,
        new Date(),
      )
    }
  },
)

const tripId = computed(() => Number(route.params.id))

async function init(): Promise<void> {
  loading.value = true
  try {
    let loaded: NavigationBundle | null = null
    try {
      loaded = await tripsApi.getNavigationBundle(tripId.value)
    } catch {
      const cached = await getOfflineTrip(tripId.value)
      if (cached?.bundle) {
        loaded = cached.bundle
      } else if (cached?.trip) {
        loaded = {
          trip_id: cached.trip.id,
          title: cached.trip.title,
          transport_mode: cached.trip.transport_mode,
          bbox: cached.trip.bbox ?? cached.trip.bbox_json ?? null,
          total_distance_meters: cached.trip.total_distance_meters,
          total_duration_seconds: cached.trip.total_duration_seconds,
          valhalla_response: cached.trip.valhalla_response ?? null,
          route_geojson: cached.trip.route_geojson ?? null,
          stops: cached.trip.stops ?? [],
          avoid_zones: cached.trip.avoid_zones ?? [],
        }
      }
      if (cached?.tilesPath) {
        offlineTilesBuffer.value = await readTilesBuffer(cached.tilesPath)
      }
    }

    if (!loaded) {
      settings.notify('Données de guidage indisponibles pour ce voyage', 'danger')
      void router.replace(`/trips/${tripId.value}`)
      return
    }

    bundle.value = loaded
    navigation.loadBundle(loaded)
    updateSolarMode()
    await navigation.startLive()
  } finally {
    loading.value = false
  }
}

async function handleStop(): Promise<void> {
  await navigation.stop()
  void router.back()
}

async function handleCompleteTrip(): Promise<void> {
  completing.value = true
  try {
    await tripsStore.completeTrip(tripId.value)
    await navigation.stop()
    settings.notify('Voyage terminé, il apparaîtra dans vos souvenirs dans 1 mois', 'success', 5000)
    void router.replace('/')
  } catch {
    settings.notify('Impossible de marquer le voyage comme terminé hors-ligne', 'warning')
  } finally {
    completing.value = false
  }
}

onMounted(() => {
  updateSolarMode()
  solarTimer = window.setInterval(updateSolarMode, 60000)
  void init()
})

onUnmounted(() => {
  if (solarTimer !== null) {
    clearInterval(solarTimer)
    solarTimer = null
  }
  setSystemBarsDark(settings.isDarkTheme)
  void navigation.stop()
})
</script>

<template>
  <NavigationLayout>
    <div class="nav-screen" :class="{ 'nav-screen-light theme-force-light': !isDarkMode }">
      <div v-if="loading" class="nav-loading">
        Chargement de l’itinéraire
      </div>
      <template v-else-if="bundle">
        <TripMap
          ref="mapRef"
          height="100%"
          :dark="isDarkMode"
          :hide-locate-button="true"
          :route-coords="navigation.displayedRouteCoords.value"
          :stops="navigation.visibleStops.value"
          :traffic-controls="navigation.displayedTrafficControls.value"
          :avoid-zones="bundle.avoid_zones"
          :offline-tiles-buffer="offlineTilesBuffer"
          :offline-source-key="`nav-${bundle.trip_id}`"
          :user-position="navStore.currentPosition"
          :follow-user="true"
          @following-change="isFollowing = $event"
          @tunnel-change="inTunnelFromMap = $event"
        />

        <div v-if="navigation.gpsError.value && !navStore.isSimulating" class="gps-banner">
          {{ navigation.gpsError.value }}
        </div>

        <NavHud
          :dark="isDarkMode"
          :show-recenter="!isFollowing"
          @start-sim="navigation.startSimulation"
          @toggle-pause="navigation.togglePause"
          @set-speed="navigation.setSpeed"
          @stop="handleStop"
          @recenter="mapRef?.recenter()"
        />
      </template>

      <!-- Intermediate stop arrival modal -->
      <AppModal
        :open="Boolean(navStore.arrivedStop)"
        :dark="isDarkMode"
        title="Étape atteinte"
        @close="navigation.dismissStopArrival"
      >
        <template v-if="navStore.arrivedStop">
          <div class="arrival-body">
            <span class="arrival-cat">{{ formatStopCategory(navStore.arrivedStop.category) }}</span>
            <h3>{{ navStore.arrivedStop.name }}</h3>
            <p v-if="navStore.arrivedStop.ai_story" class="arrival-story">
              {{ navStore.arrivedStop.ai_story }}
            </p>
          </div>
        </template>
        <template #footer>
          <AppButton variant="primary" @click="navigation.dismissStopArrival">
            Poursuivre
          </AppButton>
        </template>
      </AppModal>

      <!-- Final destination arrival modal -->
      <AppModal
        :open="navStore.arrivedDestination"
        :dark="isDarkMode"
        title="Arrivée à destination"
        @close="navStore.arrivedDestination = false"
      >
        <p class="arrival-story">
          Vous avez terminé l’itinéraire <strong>{{ bundle?.title }}</strong>.
          Souhaitez-vous marquer ce voyage comme terminé ?
        </p>
        <template #footer>
          <AppButton :variant="isDarkMode ? 'nav' : 'secondary'" @click="handleStop">
            Quitter
          </AppButton>
          <AppButton variant="primary" :loading="completing" @click="handleCompleteTrip">
            Marquer comme terminé
          </AppButton>
        </template>
      </AppModal>
    </div>
  </NavigationLayout>
</template>

<style scoped>
.nav-screen {
  position: relative;
  width: 100%;
  height: 100%;
  background: var(--nav-bg);
  transition: background-color 280ms var(--ease);
}

.nav-screen-light {
  background: var(--bg);
}

.nav-screen :deep(.trip-map-wrap) {
  border-radius: 0;
  border: none;
  height: 100% !important;
}

.nav-loading {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--nav-muted);
  font-size: 14px;
}

.gps-banner {
  position: absolute;
  top: calc(116px + var(--safe-top));
  left: 12px;
  right: 12px;
  max-width: 640px;
  margin: 0 auto;
  z-index: 20;
  padding: 12px;
  border-radius: var(--radius-control);
  background: var(--nav-card);
  border: 1px solid rgba(212, 150, 58, 0.45);
  color: var(--nav-warning);
  font-size: 13px;
  text-align: center;
  box-shadow: var(--shadow-hud-dark);
}

.nav-screen-light .gps-banner {
  background: var(--warning-soft);
  border-color: rgba(154, 99, 17, 0.24);
  color: var(--warning);
  box-shadow: var(--shadow-hud-light);
}

.arrival-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.arrival-cat {
  font-size: 12px;
  font-weight: 500;
  color: var(--accent);
}

.arrival-story {
  font-size: 14px;
  line-height: 1.5;
  color: var(--text-secondary);
}
</style>
