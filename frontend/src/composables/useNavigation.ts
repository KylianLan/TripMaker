import { computed, onUnmounted, ref } from 'vue'
import { tripsApi } from '@/api/trips'
import { setKeepScreenOn, speak, stopSpeaking } from '@/native/android'
import { useGps } from '@/composables/useGps'
import { useNavigationStore } from '@/stores/navigation'
import { useSettingsStore } from '@/stores/settings'
import type {
  Coordinates,
  NavigationBundle,
  TransportMode,
  TripStop,
  ValhallaManeuver,
  ValhallaResponse,
} from '@/types'
import {
  bearingDegrees,
  cumulativeDistances,
  decodePolyline6,
  haversineMeters,
  snapToPolyline,
} from '@/utils/polyline'
import {
  computeLaneGuidance,
  resolveSpeedLimitKmh,
  type FlattenedEdgeAttr,
} from '@/utils/laneGuidance'

interface FlattenedManeuver extends ValhallaManeuver {
  globalBeginIndex: number
  globalEndIndex: number
}

function parseValhalla(raw: ValhallaResponse | string | null | undefined): ValhallaResponse | null {
  if (!raw) return null
  if (typeof raw === 'string') {
    try {
      return JSON.parse(raw) as ValhallaResponse
    } catch {
      return null
    }
  }
  return raw
}

export function useNavigation() {
  const navStore = useNavigationStore()
  const settings = useSettingsStore()
  const gps = useGps()

  const routeCoords = ref<[number, number][]>([])
  const cumDist = ref<number[]>([])
  const maneuvers = ref<FlattenedManeuver[]>([])
  const edgeAttrs = ref<FlattenedEdgeAttr[]>([])
  const stops = ref<TripStop[]>([])
  const transportMode = ref<TransportMode>('car')
  const totalDistanceMeters = ref(0)
  const totalDurationSeconds = ref(0)
  const gpsError = ref<string | null>(null)

  let lastSnapIndex = 0
  let offRouteCount = 0
  let lastRerouteAt = 0
  let announcedThresholds = new Set<string>()
  let visitedStopIds = new Set<number>()
  let simTimer: number | null = null
  let simDistanceMeters = 0

  const currentLegProgress = computed(() => {
    if (totalDistanceMeters.value <= 0) return 0
    return Math.max(
      0,
      Math.min(1, 1 - navStore.remainingDistanceMeters / totalDistanceMeters.value),
    )
  })

  function thresholdsForMode(mode: TransportMode): number[] {
    return mode === 'bike' ? [200, 50] : [1000, 300, 50]
  }

  function loadBundle(bundle: NavigationBundle): void {
    navStore.activeTripId = bundle.trip_id
    transportMode.value = bundle.transport_mode
    stops.value = [...(bundle.stops ?? [])].sort((a, b) => a.position - b.position)
    announcedThresholds = new Set()
    visitedStopIds = new Set()
    lastSnapIndex = 0
    offRouteCount = 0

    const valhalla = parseValhalla(bundle.valhalla_response)
    const flatCoords: [number, number][] = []
    const flatManeuvers: FlattenedManeuver[] = []
    const flatEdges: FlattenedEdgeAttr[] = []

    if (valhalla?.trip?.legs?.length) {
      const unitScale = valhalla.trip.units === 'miles' ? 1609.344 : 1000
      for (const leg of valhalla.trip.legs) {
        const legCoords = leg.shape ? decodePolyline6(leg.shape) : []
        const offset = flatCoords.length
        for (const c of legCoords) {
          flatCoords.push(c)
        }
        for (const m of leg.maneuvers ?? []) {
          flatManeuvers.push({
            ...m,
            length: m.length * (unitScale / 1000),
            globalBeginIndex: offset + m.begin_shape_index,
            globalEndIndex: offset + m.end_shape_index,
          })
        }
        for (const a of leg.tm_edge_attrs ?? []) {
          flatEdges.push({
            ...a,
            globalBeginIndex: offset + a.b,
            globalEndIndex: offset + a.e,
          })
        }
      }
    }

    // Fallback to route_geojson if Valhalla legs are absent
    if (flatCoords.length === 0 && bundle.route_geojson) {
      const geo =
        typeof bundle.route_geojson === 'string'
          ? JSON.parse(bundle.route_geojson)
          : bundle.route_geojson
      if (geo?.coordinates?.length) {
        for (const c of geo.coordinates) {
          flatCoords.push([Number(c[0]), Number(c[1])])
        }
      }
    }

    routeCoords.value = flatCoords
    cumDist.value = cumulativeDistances(flatCoords)
    maneuvers.value = flatManeuvers
    edgeAttrs.value = flatEdges
    totalDistanceMeters.value =
      bundle.total_distance_meters || cumDist.value[cumDist.value.length - 1] || 0
    totalDurationSeconds.value = bundle.total_duration_seconds || 0

    navStore.remainingDistanceMeters = totalDistanceMeters.value
    navStore.remainingDurationSeconds = totalDurationSeconds.value
    if (flatManeuvers.length > 0) {
      navStore.currentManeuver = flatManeuvers[0]
      navStore.distanceToNextManeuver = Math.max(0, flatManeuvers[0].length * 1000)
      const firstEdge = flatEdges[0] ?? null
      navStore.speedLimitKmh = resolveSpeedLimitKmh(firstEdge, flatManeuvers[0], transportMode.value)
      navStore.activeLanes = computeLaneGuidance(
        firstEdge,
        flatManeuvers[0],
        navStore.distanceToNextManeuver,
      )
    }
  }

  function findEdgeAtShapeIndex(shapeIndex: number): FlattenedEdgeAttr | null {
    const attrs = edgeAttrs.value
    if (attrs.length === 0) return null
    let fallback: FlattenedEdgeAttr | null = null
    for (const a of attrs) {
      if (shapeIndex >= a.globalBeginIndex && shapeIndex <= a.globalEndIndex) {
        return a
      }
      if (a.globalBeginIndex <= shapeIndex) {
        fallback = a
      } else {
        break
      }
    }
    return fallback ?? attrs[0]
  }

  function findLaneEdgeAhead(
    shapeIndex: number,
    maneuverBeginIndex: number,
    fallbackEdge: FlattenedEdgeAttr | null,
  ): FlattenedEdgeAttr | null {
    const attrs = edgeAttrs.value
    if (attrs.length === 0) return fallbackEdge
    let candidate: FlattenedEdgeAttr | null = null
    for (const a of attrs) {
      if (a.globalEndIndex < shapeIndex) continue
      if (a.globalBeginIndex > maneuverBeginIndex) break
      const hasMultiLane = (Array.isArray(a.tl) && a.tl.length >= 2) || (a.lc != null && a.lc >= 2)
      if (hasMultiLane) {
        candidate = a
      }
    }
    return candidate ?? fallbackEdge
  }

  function announce(text: string): void {
    if (!settings.voiceEnabled || !text) return
    speak(text, 'fr-FR')
  }

  async function tryReroute(coords: Coordinates): Promise<void> {
    if (!navStore.activeTripId || navStore.rerouting || !navigator.onLine) return
    const now = Date.now()
    if (now - lastRerouteAt < 15000) return
    lastRerouteAt = now
    navStore.rerouting = true
    announce('Vous avez quitté l’itinéraire. Recalcul en cours.')
    try {
      const updated = await tripsApi.reroute(
        navStore.activeTripId,
        coords.latitude,
        coords.longitude,
      )
      loadBundle(updated)
      navStore.offRoute = false
      offRouteCount = 0
      settings.notify('Itinéraire recalculé.', 'info')
    } catch {
      settings.notify('Impossible de recalculer hors-ligne.', 'warning')
    } finally {
      navStore.rerouting = false
    }
  }

  function processFix(coords: Coordinates): void {
    navStore.currentPosition = coords
    if (routeCoords.value.length < 2) return

    const snap = snapToPolyline(
      coords.latitude,
      coords.longitude,
      routeCoords.value,
      lastSnapIndex,
    )
    lastSnapIndex = snap.index
    navStore.currentSpeedKmh =
      coords.speed != null && !Number.isNaN(coords.speed) && coords.speed >= 0
        ? Math.round(coords.speed * 3.6)
        : 0

    // Off-route detection (> 50m for 3 consecutive fixes)
    if (!navStore.isSimulating && snap.distanceMeters > 50) {
      offRouteCount += 1
      if (offRouteCount >= 3) {
        navStore.offRoute = true
        void tryReroute(coords)
      }
    } else {
      offRouteCount = 0
      navStore.offRoute = false
    }

    const traveledMeters = cumDist.value[snap.index] ?? 0
    const totalMeters = cumDist.value[cumDist.value.length - 1] ?? totalDistanceMeters.value
    const remaining = Math.max(0, totalMeters - traveledMeters)
    navStore.remainingDistanceMeters = remaining

    const avgSpeedMs =
      totalDurationSeconds.value > 0 && totalMeters > 0
        ? totalMeters / totalDurationSeconds.value
        : transportMode.value === 'bike'
          ? 4.2
          : 13.8
    const currentSpeedMs = coords.speed && coords.speed > 1.5 ? coords.speed : avgSpeedMs
    navStore.remainingDurationSeconds = remaining / Math.max(1.5, currentSpeedMs)

    // Determine next upcoming maneuver
    let activeIdx = 0
    for (let i = 0; i < maneuvers.value.length; i++) {
      if (maneuvers.value[i].globalBeginIndex > snap.index) {
        activeIdx = i
        break
      }
      activeIdx = i
    }
    const nextManeuver = maneuvers.value[activeIdx] ?? null
    const currentEdge = findEdgeAtShapeIndex(snap.index)
    let distToMan = navStore.distanceToNextManeuver
    if (nextManeuver) {
      navStore.currentManeuver = nextManeuver
      const targetVertex = Math.min(
        nextManeuver.globalBeginIndex,
        cumDist.value.length - 1,
      )
      distToMan = Math.max(0, (cumDist.value[targetVertex] ?? 0) - traveledMeters)
      navStore.distanceToNextManeuver = distToMan

      const thresholds = thresholdsForMode(transportMode.value)
      for (const th of thresholds) {
        const key = `${activeIdx}:${th}`
        if (distToMan <= th && distToMan > 0 && !announcedThresholds.has(key)) {
          announcedThresholds.add(key)
          const phrase =
            nextManeuver.verbal_pre_transition_instruction || nextManeuver.instruction
          if (phrase) {
            const prefix =
              th >= 1000
                ? `Dans ${(th / 1000).toFixed(0)} kilomètre, `
                : `Dans ${th} mètres, `
            announce(th <= 60 ? phrase : `${prefix}${phrase}`)
          }
          break
        }
      }
    }

    navStore.speedLimitKmh = resolveSpeedLimitKmh(currentEdge, nextManeuver, transportMode.value)
    const laneEdge =
      nextManeuver && distToMan <= 450
        ? findLaneEdgeAhead(snap.index, nextManeuver.globalBeginIndex, currentEdge)
        : currentEdge
    navStore.activeLanes = computeLaneGuidance(laneEdge, nextManeuver, distToMan)

    // Check intermediate stop arrivals (< 40m)
    for (const stop of stops.value) {
      if (visitedStopIds.has(stop.id)) continue
      const d = haversineMeters(coords.latitude, coords.longitude, stop.latitude, stop.longitude)
      if (d < 40) {
        visitedStopIds.add(stop.id)
        const isLast = stop.position === stops.value[stops.value.length - 1]?.position
        if (isLast && remaining < 80) {
          navStore.arrivedDestination = true
          announce(`Vous êtes arrivé à destination : ${stop.name}.`)
        } else {
          navStore.arrivedStop = stop
          announce(`Étape atteinte : ${stop.name}.`)
        }
        break
      }
    }

    // Final arrival by remaining distance
    if (!navStore.arrivedDestination && remaining < 35 && traveledMeters > 100) {
      navStore.arrivedDestination = true
      announce('Vous êtes arrivé à destination.')
    }
  }

  async function startLive(): Promise<void> {
    stopSimulation()
    gpsError.value = null
    navStore.isNavigating = true
    navStore.isSimulating = false
    navStore.isPaused = false
    await setKeepScreenOn(true)

    if (maneuvers.value[0]?.verbal_pre_transition_instruction) {
      announce(maneuvers.value[0].verbal_pre_transition_instruction)
    }

    await gps.watchPosition(
      (coords) => {
        if (!navStore.isPaused) {
          processFix(coords)
        }
      },
      (msg) => {
        gpsError.value = msg
      },
    )
  }

  function interpolateAtDistance(distanceMeters: number): Coordinates | null {
    const coords = routeCoords.value
    const dists = cumDist.value
    if (coords.length < 2) return null

    const total = dists[dists.length - 1]
    const clamped = Math.max(0, Math.min(total, distanceMeters))

    let idx = 0
    while (idx < dists.length - 2 && dists[idx + 1] < clamped) {
      idx++
    }
    const segLen = Math.max(0.001, dists[idx + 1] - dists[idx])
    const t = (clamped - dists[idx]) / segLen
    const [lng1, lat1] = coords[idx]
    const [lng2, lat2] = coords[idx + 1]
    const lat = lat1 + (lat2 - lat1) * t
    const lng = lng1 + (lng2 - lng1) * t
    const heading = bearingDegrees(lat1, lng1, lat2, lng2)
    const edge = findEdgeAtShapeIndex(idx)
    const simSpeedMs =
      transportMode.value === 'bike'
        ? 5
        : edge?.sl && edge.sl > 0
          ? edge.sl / 3.6
          : edge?.sp && edge.sp > 0
            ? edge.sp / 3.6
            : 14

    return {
      latitude: lat,
      longitude: lng,
      heading,
      speed: simSpeedMs,
      accuracy: 5,
      timestamp: Date.now(),
    }
  }

  async function startSimulation(): Promise<void> {
    await gps.clearWatch()
    stopSimulation()
    if (routeCoords.value.length < 2) return

    navStore.isNavigating = true
    navStore.isSimulating = true
    navStore.isPaused = false
    navStore.arrivedDestination = false
    navStore.arrivedStop = null
    announcedThresholds = new Set()
    visitedStopIds = new Set()
    simDistanceMeters = 0
    lastSnapIndex = 0
    await setKeepScreenOn(true)

    const initial = interpolateAtDistance(0)
    if (initial) processFix(initial)

    const tickMs = 500
    simTimer = window.setInterval(() => {
      if (navStore.isPaused) return
      const baseSpeedMs = transportMode.value === 'bike' ? 5 : 14
      simDistanceMeters += baseSpeedMs * navStore.simulationSpeed * (tickMs / 1000)
      const total = cumDist.value[cumDist.value.length - 1] ?? 0
      if (simDistanceMeters >= total) {
        const endPt = interpolateAtDistance(total)
        if (endPt) processFix(endPt)
        navStore.arrivedDestination = true
        stopSimulation()
        return
      }
      const next = interpolateAtDistance(simDistanceMeters)
      if (next) processFix(next)
    }, tickMs)
  }

  function stopSimulation(): void {
    if (simTimer !== null) {
      clearInterval(simTimer)
      simTimer = null
    }
  }

  function togglePause(): void {
    navStore.isPaused = !navStore.isPaused
  }

  function setSpeed(speed: 1 | 5 | 10): void {
    navStore.simulationSpeed = speed
  }

  function dismissStopArrival(): void {
    navStore.arrivedStop = null
  }

  async function stop(): Promise<void> {
    stopSimulation()
    stopSpeaking()
    await gps.clearWatch()
    await setKeepScreenOn(false)
    navStore.reset()
  }

  onUnmounted(() => {
    void stop()
  })

  return {
    routeCoords,
    stops,
    maneuvers,
    gpsError,
    currentLegProgress,
    loadBundle,
    startLive,
    startSimulation,
    togglePause,
    setSpeed,
    dismissStopArrival,
    stop,
  }
}
