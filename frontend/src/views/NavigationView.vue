<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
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

const route = useRoute()
const router = useRouter()
const navStore = useNavigationStore()
const tripsStore = useTripsStore()
const settings = useSettingsStore()
const navigation = useNavigation()
const { getOfflineTrip, readTilesBuffer } = useOfflineSync()

const mapRef = ref<InstanceType<typeof TripMap> | null>(null)
const isFollowing = ref(true)
const bundle = ref<NavigationBundle | null>(null)
const offlineTilesBuffer = ref<ArrayBuffer | null>(null)
const loading = ref(true)
const completing = ref(false)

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
      settings.notify('Données de guidage indisponibles pour ce voyage.', 'danger')
      void router.replace(`/trips/${tripId.value}`)
      return
    }

    bundle.value = loaded
    navigation.loadBundle(loaded)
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
    settings.notify('Voyage terminé. Il apparaîtra dans vos souvenirs dans 1 mois.', 'success', 5000)
    void router.replace('/')
  } catch {
    settings.notify('Impossible de marquer le voyage comme terminé hors-ligne.', 'warning')
  } finally {
    completing.value = false
  }
}

onMounted(() => {
  setSystemBarsDark(true)
  void init()
})

onUnmounted(() => {
  setSystemBarsDark(false)
  void navigation.stop()
})
</script>

<template>
  <NavigationLayout>
    <div class="nav-screen">
      <div v-if="loading" class="nav-loading">
        Chargement de l’itinéraire...
      </div>
      <template v-else-if="bundle">
        <TripMap
          ref="mapRef"
          height="100%"
          :dark="true"
          :route-coords="navigation.routeCoords.value"
          :stops="navigation.stops.value"
          :avoid-zones="bundle.avoid_zones"
          :offline-tiles-buffer="offlineTilesBuffer"
          :offline-source-key="`nav-${bundle.trip_id}`"
          :user-position="navStore.currentPosition"
          :follow-user="true"
          @following-change="isFollowing = $event"
        />

        <div v-if="navigation.gpsError.value && !navStore.isSimulating" class="gps-banner">
          {{ navigation.gpsError.value }}
        </div>

        <NavHud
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
        :dark="true"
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
        :dark="true"
        title="Arrivée à destination"
        @close="navStore.arrivedDestination = false"
      >
        <p class="arrival-story">
          Vous avez terminé l’itinéraire <strong>{{ bundle?.title }}</strong>.
          Souhaitez-vous marquer ce voyage comme terminé ?
        </p>
        <template #footer>
          <AppButton variant="nav" @click="handleStop">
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
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: rgba(28, 26, 24, 0.94);
  border: 1px solid rgba(212, 150, 58, 0.45);
  color: var(--nav-warning);
  font-size: 13px;
  text-align: center;
}

.arrival-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.arrival-cat {
  font-size: 12px;
  font-weight: 500;
  color: var(--nav-accent);
}

.arrival-story {
  font-size: 14px;
  line-height: 1.5;
  color: var(--nav-secondary);
}
</style>
