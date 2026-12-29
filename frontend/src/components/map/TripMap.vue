<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { Map as MaplibreMap, Marker, Popup } from 'maplibre-gl'
import {
  computeRouteBounds,
  maplibregl,
  polygonCentroid,
  resolveMapStyle,
} from '@/composables/useMapLibre'
import { AVOID_REASON_COLORS, AVOID_REASON_LABELS } from '@/utils/format'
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
    followUser?: boolean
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
    followUser: false,
    interactive: true,
    height: '320px',
  },
)

const emit = defineEmits<{
  mapClick: [lngLat: [number, number]]
  stopClick: [stop: TripStop]
}>()

const containerRef = ref<HTMLDivElement | null>(null)
const mapReady = ref(false)

let map: MaplibreMap | null = null
let cleanupStyle: (() => void) | null = null
let stopMarkers: Marker[] = []
let zonePopup: Popup | null = null
let userMarker: Marker | null = null
let hasFittedInitial = false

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
        'line-width': props.dark ? 9 : 8,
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
        'line-width': props.dark ? 5 : 4,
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

function updateUserPuck(): void {
  if (!map || !props.userPosition) {
    if (userMarker) {
      userMarker.remove()
      userMarker = null
    }
    return
  }

  const { latitude, longitude, heading } = props.userPosition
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

  const cone = userMarker.getElement().querySelector('.tm-user-cone') as HTMLElement | null
  if (cone) {
    if (heading != null && !Number.isNaN(heading)) {
      cone.style.display = 'block'
      cone.style.transform = `rotate(${heading}deg)`
    } else {
      cone.style.display = 'none'
    }
  }

  if (props.followUser) {
    map.easeTo({
      center: [longitude, latitude],
      bearing: heading != null && !Number.isNaN(heading) ? heading : map.getBearing(),
      pitch: props.dark ? 45 : 0,
      zoom: Math.max(map.getZoom(), 15.2),
      duration: 450,
    })
  }
}

function fitToContent(force = false): void {
  if (!map || (!force && hasFittedInitial)) return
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

  if (props.interactive && !props.dark) {
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
  }

  map.on('load', () => {
    mapReady.value = true
    updateRouteLayer()
    updateAvoidZonesLayer()
    updateDraftPolygon()
    updateStopMarkers()
    updateUserPuck()
    fitToContent()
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
watch(() => props.userPosition, () => updateUserPuck(), { deep: true })

watch(
  () => props.drawingMode,
  (active) => {
    if (!map) return
    map.getCanvas().style.cursor = active ? 'crosshair' : ''
  },
)

onMounted(() => {
  void initMap()
})

onUnmounted(() => {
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
})
</script>

<template>
  <div class="trip-map-wrap" :style="{ height }">
    <div ref="containerRef" class="trip-map-canvas" />
    <div v-if="drawingMode" class="draw-banner">
      Touchez la carte pour placer les sommets de la zone à éviter.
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
  right: 52px;
  padding: 8px 12px;
  border-radius: var(--radius-control);
  background: rgba(253, 251, 247, 0.94);
  border: 1px solid var(--border-strong);
  font-size: 12px;
  font-weight: 500;
  color: var(--text);
  pointer-events: none;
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
