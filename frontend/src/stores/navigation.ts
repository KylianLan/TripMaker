import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { Coordinates, LaneGuidanceItem, TripStop, ValhallaManeuver } from '@/types'

export const useNavigationStore = defineStore('navigation', () => {
  const activeTripId = ref<number | null>(null)
  const isNavigating = ref(false)
  const isSimulating = ref(false)
  const isPaused = ref(false)
  const simulationSpeed = ref<1 | 5 | 10>(5)
  const currentPosition = ref<Coordinates | null>(null)
  const currentManeuver = ref<ValhallaManeuver | null>(null)
  const distanceToNextManeuver = ref(0)
  const remainingDistanceMeters = ref(0)
  const remainingDurationSeconds = ref(0)
  const offRoute = ref(false)
  const rerouting = ref(false)
  const arrivedStop = ref<TripStop | null>(null)
  const arrivedDestination = ref(false)
  const currentSpeedKmh = ref(0)
  const speedLimitKmh = ref<number | null>(null)
  const activeLanes = ref<LaneGuidanceItem[]>([])
  const currentLegIndex = ref(0)
  const totalLegs = ref(0)

  function reset(): void {
    isNavigating.value = false
    isSimulating.value = false
    isPaused.value = false
    currentPosition.value = null
    currentManeuver.value = null
    distanceToNextManeuver.value = 0
    remainingDistanceMeters.value = 0
    remainingDurationSeconds.value = 0
    offRoute.value = false
    rerouting.value = false
    arrivedStop.value = null
    arrivedDestination.value = false
    currentSpeedKmh.value = 0
    speedLimitKmh.value = null
    activeLanes.value = []
    currentLegIndex.value = 0
    totalLegs.value = 0
  }

  return {
    activeTripId,
    isNavigating,
    isSimulating,
    isPaused,
    simulationSpeed,
    currentPosition,
    currentManeuver,
    distanceToNextManeuver,
    remainingDistanceMeters,
    remainingDurationSeconds,
    offRoute,
    rerouting,
    arrivedStop,
    arrivedDestination,
    currentSpeedKmh,
    speedLimitKmh,
    activeLanes,
    currentLegIndex,
    totalLegs,
    reset,
  }
})
