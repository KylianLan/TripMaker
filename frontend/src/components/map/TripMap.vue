<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { Map as MaplibreMap, Marker, Popup } from 'maplibre-gl'
import { LocateFixed, Minus, Plus, Route } from 'lucide-vue-next'
import {
  computeRouteBounds,
  maplibregl,
  polygonCentroid,
  resolveMapStyle,
} from '@/composables/useMapLibre'
import { useGps } from '@/composables/useGps'
import { useCompass } from '@/composables/useCompass'
import { useSettingsStore } from '@/stores/settings'
import { AVOID_REASON_COLORS, AVOID_REASON_LABELS } from '@/utils/format'
import { isFeatureTunnelOrUnderpass } from '@/utils/sunAndTunnel'
import type { AvoidReasonCategory, AvoidZone, Coordinates, GeoJsonLineString, TripStop } from '@/types'

const props = withDefaults(
  defineProps<{
    routeCoords?: [number, number][]
    routeGeoJson?: GeoJsonLineString | string | null
    stops?: TripStop[]
    avoidZones?: AvoidZone[]
    dark?: boolean
    offlineTilesBuffer?: ArrayBuffer | null
    offlineSourceKey?: string
    drawingMode?: boolean
    draftVertices?: [number, number][]
    draftColor?: string
    userPosition?: Coordinates | null
    locateUser?: boolean
    followUser?: boolean
    hideLocateButton?: boolean
    interactive?: boolean
    height?: string
  }>(),
  {
    routeCoords: () => [],
    routeGeoJson: null,
    stops: () => [],
    avoidZones: () => [],
    dark: false,
    offlineTilesBuffer: null,
    offlineSourceKey: undefined,
    drawingMode: false,
    draftVertices: () => [],
    draftColor: '#b83227',
    userPosition: null,
    locateUser: true,
    followUser: false,
    hideLocateButton: false,
    interactive: true,
    height: '320px',
  },
)

const emit = defineEmits<{
  mapClick: [lngLat: [number, number]]
  stopClick: [stop: TripStop]
  followingChange: [following: boolean]
  tunnelChange: [inTunnel: boolean]
}>()

const containerRef = ref<HTMLDivElement | null>(null)
const mapReady = ref(false)
const mapBearing = ref(0)
const internalPosition = ref<Coordinates | null>(null)
const following = ref(props.followUser)
const locating = ref(false)

const gps = useGps()
const compass = useCompass()
const settings = useSettingsStore()

const effectivePosition = computed<Coordinates | null>(
  () => props.userPosition ?? internalPosition.value,
)

const hasRouteContent = computed(
  () => extractLineCoords().length >= 2 || (props.stops?.length ?? 0) > 0,
)

let map: MaplibreMap | null = null
let cleanupStyle: (() => void) | null = null
let stopMarkers: Marker[] = []
let zonePopup: Popup | null = null
let userMarker: Marker | null = null
let hasFittedInitial = false
let hasCenteredOnUser = false
let hasFollowedOnce = false
let isInTunnel = false
let tunnelExitTimer: number | null = null
let activeDark = props.dark
let smoothedAutoZoom: number | null = null
let manualZoomUntil = 0

function computeSpeedAdaptiveZoom(speedMs?: number | null): number {
  const kmh = speedMs != null && !Number.isNaN(speedMs) && speedMs >= 0 ? speedMs * 3.6 : 0
  if (kmh <= 15) return 17.2
  if (kmh <= 50) return 17.2 - ((kmh - 15) / 35) * (17.2 - 16.2)
  if (kmh <= 80) return 16.2 - ((kmh - 50) / 30) * (16.2 - 15.4)
  if (kmh <= 110) return 15.4 - ((kmh - 80) / 30) * (15.4 - 14.6)
  if (kmh <= 130) return 14.6 - ((kmh - 110) / 20) * (14.6 - 14.0)
  return 14.0
}

function scaleLineWidth(val: unknown, factor: number): unknown {
  if (typeof val === 'number') return Number((val * factor).toFixed(2))
  if (Array.isArray(val) && val.length >= 4 && val[0] === 'interpolate') {
    const out: unknown[] = [val[0], val[1], val[2]]
    for (let i = 3; i < val.length; i += 2) {
      out.push(val[i])
      if (i + 1 < val.length) {
        out.push(scaleLineWidth(val[i + 1], factor))
      }
    }
    return out
  }
  if (Array.isArray(val) && val[0] === 'step' && val.length >= 4) {
    const out: unknown[] = [val[0], val[1], scaleLineWidth(val[2], factor)]
    for (let i = 3; i < val.length; i += 2) {
      out.push(val[i])
      if (i + 1 < val.length) {
        out.push(scaleLineWidth(val[i + 1], factor))
      }
    }
    return out
  }
  if (val && typeof val === 'object' && 'stops' in (val as Record<string, unknown>)) {
    const obj = val as Record<string, unknown>
    if (Array.isArray(obj.stops)) {
      return {
        ...obj,
        stops: obj.stops.map((s) =>
          Array.isArray(s) && s.length === 2 && typeof s[1] === 'number'
            ? [s[0], Number((s[1] * factor).toFixed(2))]
            : s,
        ),
      }
    }
  }
  return val
}

const ROAD_LAYER_INCLUDE =
  /road|highway|street|motorway|trunk|primary|secondary|tertiary|minor|service|link|bridge|tunnel|transportation/i
const ROAD_LAYER_EXCLUDE =
  /^tm-|rail|ferry|boundary|admin|water|river|contour|aeroway|path|footway|cycleway/i

function widenRoadLayers(m: MaplibreMap): void {
  const factor = props.followUser ? 1.4 : 1.15
  const layers = m.getStyle()?.layers ?? []
  for (const layer of layers) {
    if (layer.type !== 'line') continue
    if (!ROAD_LAYER_INCLUDE.test(layer.id) || ROAD_LAYER_EXCLUDE.test(layer.id)) continue
    try {
      const current = m.getPaintProperty(layer.id, 'line-width')
      if (current == null) continue
      const scaled = scaleLineWidth(current, factor)
      if (scaled !== current) {
        m.setPaintProperty(layer.id, 'line-width', scaled as never)
      }
    } catch {
      // Ignore layers whose expressions cannot be scaled cleanly
    }
  }
}

function extractLineCoords(): [number, number][] {
  if (props.routeCoords && props.routeCoords.length > 0) return props.routeCoords
  if (props.routeGeoJson) {
    try {
      const geo =
        typeof props.routeGeoJson === 'string'
          ? (JSON.parse(props.routeGeoJson) as GeoJsonLineString)
          : props.routeGeoJson
      if (Array.isArray(geo?.coordinates)) {
        return geo.coordinates.map((c) => [Number(c[0]), Number(c[1])])
      }
    } catch {
      return []
    }
  }
  return []
}

function updateRouteLayer(): void {
  if (!map || !mapReady.value) return
  const coords = extractLineCoords()
  const geojson = {
    type: 'FeatureCollection' as const,
    features:
      coords.length >= 2
        ? [
            {
              type: 'Feature' as const,
              properties: {},
              geometry: { type: 'LineString' as const, coordinates: coords },
            },
          ]
        : [],
  }

  const existing = map.getSource('tm-route') as maplibregl.GeoJSONSource | undefined
  if (existing) {
    existing.setData(geojson)
  } else {
    map.addSource('tm-route', { type: 'geojson', data: geojson })
    map.addLayer({
      id: 'tm-route-casing',
      type: 'line',
      source: 'tm-route',
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: {
        'line-color': props.dark ? '#12110f' : '#fdfbf7',
        'line-width': props.followUser
          ? ['interpolate', ['linear'], ['zoom'], 10, 9, 14, 15, 17, 22]
          : props.dark
            ? 9
            : 8,
        'line-opacity': 0.9,
      },
    })
    map.addLayer({
      id: 'tm-route-line',
      type: 'line',
      source: 'tm-route',
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: {
        'line-color': props.dark ? '#4fb384' : '#1f5c43',
        'line-width': props.followUser
          ? ['interpolate', ['linear'], ['zoom'], 10, 5.5, 14, 10, 17, 15]
          : props.dark
            ? 5
            : 4,
      },
    })
  }
}

function updateStopMarkers(): void {
  for (const m of stopMarkers) m.remove()
  stopMarkers = []
  if (!map) return

  for (const stop of props.stops ?? []) {
    const el = document.createElement('button')
    el.type = 'button'
    el.className = props.dark ? 'tm-stop-pin tm-stop-pin-dark' : 'tm-stop-pin'
    el.textContent = String(stop.position)
    el.title = stop.name
    el.addEventListener('click', (e) => {
      e.stopPropagation()
      emit('stopClick', stop)
    })

    const marker = new maplibregl.Marker({ element: el, anchor: 'center' })
      .setLngLat([stop.longitude, stop.latitude])
      .addTo(map)
    stopMarkers.push(marker)
  }
}

function updateAvoidZonesLayer(): void {
  if (!map || !mapReady.value) return
  const features = (props.avoidZones ?? []).map((zone) => {
    const reason = (zone.reason_category ?? 'other') as AvoidReasonCategory
    return {
      type: 'Feature' as const,
      properties: {
        id: zone.id,
        label: zone.label || AVOID_REASON_LABELS[reason],
        reason_label: AVOID_REASON_LABELS[reason],
        reason_details: zone.reason_details ?? '',
        color: AVOID_REASON_COLORS[reason] ?? '#b83227',
      },
      geometry: zone.polygon_geojson,
    }
  })

  const fc = { type: 'FeatureCollection' as const, features }
  const existing = map.getSource('tm-avoid-zones') as maplibregl.GeoJSONSource | undefined
  if (existing) {
    existing.setData(fc)
  } else {
    map.addSource('tm-avoid-zones', { type: 'geojson', data: fc })
    map.addLayer({
      id: 'tm-avoid-zones-fill',
      type: 'fill',
      source: 'tm-avoid-zones',
      paint: {
        'fill-color': ['get', 'color'],
        'fill-opacity': 0.22,
      },
    })
    map.addLayer({
      id: 'tm-avoid-zones-outline',
      type: 'line',
      source: 'tm-avoid-zones',
      paint: {
        'line-color': ['get', 'color'],
        'line-width': 2,
        'line-dasharray': [2, 2],
      },
    })

    map.on('click', 'tm-avoid-zones-fill', (e) => {
      if (props.drawingMode) return
      const feature = e.features?.[0]
      if (!feature || !map) return
      const p = feature.properties ?? {}
      const html = `
        <div style="min-width:160px;">
          <div style="font-weight:600;margin-bottom:2px;">${escapeHtml(String(p.label ?? 'Zone évitée'))}</div>
          <div style="font-size:12px;color:#5e554a;margin-bottom:${p.reason_details ? '4px' : '0'};">${escapeHtml(String(p.reason_label ?? ''))}</div>
          ${p.reason_details ? `<div style="font-size:12px;color:#1f1b16;">${escapeHtml(String(p.reason_details))}</div>` : ''}
        </div>
      `
      if (zonePopup) zonePopup.remove()
      const zone = props.avoidZones?.find((z) => z.id === Number(p.id))
      const center = zone ? polygonCentroid(zone.polygon_geojson) : [e.lngLat.lng, e.lngLat.lat]
      zonePopup = new maplibregl.Popup({ closeButton: false, offset: 8 })
        .setLngLat(center as [number, number])
        .setHTML(html)
        .addTo(map)
    })
  }
}

function escapeHtml(input: string): string {
  return input
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function updateDraftPolygon(): void {
  if (!map || !mapReady.value) return
  const verts = props.draftVertices ?? []
  const features: Array<{
    type: 'Feature'
    properties: { kind: string }
    geometry:
      | { type: 'Polygon'; coordinates: number[][][] }
      | { type: 'LineString'; coordinates: number[][] }
      | { type: 'Point'; coordinates: number[] }
  }> = []

  if (verts.length >= 3) {
    features.push({
      type: 'Feature',
      properties: { kind: 'poly' },
      geometry: {
        type: 'Polygon',
        coordinates: [[...verts, verts[0]]],
      },
    })
  } else if (verts.length === 2) {
    features.push({
      type: 'Feature',
      properties: { kind: 'line' },
      geometry: {
        type: 'LineString',
        coordinates: verts,
      },
    })
  }

  for (const v of verts) {
    features.push({
      type: 'Feature',
      properties: { kind: 'vertex' },
      geometry: { type: 'Point', coordinates: v },
    })
  }

  const fc = { type: 'FeatureCollection' as const, features }
  const existing = map.getSource('tm-draft-zone') as maplibregl.GeoJSONSource | undefined
  if (existing) {
    existing.setData(fc)
    map.setPaintProperty('tm-draft-fill', 'fill-color', props.draftColor)
    map.setPaintProperty('tm-draft-line', 'line-color', props.draftColor)
    map.setPaintProperty('tm-draft-points', 'circle-stroke-color', props.draftColor)
  } else {
    map.addSource('tm-draft-zone', { type: 'geojson', data: fc })
    map.addLayer({
      id: 'tm-draft-fill',
      type: 'fill',
      source: 'tm-draft-zone',
      filter: ['==', ['get', 'kind'], 'poly'],
      paint: {
        'fill-color': props.draftColor,
        'fill-opacity': 0.25,
      },
    })
    map.addLayer({
      id: 'tm-draft-line',
      type: 'line',
      source: 'tm-draft-zone',
      filter: ['in', ['get', 'kind'], ['literal', ['poly', 'line']]],
      paint: {
        'line-color': props.draftColor,
        'line-width': 2.5,
      },
    })
    map.addLayer({
      id: 'tm-draft-points',
      type: 'circle',
      source: 'tm-draft-zone',
      filter: ['==', ['get', 'kind'], 'vertex'],
      paint: {
        'circle-radius': 6,
        'circle-color': '#fdfbf7',
        'circle-stroke-width': 2.5,
        'circle-stroke-color': props.draftColor,
      },
    })
  }
}

function resolveEffectiveHeading(pos: Coordinates | null): number | null {
  if (!pos) return null
  const gpsHeadingValid = pos.heading != null && !Number.isNaN(pos.heading)
  const isMoving = pos.speed != null && !Number.isNaN(pos.speed) && pos.speed >= 1.2
  if (isMoving && gpsHeadingValid) {
    return pos.heading as number
  }
  if (compass.heading.value != null && !Number.isNaN(compass.heading.value)) {
    return compass.heading.value
  }
  if (gpsHeadingValid && pos.heading !== 0) {
    return pos.heading as number
  }
  return null
}

function updateUserCone(): void {
  if (!map || !userMarker) return
  const cone = userMarker.getElement().querySelector('.tm-user-cone') as HTMLElement | null
  if (!cone) return
  const effHeading = resolveEffectiveHeading(effectivePosition.value)
  if (effHeading != null) {
    cone.style.display = 'block'
    cone.style.transform = `rotate(${effHeading - map.getBearing()}deg)`
  } else {
    cone.style.display = 'none'
  }
}

function checkTunnelAtPosition(pos: Coordinates): void {
  if (!map || !mapReady.value || !props.followUser) return
  try {
    const pt = map.project([pos.longitude, pos.latitude])
    const box: [[number, number], [number, number]] = [
      [pt.x - 7, pt.y - 7],
      [pt.x + 7, pt.y + 7],
    ]
    const features = map.queryRenderedFeatures(box)
    const detected = features.some((f) =>
      isFeatureTunnelOrUnderpass(f.layer?.id ?? '', f.properties as Record<string, unknown> | undefined),
    )

    if (detected) {
      if (tunnelExitTimer !== null) {
        clearTimeout(tunnelExitTimer)
        tunnelExitTimer = null
      }
      if (!isInTunnel) {
        isInTunnel = true
        emit('tunnelChange', true)
      }
    } else if (isInTunnel && tunnelExitTimer === null) {
      tunnelExitTimer = window.setTimeout(() => {
        tunnelExitTimer = null
        isInTunnel = false
        emit('tunnelChange', false)
      }, 2000)
    }
  } catch {
    // ignore queryRenderedFeatures errors during style transitions
  }
}

function resetNorth(): void {
  if (!map) return
  map.easeTo({ bearing: 0, pitch: 0, duration: 350 })
}

function updateUserPuck(): void {
  const pos = effectivePosition.value
  if (!map || !pos) {
    if (userMarker) {
      userMarker.remove()
      userMarker = null
    }
    return
  }

  const { latitude, longitude, heading, speed } = pos
  if (!userMarker) {
    const el = document.createElement('div')
    el.className = 'tm-user-puck'
    el.innerHTML = '<div class="tm-user-cone"></div><div class="tm-user-dot"></div>'
    userMarker = new maplibregl.Marker({ element: el, anchor: 'center' })
      .setLngLat([longitude, latitude])
      .addTo(map)
  } else {
    userMarker.setLngLat([longitude, latitude])
  }

  updateUserCone()
  checkTunnelAtPosition(pos)

  if (following.value && props.followUser) {
    const isMoving = speed != null && !Number.isNaN(speed) && speed >= 1.2
    const nextBearing =
      isMoving && heading != null && !Number.isNaN(heading) ? heading : map.getBearing()
    const targetZoom = computeSpeedAdaptiveZoom(speed)
    smoothedAutoZoom =
      smoothedAutoZoom == null ? targetZoom : smoothedAutoZoom * 0.75 + targetZoom * 0.25
    const nextZoom = Date.now() >= manualZoomUntil ? smoothedAutoZoom : map.getZoom()
    map.easeTo({
      center: [longitude, latitude],
      bearing: nextBearing,
      pitch: props.dark ? 45 : 0,
      zoom: hasFollowedOnce ? nextZoom : targetZoom,
      duration: 450,
    })
    hasFollowedOnce = true
    hasCenteredOnUser = true
  } else if (mapReady.value && !hasCenteredOnUser && !props.followUser) {
    hasCenteredOnUser = true
    map.flyTo({
      center: [longitude, latitude],
      zoom: Math.max(map.getZoom(), 13),
      duration: 800,
    })
  }
}

function zoomIn(): void {
  manualZoomUntil = Date.now() + 12000
  map?.zoomIn()
}

function zoomOut(): void {
  manualZoomUntil = Date.now() + 12000
  map?.zoomOut()
}

async function recenter(): Promise<void> {
  if (!map) return
  manualZoomUntil = 0
  if (effectivePosition.value) {
    const { latitude, longitude, heading, speed } = effectivePosition.value
    following.value = props.followUser
    if (props.followUser) {
      hasFollowedOnce = true
      const targetZoom = computeSpeedAdaptiveZoom(speed)
      smoothedAutoZoom = targetZoom
      map.flyTo({
        center: [longitude, latitude],
        zoom: targetZoom,
        bearing: heading != null && !Number.isNaN(heading) ? heading : map.getBearing(),
        pitch: props.dark ? 45 : 0,
        duration: 600,
      })
    } else {
      map.flyTo({
        center: [longitude, latitude],
        zoom: Math.max(map.getZoom(), 14),
        duration: 600,
      })
    }
    return
  }

  if (locating.value) return
  locating.value = true
  try {
    const coords = await gps.getCurrentPosition()
    internalPosition.value = coords
    hasCenteredOnUser = true
    following.value = props.followUser
    updateUserPuck()
    const targetZoom = props.followUser
      ? computeSpeedAdaptiveZoom(coords.speed)
      : Math.max(map.getZoom(), 14)
    if (props.followUser) {
      smoothedAutoZoom = targetZoom
    }
    map.flyTo({
      center: [coords.longitude, coords.latitude],
      zoom: targetZoom,
      duration: 600,
    })
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Impossible de récupérer la position GPS.'
    settings.notify(message, 'warning')
  } finally {
    locating.value = false
  }
}

function fitToContent(force = false): void {
  if (!map || (!force && hasFittedInitial)) return
  if (force) {
    following.value = false
  }
  const points: [number, number][] = [...extractLineCoords()]
  for (const s of props.stops ?? []) {
    points.push([s.longitude, s.latitude])
  }
  const bounds = computeRouteBounds(points)
  if (bounds) {
    map.fitBounds(bounds, { padding: 48, maxZoom: 14, duration: 0 })
    hasFittedInitial = true
  }
}

async function initMap(): Promise<void> {
  if (!containerRef.value) return
  const resolved = await resolveMapStyle({
    dark: props.dark,
    offlineTilesBuffer: props.offlineTilesBuffer,
    offlineSourceKey: props.offlineSourceKey,
  })
  cleanupStyle = resolved.cleanup

  map = new maplibregl.Map({
    container: containerRef.value,
    style: resolved.style,
    center: [3.087, 45.777],
    zoom: 8,
    interactive: props.interactive,
    attributionControl: { compact: true },
  })

  map.on('dragstart', (e) => {
    if (e.originalEvent) {
      following.value = false
    }
  })

  map.on('zoomstart', (e) => {
    if (e.originalEvent) {
      manualZoomUntil = Date.now() + 12000
    }
  })

  map.on('rotate', () => {
    mapBearing.value = map?.getBearing() ?? 0
    updateUserCone()
  })

  map.on('load', () => {
    mapReady.value = true
    if (map) widenRoadLayers(map)
    updateRouteLayer()
    updateAvoidZonesLayer()
    updateDraftPolygon()
    updateStopMarkers()
    fitToContent()
    updateUserPuck()
  })

  map.on('click', (e) => {
    emit('mapClick', [e.lngLat.lng, e.lngLat.lat])
  })
}

watch(
  () => [props.routeCoords, props.routeGeoJson],
  () => {
    updateRouteLayer()
    fitToContent()
  },
  { deep: true },
)

watch(() => props.stops, () => {
  updateStopMarkers()
  fitToContent()
}, { deep: true })

watch(() => props.avoidZones, () => updateAvoidZonesLayer(), { deep: true })
watch(() => [props.draftVertices, props.draftColor], () => updateDraftPolygon(), { deep: true })
watch(effectivePosition, () => updateUserPuck(), { deep: true })
watch(() => compass.heading.value, () => updateUserCone())
watch(following, (val) => {
  emit('followingChange', val)
}, { immediate: true })
watch(() => props.followUser, (val) => {
  following.value = val
})

watch(
  () => props.drawingMode,
  (active) => {
    if (!map) return
    map.getCanvas().style.cursor = active ? 'crosshair' : ''
  },
)

watch(
  () => props.dark,
  async (newDark) => {
    if (!map || newDark === activeDark) return
    activeDark = newDark
    mapReady.value = false
    cleanupStyle?.()
    const key = props.offlineSourceKey
      ? `${props.offlineSourceKey}-${newDark ? 'dark' : 'light'}`
      : undefined
    const resolved = await resolveMapStyle({
      dark: newDark,
      offlineTilesBuffer: props.offlineTilesBuffer,
      offlineSourceKey: key,
    })
    cleanupStyle = resolved.cleanup
    if (!map) return
    map.once('style.load', () => {
      mapReady.value = true
      if (map) widenRoadLayers(map)
      updateRouteLayer()
      updateAvoidZonesLayer()
      updateDraftPolygon()
      updateStopMarkers()
      updateUserPuck()
    })
    map.setStyle(resolved.style)
  },
)

onMounted(() => {
  void initMap()
  compass.start()
  if (props.locateUser && !props.userPosition) {
    void gps.watchPosition(
      (coords) => {
        internalPosition.value = coords
      },
      () => {
        // Ignore GPS errors silently when auto-locating
      },
    )
  }
})

onUnmounted(() => {
  if (tunnelExitTimer !== null) {
    clearTimeout(tunnelExitTimer)
    tunnelExitTimer = null
  }
  compass.stop()
  void gps.clearWatch()
  for (const m of stopMarkers) m.remove()
  if (userMarker) userMarker.remove()
  if (zonePopup) zonePopup.remove()
  if (map) {
    map.remove()
    map = null
  }
  cleanupStyle?.()
})

defineExpose({
  fitToContent: () => fitToContent(true),
  flyTo: (lng: number, lat: number, zoom = 12) => map?.flyTo({ center: [lng, lat], zoom }),
  recenter,
})
</script>

<template>
  <div class="trip-map-wrap" :style="{ height }">
    <div ref="containerRef" class="trip-map-canvas" />
    <div v-if="drawingMode" class="draw-banner">
      Touchez la carte pour placer les sommets de la zone à éviter.
    </div>
    <div v-if="interactive" class="map-controls" :class="{ 'map-controls-dark': dark }">
      <button
        type="button"
        class="map-ctrl-btn compass-btn"
        aria-label="Orienter vers le nord"
        title="Orienter vers le nord"
        @click.stop="resetNorth"
      >
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          class="compass-needle"
          :style="{ transform: `rotate(${-mapBearing}deg)` }"
          aria-hidden="true"
        >
          <polygon points="12,3 15.5,12 12,10.5 8.5,12" fill="#d93829" />
          <polygon points="12,21 15.5,12 12,13.5 8.5,12" :fill="dark ? '#a39a8e' : '#7b7266'" />
        </svg>
      </button>
      <button type="button" class="map-ctrl-btn" aria-label="Zoomer" title="Zoomer" @click.stop="zoomIn">
        <Plus :size="18" :stroke-width="1.5" />
      </button>
      <button type="button" class="map-ctrl-btn" aria-label="Dézoomer" title="Dézoomer" @click.stop="zoomOut">
        <Minus :size="18" :stroke-width="1.5" />
      </button>
      <button
        v-if="!hideLocateButton"
        type="button"
        class="map-ctrl-btn"
        :class="{ 'is-active': followUser && following }"
        aria-label="Centrer sur ma position"
        title="Centrer sur ma position"
        @click.stop="recenter"
      >
        <LocateFixed :size="18" :stroke-width="1.5" />
      </button>
      <button
        v-if="hasRouteContent"
        type="button"
        class="map-ctrl-btn"
        aria-label="Voir tout l’itinéraire"
        title="Voir tout l’itinéraire"
        @click.stop="fitToContent(true)"
      >
        <Route :size="18" :stroke-width="1.5" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.trip-map-wrap {
  position: relative;
  width: 100%;
  border-radius: var(--radius-card);
  overflow: hidden;
  border: 1px solid var(--border);
  background: var(--surface-raised);
}

.trip-map-canvas {
  width: 100%;
  height: 100%;
}

.draw-banner {
  position: absolute;
  top: 10px;
  left: 10px;
  right: 60px;
  padding: 8px 12px;
  border-radius: var(--radius-control);
  background: rgba(253, 251, 247, 0.94);
  border: 1px solid var(--border-strong);
  font-size: 12px;
  font-weight: 500;
  color: var(--text);
  pointer-events: none;
}

.map-controls {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  z-index: 5;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.map-ctrl-btn {
  width: 44px;
  height: 44px;
  padding: 0;
  border-radius: 50%;
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text);
  box-shadow: 0 2px 10px rgba(31, 27, 22, 0.16);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: color var(--t-fast) var(--ease), background-color var(--t-fast) var(--ease);
}

.compass-needle {
  transition: transform 120ms linear;
}

@media (hover: hover) and (pointer: fine) {
  .map-ctrl-btn:hover {
    background: var(--surface-raised);
  }
}

.map-ctrl-btn:active {
  background: var(--surface-raised);
}

.map-ctrl-btn.is-active {
  color: var(--accent);
}

.map-controls-dark .map-ctrl-btn {
  background: var(--nav-card);
  border-color: var(--nav-border);
  color: var(--nav-text);
}

@media (hover: hover) and (pointer: fine) {
  .map-controls-dark .map-ctrl-btn:hover {
    background: var(--nav-raised);
  }
}

.map-controls-dark .map-ctrl-btn:active {
  background: var(--nav-raised);
}

.map-controls-dark .map-ctrl-btn.is-active {
  color: var(--nav-accent);
}

:deep(.tm-stop-pin) {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--accent);
  color: #fdfbf7;
  border: 2px solid #fdfbf7;
  box-shadow: 0 2px 6px rgba(31, 27, 22, 0.25);
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  cursor: pointer;
}

:deep(.tm-stop-pin-dark) {
  background: var(--nav-accent);
  color: var(--nav-bg);
  border-color: var(--nav-bg);
}

:deep(.tm-user-puck) {
  position: relative;
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
}

:deep(.tm-user-cone) {
  position: absolute;
  width: 0;
  height: 0;
  top: -12px;
  border-left: 12px solid transparent;
  border-right: 12px solid transparent;
  border-bottom: 24px solid rgba(79, 179, 132, 0.32);
  transform-origin: 50% 30px;
  pointer-events: none;
}

:deep(.tm-user-dot) {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #4fb384;
  border: 3px solid #fdfbf7;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.4);
}
</style>
