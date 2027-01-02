import { computed, onUnmounted, ref } from 'vue'
import { tripsApi } from '@/api/trips'
import { setKeepScreenOn, speak, stopSpeaking } from '@/native/android'
import { useGps } from '@/composables/useGps'
import { useNavigationStore } from '@/stores/navigation'
import { useSettingsStore } from '@/stores/settings'
import type {
  Coordinates,
  NavigationBundle,
  TrafficControlPoint,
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
  sliceRemainingLegCoords,
  snapToPolyline,
  type SnapResult,
} from '@/utils/polyline'
import {
  computeLaneGuidance,
  resolveSpeedLimitKmh,
  type FlattenedEdgeAttr,
} from '@/utils/laneGuidance'

interface RouteLegRange {
  legIndex: number
  startIndex: number
  endIndex: number
  stopId: number | null
}

interface FlattenedManeuver extends ValhallaManeuver {
  legIndex: number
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

export interface UseNavigationOptions {
  customReroute?: (coords: Coordinates, remainingStops: TripStop[]) => Promise<Partial<NavigationBundle>>
  onPositionFix?: (coords: Coordinates) => void
}

export function useNavigation(options?: UseNavigationOptions) {
  const navStore = useNavigationStore()
  const settings = useSettingsStore()
  const gps = useGps()

  const routeCoords = ref<[number, number][]>([])
  const displayedRouteCoords = ref<[number, number][]>([])
  const legRanges = ref<RouteLegRange[]>([])
  const currentLegIndex = ref(0)
  const lastOnRouteSnap = ref<SnapResult | null>(null)
  const trafficControls = ref<TrafficControlPoint[]>([])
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

  const visibleStops = computed<TripStop[]>(() => {
    const activeLeg = legRanges.value[currentLegIndex.value]
    if (!activeLeg || activeLeg.stopId == null) return []
    return stops.value.filter((s) => s.id === activeLeg.stopId)
  })

  const displayedTrafficControls = computed<TrafficControlPoint[]>(() => {
    const legIdx = currentLegIndex.value
    const minShapeIdx = lastOnRouteSnap.value ? lastOnRouteSnap.value.segmentIndex : -1
    return trafficControls.value.filter(
      (tc) => tc.legIndex === legIdx && tc.globalShapeIndex >= minShapeIdx,
    )
  })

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

  function distanceAtSnap(snap: SnapResult): number {
    const seg = snap.segmentIndex
    const d0 = cumDist.value[seg] ?? 0
    const d1 = cumDist.value[seg + 1] ?? d0
    return d0 + snap.t * (d1 - d0)
  }

  function buildFallbackLegRanges(
    flatCoords: [number, number][],
    sortedStops: TripStop[],
  ): RouteLegRange[] {
    if (flatCoords.length === 0) return []
    const lastIdx = flatCoords.length - 1
    if (sortedStops.length === 0 || flatCoords.length < 2) {
      return [{ legIndex: 0, startIndex: 0, endIndex: lastIdx, stopId: null }]
    }

    const ranges: RouteLegRange[] = []
    let cursor = 0
    for (const stop of sortedStops) {
      if (cursor >= lastIdx) break
      const snap = snapToPolyline(
        stop.latitude,
        stop.longitude,
        flatCoords,
        cursor,
        lastIdx - cursor,
        cursor,
        lastIdx,
      )
      const splitIdx = Math.max(cursor, Math.min(lastIdx, snap.index))
      ranges.push({
        legIndex: ranges.length,
        startIndex: cursor,
        endIndex: splitIdx,
        stopId: stop.id,
      })
      cursor = splitIdx
    }
    if (cursor < lastIdx) {
      ranges.push({
        legIndex: ranges.length,
        startIndex: cursor,
        endIndex: lastIdx,
        stopId: null,
      })
    }
    return ranges
  }

  function loadBundle(bundle: NavigationBundle): void {
    navStore.activeTripId = bundle.trip_id
    transportMode.value = bundle.transport_mode
    stops.value = [...(bundle.stops ?? [])].sort((a, b) => a.position - b.position)
    announcedThresholds = new Set()
    visitedStopIds = new Set()
    offRouteCount = 0

    const valhalla = parseValhalla(bundle.valhalla_response)
    const flatCoords: [number, number][] = []
    const flatManeuvers: FlattenedManeuver[] = []
    const flatEdges: FlattenedEdgeAttr[] = []
    const flatControls: TrafficControlPoint[] = []
    const ranges: RouteLegRange[] = []

    if (valhalla?.trip?.legs?.length) {
      const unitScale = valhalla.trip.units === 'miles' ? 1609.344 : 1000
      for (let legIdx = 0; legIdx < valhalla.trip.legs.length; legIdx++) {
        const leg = valhalla.trip.legs[legIdx]
        const legCoords = leg.shape ? decodePolyline6(leg.shape) : []
        const offset = flatCoords.length
        for (const c of legCoords) {
          flatCoords.push(c)
        }
        const legEndIndex = legCoords.length > 0 ? offset + legCoords.length - 1 : offset
        ranges.push({
          legIndex: legIdx,
          startIndex: offset,
          endIndex: legEndIndex,
          stopId: stops.value[legIdx]?.id ?? null,
        })
        for (const m of leg.maneuvers ?? []) {
          flatManeuvers.push({
            ...m,
            legIndex: legIdx,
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
        for (const tc of leg.tm_traffic_controls ?? []) {
          if (tc && (tc.k === 'stop' || tc.k === 'signal')) {
            flatControls.push({
              kind: tc.k,
              latitude: tc.lat,
              longitude: tc.lng,
              legIndex: legIdx,
              globalShapeIndex: offset + tc.i,
            })
          }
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

    const finalRanges =
      ranges.length > 0 ? ranges : buildFallbackLegRanges(flatCoords, stops.value)

    routeCoords.value = flatCoords
    legRanges.value = finalRanges
    trafficControls.value = flatControls
    cumDist.value = cumulativeDistances(flatCoords)
    maneuvers.value = flatManeuvers
    edgeAttrs.value = flatEdges
    totalDistanceMeters.value =
      bundle.total_distance_meters || cumDist.value[cumDist.value.length - 1] || 0
    totalDurationSeconds.value = bundle.total_duration_seconds || 0

    currentLegIndex.value = 0
    navStore.currentLegIndex = 0
    navStore.totalLegs = finalRanges.length
    lastOnRouteSnap.value = null
    lastSnapIndex = finalRanges[0]?.startIndex ?? 0

    const firstLeg = finalRanges[0]
    displayedRouteCoords.value = firstLeg
      ? sliceRemainingLegCoords(flatCoords, firstLeg.startIndex, firstLeg.endIndex, null)
      : []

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
    if ((!navStore.activeTripId && !options?.customReroute) || navStore.rerouting || !navigator.onLine) return
    const now = Date.now()
    if (now - lastRerouteAt < 15000) return
    lastRerouteAt = now
    navStore.rerouting = true
    announce('Vous avez quitté l’itinéraire. Recalcul en cours.')
    try {
      const remainingStops = stops.value.filter((s) => !visitedStopIds.has(s.id))
      const updated = options?.customReroute
        ? await options.customReroute(coords, remainingStops)
        : await tripsApi.reroute(
            navStore.activeTripId!,
            coords.latitude,
            coords.longitude,
            remainingStops.map((s) => s.id),
          )
      loadBundle({
        trip_id: navStore.activeTripId ?? 0,
        title: '',
        transport_mode: transportMode.value,
        stops: updated.stops ?? remainingStops,
        valhalla_response: updated.valhalla_response ?? null,
        route_geojson: updated.route_geojson ?? null,
        total_distance_meters: updated.total_distance_meters ?? 0,
        total_duration_seconds: updated.total_duration_seconds ?? 0,
      })
      navStore.offRoute = false
      offRouteCount = 0
      settings.notify('Itinéraire recalculé.', 'info')
    } catch {
      settings.notify('Impossible de recalculer hors-ligne.', 'warning')
    } finally {
      navStore.rerouting = false
    }
  }

  function advanceToNextLeg(triggerStopModal: boolean): boolean {
    if (currentLegIndex.value >= legRanges.value.length - 1) return false
    const finishedLeg = legRanges.value[currentLegIndex.value]
    if (finishedLeg && finishedLeg.stopId != null) {
      const stop = stops.value.find((s) => s.id === finishedLeg.stopId)
      if (stop && !visitedStopIds.has(stop.id)) {
        visitedStopIds.add(stop.id)
        if (triggerStopModal) {
          navStore.arrivedStop = stop
          announce(`Étape atteinte : ${stop.name}.`)
        }
      }
    }
    const nextIdx = currentLegIndex.value + 1
    currentLegIndex.value = nextIdx
    navStore.currentLegIndex = nextIdx
    const nextLeg = legRanges.value[nextIdx]
    lastSnapIndex = nextLeg?.startIndex ?? 0
    lastOnRouteSnap.value = null
    return true
  }

  function processFix(coords: Coordinates): void {
    navStore.currentPosition = coords
    options?.onPositionFix?.(coords)
    if (routeCoords.value.length < 2 || legRanges.value.length === 0) return

    let activeLeg = legRanges.value[currentLegIndex.value] ?? legRanges.value[0]
    let snap = snapToPolyline(
      coords.latitude,
      coords.longitude,
      routeCoords.value,
      lastSnapIndex,
      60,
      activeLeg.startIndex,
      activeLeg.endIndex,
    )
    let traveledMeters = distanceAtSnap(snap)

    // Advance leg-by-leg as soon as the current stage stop or leg end is reached
    let guard = 0
    while (currentLegIndex.value < legRanges.value.length - 1 && guard < legRanges.value.length) {
      guard += 1
      activeLeg = legRanges.value[currentLegIndex.value]
      const legStartDist = cumDist.value[activeLeg.startIndex] ?? 0
      const legEndDist = cumDist.value[activeLeg.endIndex] ?? legStartDist
      const legTraveled = Math.max(0, traveledMeters - legStartDist)
      const legRemaining = Math.max(0, legEndDist - traveledMeters)
      const targetStop =
        activeLeg.stopId != null
          ? stops.value.find((s) => s.id === activeLeg.stopId)
          : undefined
      const nearStop = targetStop
        ? haversineMeters(coords.latitude, coords.longitude, targetStop.latitude, targetStop.longitude) < 40
        : false
      const reachedLegEnd =
        legRemaining < 35 && (legTraveled > 20 || legEndDist - legStartDist <= 50)
      const simCrossedLegEnd = navStore.isSimulating && simDistanceMeters >= legEndDist

      if (!nearStop && !reachedLegEnd && !simCrossedLegEnd) {
        break
      }

      if (!advanceToNextLeg(true)) break
      activeLeg = legRanges.value[currentLegIndex.value]
      snap = snapToPolyline(
        coords.latitude,
        coords.longitude,
        routeCoords.value,
        activeLeg.startIndex,
        60,
        activeLeg.startIndex,
        activeLeg.endIndex,
      )
      traveledMeters = distanceAtSnap(snap)
    }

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
      lastOnRouteSnap.value = snap
    }

    displayedRouteCoords.value = sliceRemainingLegCoords(
      routeCoords.value,
      activeLeg.startIndex,
      activeLeg.endIndex,
      lastOnRouteSnap.value,
    )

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

    // Determine next upcoming maneuver within the active leg
    let activeManIdx = -1
    let lastLegManIdx = -1
    for (let i = 0; i < maneuvers.value.length; i++) {
      const m = maneuvers.value[i]
      if (m.legIndex !== currentLegIndex.value) continue
      lastLegManIdx = i
      if (m.globalBeginIndex > snap.index) {
        activeManIdx = i
        break
      }
    }
    const activeIdx = activeManIdx >= 0 ? activeManIdx : lastLegManIdx
    const nextManeuver = activeIdx >= 0 ? maneuvers.value[activeIdx] : null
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

    // Final arrival check on the last leg
    const onLastLeg = currentLegIndex.value === legRanges.value.length - 1
    if (onLastLeg && !navStore.arrivedDestination) {
      if (activeLeg.stopId != null) {
        const finalStop = stops.value.find((s) => s.id === activeLeg.stopId)
        if (
          finalStop &&
          !visitedStopIds.has(finalStop.id) &&
          haversineMeters(coords.latitude, coords.longitude, finalStop.latitude, finalStop.longitude) < 40 &&
          remaining < 80
        ) {
          visitedStopIds.add(finalStop.id)
          navStore.arrivedDestination = true
          announce(`Vous êtes arrivé à destination : ${finalStop.name}.`)
        }
      }
      if (!navStore.arrivedDestination && remaining < 35 && traveledMeters > 100) {
        navStore.arrivedDestination = true
        announce('Vous êtes arrivé à destination.')
      }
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
      { activeIntervalMs: 1000, batterySaverIntervalMs: 4000, backgroundIntervalMs: 15000 },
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
    currentLegIndex.value = 0
    navStore.currentLegIndex = 0
    lastOnRouteSnap.value = null
    lastSnapIndex = legRanges.value[0]?.startIndex ?? 0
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
    displayedRouteCoords,
    stops,
    visibleStops,
    displayedTrafficControls,
    currentLegIndex,
    maneuvers,
    gpsError,
    currentLegProgress,
    loadBundle,
    startLive,
    startSimulation,
    processExternalFix: processFix,
    togglePause,
    setSpeed,
    dismissStopArrival,
    stop,
  }
}
