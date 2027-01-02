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
import { bearingDegrees, haversineMeters } from '@/utils/polyline'
import { isFeatureTunnelOrUnderpass } from '@/utils/sunAndTunnel'
import type {
  AvoidReasonCategory,
  AvoidZone,
  Coordinates,
  GeoJsonLineString,
  LiveReport,
  LiveReportCategory,
  TrafficControlPoint,
  TripStop,
} from '@/types'

const NAV_FOLLOW_PITCH = 50
const GAME_FOLLOW_PITCH = 42
const DETAIL_CENTER_PITCH = 40

const REPORT_META: Record<LiveReportCategory, { label: string; color: string; svg: string }> = {
  slowdown: {
    label: 'Ralentissement',
    color: '#9a6311',
    svg: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  },
  danger: {
    label: 'Danger',
    color: '#b83227',
    svg: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
  },
  roadworks: {
    label: 'Travaux',
    color: '#a84d1a',
    svg: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>',
  },
  radar: {
    label: 'Radar',
    color: '#2d5a7b',
    svg: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M19.07 4.93A10 10 0 0 0 6.99 3.34"/><path d="M4 6h.01"/><path d="M2.29 9.62A10 10 0 1 0 21.31 8.35"/><path d="M16.24 7.76A6 6 0 1 0 8.23 16.67"/><path d="M12 18h.01"/><path d="M17.99 11.66A6 6 0 0 1 15.77 16.67"/><circle cx="12" cy="12" r="2"/><path d="m13.41 10.59 5.66-5.66"/></svg>',
  },
}

const props = withDefaults(
  defineProps<{
    routeCoords?: [number, number][]
    routeGeoJson?: GeoJsonLineString | string | null
    stops?: TripStop[]
    trafficControls?: TrafficControlPoint[]
    avoidZones?: AvoidZone[]
    dark?: boolean
    variant?: 'default' | 'game'
    pitch3d?: boolean
    liveTrackCoords?: [number, number][]
    liveReports?: LiveReport[]
    hideSideControls?: boolean
    offlineTilesBuffer?: ArrayBuffer | null
    offlineSourceKey?: string
    drawingMode?: boolean
    draftVertices?: [number, number][]
    draftColor?: string
    userPosition?: Coordinates | null
    locateUser?: boolean
    followUser?: boolean
    tiltOnCenter?: boolean
    hideLocateButton?: boolean
    interactive?: boolean
    height?: string
  }>(),
  {
    routeCoords: () => [],
    routeGeoJson: null,
    stops: () => [],
    trafficControls: () => [],
    avoidZones: () => [],
    dark: false,
    variant: 'default',
    pitch3d: true,
    liveTrackCoords: () => [],
    liveReports: () => [],
    hideSideControls: false,
    offlineTilesBuffer: null,
    offlineSourceKey: undefined,
    drawingMode: false,
    draftVertices: () => [],
    draftColor: '#b83227',
    userPosition: null,
    locateUser: true,
    followUser: false,
    tiltOnCenter: true,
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
  boundsChange: [bbox: [number, number, number, number]]
  bearingChange: [bearing: number]
  deleteReport: [reportId: number]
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

const activeFollowPitch = computed(() =>
  props.pitch3d ? (props.variant === 'game' ? GAME_FOLLOW_PITCH : NAV_FOLLOW_PITCH) : 0,
)

const useArrowMarker = computed(() => props.variant === 'game' || props.followUser)

let map: MaplibreMap | null = null
let cleanupStyle: (() => void) | null = null
let stopMarkers: Marker[] = []
let reportMarkers: Marker[] = []
let zonePopup: Popup | null = null
let reportPopup: Popup | null = null
let userMarker: Marker | null = null
let hasFittedInitial = false
let hasCenteredOnUser = false
let hasFollowedOnce = false
let isInTunnel = false
let tunnelExitTimer: number | null = null
let activeDark = props.dark
let smoothedAutoZoom: number | null = null
let manualZoomUntil = 0
let derivedCourseHeading: number | null = null
let lastCourseRefPos: Coordinates | null = null
let isUserInteracting = false
let manualRotateStartBearing: number | null = null
let flyTransitionUntil = 0
let lastCompassEaseAt = 0
let compassEaseTimer: number | null = null

function shortestAngleDelta(fromDeg: number, toDeg: number): number {
  let delta = ((((toDeg % 360) + 360) % 360) - (((fromDeg % 360) + 360) % 360))
  if (delta > 180) delta -= 360
  if (delta <= -180) delta += 360
  return delta
}

function updateDerivedCourse(pos: Coordinates): void {
  if (!lastCourseRefPos) {
    lastCourseRefPos = pos
    return
  }
  const dist = haversineMeters(
    lastCourseRefPos.latitude,
    lastCourseRefPos.longitude,
    pos.latitude,
    pos.longitude,
  )
  if (dist > 250) {
    lastCourseRefPos = pos
    return
  }
  if (dist >= 3.5) {
    derivedCourseHeading = bearingDegrees(
      lastCourseRefPos.latitude,
      lastCourseRefPos.longitude,
      pos.latitude,
      pos.longitude,
    )
    lastCourseRefPos = pos
  }
}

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
  const factor = props.variant === 'game' ? 1.55 : props.followUser ? 1.4 : 1.15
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

function applyGameStyleEnhancements(m: MaplibreMap): void {
  if (props.variant !== 'game') return
  const layers = m.getStyle()?.layers ?? []
  for (const layer of layers) {
    if (layer.type === 'fill-extrusion' && /building/i.test(layer.id)) {
      try {
        m.setPaintProperty(layer.id, 'fill-extrusion-opacity', props.dark ? 0.65 : 0.48)
      } catch {
        // ignore
      }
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
        'line-opacity': 0.92,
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

function updateLiveTrackLayer(): void {
  if (!map || !mapReady.value) return
  const coords = props.liveTrackCoords ?? []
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

  const existing = map.getSource('tm-live-track') as maplibregl.GeoJSONSource | undefined
  if (existing) {
    existing.setData(geojson)
  } else {
    map.addSource('tm-live-track', { type: 'geojson', data: geojson })
    map.addLayer({
      id: 'tm-live-track-glow',
      type: 'line',
      source: 'tm-live-track',
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: {
        'line-color': props.dark ? '#12110f' : '#fdfbf7',
        'line-width': ['interpolate', ['linear'], ['zoom'], 10, 6.5, 15, 10.5, 18, 14],
        'line-opacity': 0.9,
        'line-blur': 0,
      },
    })
    map.addLayer({
      id: 'tm-live-track-core',
      type: 'line',
      source: 'tm-live-track',
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: {
        'line-color': props.dark ? '#6cc79b' : '#2b7a57',
        'line-width': ['interpolate', ['linear'], ['zoom'], 10, 3.5, 15, 6, 18, 8.5],
        'line-opacity': 0.96,
      },
    })
  }
}

function formatRemainingTime(expiresAtIso: string | null): string {
  if (!expiresAtIso) return 'Permanent'
  const diffMin = Math.round((new Date(expiresAtIso).getTime() - Date.now()) / 60000)
  if (diffMin <= 1) return 'expire bientôt'
  if (diffMin < 60) return `expire dans ${diffMin} min`
  const h = Math.round(diffMin / 60)
  return `expire dans ${h} h`
}

function updateLiveReportsMarkers(): void {
  for (const m of reportMarkers) m.remove()
  reportMarkers = []
  if (!map) return

  for (const report of props.liveReports ?? []) {
    const meta = REPORT_META[report.category] ?? REPORT_META.danger
    const el = document.createElement('button')
    el.type = 'button'
    el.className = 'tm-report-pin'
    el.style.background = meta.color
    el.setAttribute('aria-label', meta.label)
    el.title = meta.label
    el.innerHTML = meta.svg

    el.addEventListener('click', (e) => {
      e.stopPropagation()
      if (!map) return
      if (reportPopup) {
        reportPopup.remove()
        reportPopup = null
      }

      const wrap = document.createElement('div')
      wrap.className = 'tm-report-popup'
      const titleEl = document.createElement('div')
      titleEl.className = 'tm-report-popup-title'
      titleEl.style.color = meta.color
      titleEl.textContent = meta.label
      wrap.appendChild(titleEl)

      if (report.note) {
        const noteEl = document.createElement('div')
        noteEl.className = 'tm-report-popup-note'
        noteEl.textContent = report.note
        wrap.appendChild(noteEl)
      }

      const metaEl = document.createElement('div')
      metaEl.className = 'tm-report-popup-meta'
      metaEl.textContent = `${report.author_name} · ${formatRemainingTime(report.expires_at)}`
      wrap.appendChild(metaEl)

      if (report.is_mine) {
        const delBtn = document.createElement('button')
        delBtn.type = 'button'
        delBtn.className = 'tm-report-popup-del'
        delBtn.textContent = 'Retirer ce signalement'
        delBtn.addEventListener('click', (evt) => {
          evt.stopPropagation()
          reportPopup?.remove()
          reportPopup = null
          emit('deleteReport', report.id)
        })
        wrap.appendChild(delBtn)
      }

      reportPopup = new maplibregl.Popup({ closeButton: false, offset: 14 })
        .setLngLat([report.longitude, report.latitude])
        .setDOMContent(wrap)
        .addTo(map)
    })

    const marker = new maplibregl.Marker({ element: el, anchor: 'center' })
      .setLngLat([report.longitude, report.latitude])
      .addTo(map)
    reportMarkers.push(marker)
  }
}

function emitCurrentBounds(): void {
  if (!map) return
  const b = map.getBounds()
  emit('boundsChange', [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()])
}

function computeNavPadding(): { top: number; bottom: number; left: number; right: number } {
  const h = containerRef.value?.clientHeight ?? 640
  if (props.variant === 'game') {
    return {
      top: props.pitch3d
        ? Math.round(Math.max(220, Math.min(380, h * 0.44)))
        : Math.round(Math.max(160, Math.min(280, h * 0.34))),
      bottom: Math.round(Math.max(100, Math.min(132, h * 0.14))),
      left: 0,
      right: 0,
    }
  }
  return {
    top: 120,
    bottom: Math.round(Math.max(150, Math.min(240, h * 0.28))),
    left: 0,
    right: 0,
  }
}

function createStopSignImageData(): ImageData {
  const size = 64
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const cx = size / 2
  const cy = size / 2
  const r = 27

  const drawOctagon = (radius: number) => {
    ctx.beginPath()
    for (let i = 0; i < 8; i++) {
      const angle = (Math.PI / 8) + (i * Math.PI) / 4
      const x = cx + Math.cos(angle) * radius
      const y = cy + Math.sin(angle) * radius
      if (i === 0) ctx.moveTo(x, y)
      else ctx.lineTo(x, y)
    }
    ctx.closePath()
  }

  // Subtle dark halo for light-mode contrast
  drawOctagon(r + 2)
  ctx.fillStyle = 'rgba(18, 17, 15, 0.35)'
  ctx.fill()

  // White outer border
  drawOctagon(r)
  ctx.fillStyle = '#fdfbf7'
  ctx.fill()

  // Red octagon interior
  drawOctagon(r - 3.5)
  ctx.fillStyle = '#d93829'
  ctx.fill()

  // Crisp STOP label
  ctx.fillStyle = '#ffffff'
  ctx.font = '700 15px system-ui, -apple-system, sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText('STOP', cx, cy + 1)

  return ctx.getImageData(0, 0, size, size)
}

function createTrafficSignalImageData(): ImageData {
  const size = 64
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const w = 26
  const h = 56
  const x = (size - w) / 2
  const y = (size - h) / 2
  const radius = 10

  const drawRoundedRect = (rx: number, ry: number, rw: number, rh: number, rr: number) => {
    ctx.beginPath()
    ctx.moveTo(rx + rr, ry)
    ctx.lineTo(rx + rw - rr, ry)
    ctx.quadraticCurveTo(rx + rw, ry, rx + rw, ry + rr)
    ctx.lineTo(rx + rw, ry + rh - rr)
    ctx.quadraticCurveTo(rx + rw, ry + rh, rx + rw - rr, ry + rh)
    ctx.lineTo(rx + rr, ry + rh)
    ctx.quadraticCurveTo(rx, ry + rh, rx, ry + rh - rr)
    ctx.lineTo(rx, ry + rr)
    ctx.quadraticCurveTo(rx, ry, rx + rr, ry)
    ctx.closePath()
  }

  // Soft outer shadow ring
  drawRoundedRect(x - 1.5, y - 1.5, w + 3, h + 3, radius + 1.5)
  ctx.fillStyle = 'rgba(18, 17, 15, 0.3)'
  ctx.fill()

  // Light casing border
  drawRoundedRect(x, y, w, h, radius)
  ctx.fillStyle = '#fdfbf7'
  ctx.fill()

  // Dark housing body
  drawRoundedRect(x + 2.5, y + 2.5, w - 5, h - 5, radius - 2)
  ctx.fillStyle = '#1f1b16'
  ctx.fill()

  // Three lights: red, amber, green
  const lights = [
    { cy: size / 2 - 14, color: '#ef4444' },
    { cy: size / 2, color: '#f59e0b' },
    { cy: size / 2 + 14, color: '#22c55e' },
  ]
  for (const light of lights) {
    ctx.beginPath()
    ctx.arc(size / 2, light.cy, 5.2, 0, Math.PI * 2)
    ctx.fillStyle = light.color
    ctx.fill()
  }

  return ctx.getImageData(0, 0, size, size)
}

function ensureTrafficControlIcons(m: MaplibreMap): void {
  if (!m.hasImage('tm-icon-stop')) {
    m.addImage('tm-icon-stop', createStopSignImageData(), { pixelRatio: 2 })
  }
  if (!m.hasImage('tm-icon-signal')) {
    m.addImage('tm-icon-signal', createTrafficSignalImageData(), { pixelRatio: 2 })
  }
}

function updateTrafficControlsLayer(): void {
  if (!map || !mapReady.value) return
  ensureTrafficControlIcons(map)

  const features = (props.trafficControls ?? []).map((tc) => ({
    type: 'Feature' as const,
    properties: {
      icon: tc.kind === 'stop' ? 'tm-icon-stop' : 'tm-icon-signal',
    },
    geometry: {
      type: 'Point' as const,
      coordinates: [tc.longitude, tc.latitude],
    },
  }))
  const fc = { type: 'FeatureCollection' as const, features }

  const existing = map.getSource('tm-traffic-controls') as maplibregl.GeoJSONSource | undefined
  if (existing) {
    existing.setData(fc)
  } else {
    map.addSource('tm-traffic-controls', { type: 'geojson', data: fc })
    map.addLayer({
      id: 'tm-traffic-controls-layer',
      type: 'symbol',
      source: 'tm-traffic-controls',
      minzoom: 13,
      layout: {
        'icon-image': ['get', 'icon'],
        'icon-size': ['interpolate', ['linear'], ['zoom'], 13, 0.55, 15, 0.78, 17, 0.95],
        'icon-allow-overlap': false,
        'icon-padding': 4,
        'icon-anchor': 'center',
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
  const compassValid = compass.heading.value != null && !Number.isNaN(compass.heading.value)
  if (!pos) {
    return compassValid ? (compass.heading.value as number) : null
  }
  const gpsHeadingValid = pos.heading != null && !Number.isNaN(pos.heading)
  const isMoving = pos.speed != null && !Number.isNaN(pos.speed) && pos.speed >= 1.2
  if (isMoving && gpsHeadingValid) {
    return pos.heading as number
  }
  if (isMoving && derivedCourseHeading != null) {
    return derivedCourseHeading
  }
  if (compassValid) {
    return compass.heading.value as number
  }
  if (gpsHeadingValid && pos.heading !== 0) {
    return pos.heading as number
  }
  if (derivedCourseHeading != null) {
    return derivedCourseHeading
  }
  return null
}

function syncFollowBearingFromCompass(): void {
  if (!map || !mapReady.value || !following.value || !props.followUser) return
  if (isUserInteracting || Date.now() < flyTransitionUntil) return
  const pos = effectivePosition.value
  if (!pos) return
  const gpsHeadingValid = pos.heading != null && !Number.isNaN(pos.heading)
  const isMoving = pos.speed != null && !Number.isNaN(pos.speed) && pos.speed >= 1.2
  if (isMoving && (gpsHeadingValid || derivedCourseHeading != null)) return
  const effHeading = resolveEffectiveHeading(pos)
  if (effHeading == null) return
  if (Math.abs(shortestAngleDelta(map.getBearing(), effHeading)) < 1.8) return

  const elapsed = Date.now() - lastCompassEaseAt
  if (elapsed < 80) {
    if (compassEaseTimer === null) {
      compassEaseTimer = window.setTimeout(() => {
        compassEaseTimer = null
        syncFollowBearingFromCompass()
      }, 80 - elapsed)
    }
    return
  }

  if (compassEaseTimer !== null) {
    clearTimeout(compassEaseTimer)
    compassEaseTimer = null
  }
  lastCompassEaseAt = Date.now()
  const targetZoom =
    Date.now() >= manualZoomUntil
      ? (smoothedAutoZoom ?? computeSpeedAdaptiveZoom(pos.speed))
      : map.getZoom()
  map.easeTo({
    center: [pos.longitude, pos.latitude],
    bearing: effHeading,
    pitch: activeFollowPitch.value,
    padding: computeNavPadding(),
    zoom: targetZoom,
    duration: 140,
    easing: (t) => t,
  })
  hasFollowedOnce = true
  hasCenteredOnUser = true
}

function updateUserCone(): void {
  if (!map || !userMarker) return
  const cone = userMarker.getElement().querySelector('.tm-user-cone') as HTMLElement | null
  if (!cone) return
  const effHeading = resolveEffectiveHeading(effectivePosition.value)
  if (useArrowMarker.value) {
    cone.style.display = 'flex'
    cone.style.transform = ''
    userMarker.setRotation(effHeading ?? map.getBearing())
    return
  }
  if (effHeading != null) {
    cone.style.display = 'block'
    cone.style.transform = ''
    userMarker.setRotation(effHeading)
  } else {
    cone.style.display = 'none'
    userMarker.setRotation(0)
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
    } else if (features.length > 0 && isInTunnel && tunnelExitTimer === null) {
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
  if (following.value) {
    following.value = false
  }
  map.easeTo({
    bearing: 0,
    pitch: 0,
    padding: { top: 0, bottom: 0, left: 0, right: 0 },
    duration: 350,
  })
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

  const { latitude, longitude, speed } = pos
  if (!userMarker) {
    const el = document.createElement('div')
    if (useArrowMarker.value) {
      el.className = 'tm-user-puck tm-user-puck-game'
      el.innerHTML =
        '<div class="tm-user-cone tm-user-cone-game"><svg class="tm-game-arrow" width="46" height="46" viewBox="0 0 44 44" aria-hidden="true"><polygon points="22,31 7,39 7,34 22,26" fill="#2c2721" stroke="#0f0d0a" stroke-width="1.2" stroke-linejoin="round"/><polygon points="22,31 37,39 37,34 22,26" fill="#0f0d0a" stroke="#0f0d0a" stroke-width="1.2" stroke-linejoin="round"/><polygon points="22,3 37,34 22,26" fill="#1f1b16"/><polygon points="22,3 7,34 22,26" fill="#4a443c"/><polygon points="22,3 37,34 22,26 7,34" fill="none" stroke="#fdfbf7" stroke-width="1.8" stroke-linejoin="round"/></svg></div>'
    } else {
      el.className = 'tm-user-puck'
      el.innerHTML = '<div class="tm-user-cone"></div><div class="tm-user-dot"></div>'
    }
    userMarker = new maplibregl.Marker({
      element: el,
      anchor: 'center',
      pitchAlignment: 'map',
      rotationAlignment: 'map',
    })
      .setLngLat([longitude, latitude])
      .addTo(map)
  } else {
    userMarker.setLngLat([longitude, latitude])
  }

  updateDerivedCourse(pos)
  updateUserCone()
  checkTunnelAtPosition(pos)

  if (following.value && props.followUser) {
    const effHeading = resolveEffectiveHeading(pos)
    const nextBearing = effHeading != null ? effHeading : map.getBearing()
    const targetZoom = computeSpeedAdaptiveZoom(speed)
    smoothedAutoZoom =
      smoothedAutoZoom == null ? targetZoom : smoothedAutoZoom * 0.75 + targetZoom * 0.25
    const nextZoom = Date.now() >= manualZoomUntil ? smoothedAutoZoom : map.getZoom()
    map.easeTo({
      center: [longitude, latitude],
      bearing: nextBearing,
      pitch: activeFollowPitch.value,
      padding: computeNavPadding(),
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
  void compass.requestPermission()
  manualZoomUntil = 0
  const targetDetailPitch = props.tiltOnCenter && !props.drawingMode ? DETAIL_CENTER_PITCH : 0
  if (effectivePosition.value) {
    const { latitude, longitude, speed } = effectivePosition.value
    following.value = props.followUser
    if (props.followUser) {
      hasFollowedOnce = true
      const targetZoom = computeSpeedAdaptiveZoom(speed)
      smoothedAutoZoom = targetZoom
      const effHeading = resolveEffectiveHeading(effectivePosition.value)
      flyTransitionUntil = Date.now() + 620
      map.flyTo({
        center: [longitude, latitude],
        zoom: targetZoom,
        bearing: effHeading != null ? effHeading : map.getBearing(),
        pitch: activeFollowPitch.value,
        padding: computeNavPadding(),
        duration: 600,
      })
    } else {
      map.flyTo({
        center: [longitude, latitude],
        zoom: Math.max(map.getZoom(), 14),
        pitch: targetDetailPitch,
        padding: { top: 0, bottom: 0, left: 0, right: 0 },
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
      hasFollowedOnce = true
      const effHeading = resolveEffectiveHeading(coords)
      flyTransitionUntil = Date.now() + 620
      map.flyTo({
        center: [coords.longitude, coords.latitude],
        zoom: targetZoom,
        bearing: effHeading != null ? effHeading : map.getBearing(),
        pitch: activeFollowPitch.value,
        padding: computeNavPadding(),
        duration: 600,
      })
    } else {
      map.flyTo({
        center: [coords.longitude, coords.latitude],
        zoom: targetZoom,
        pitch: targetDetailPitch,
        padding: { top: 0, bottom: 0, left: 0, right: 0 },
        duration: 600,
      })
    }
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Impossible de récupérer la position GPS'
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
    map.fitBounds(bounds, {
      padding: 48,
      maxZoom: 14,
      duration: force ? 350 : 0,
      ...(force ? { pitch: 0, bearing: 0 } : {}),
    })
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

  map.on('movestart', (e) => {
    if (e.originalEvent) {
      isUserInteracting = true
    }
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

  map.on('rotatestart', (e) => {
    if (e.originalEvent) {
      manualRotateStartBearing = map?.getBearing() ?? 0
      if (typeof MouseEvent !== 'undefined' && e.originalEvent instanceof MouseEvent) {
        following.value = false
      }
    }
  })

  map.on('rotate', (e) => {
    if (
      e.originalEvent &&
      manualRotateStartBearing !== null &&
      map &&
      Math.abs(shortestAngleDelta(manualRotateStartBearing, map.getBearing())) >= 18
    ) {
      following.value = false
      manualRotateStartBearing = null
    }
    mapBearing.value = map?.getBearing() ?? 0
    emit('bearingChange', mapBearing.value)
    updateUserCone()
  })

  map.on('rotateend', () => {
    manualRotateStartBearing = null
  })

  map.on('moveend', () => {
    isUserInteracting = false
    emitCurrentBounds()
  })

  map.on('idle', () => {
    if (effectivePosition.value) {
      checkTunnelAtPosition(effectivePosition.value)
    }
  })

  map.on('load', () => {
    mapReady.value = true
    if (map) {
      widenRoadLayers(map)
      applyGameStyleEnhancements(map)
    }
    updateRouteLayer()
    updateLiveTrackLayer()
    updateAvoidZonesLayer()
    updateDraftPolygon()
    updateTrafficControlsLayer()
    updateStopMarkers()
    updateLiveReportsMarkers()
    fitToContent()
    updateUserPuck()
    emitCurrentBounds()
  })

  map.on('click', (e) => {
    emit('mapClick', [e.lngLat.lng, e.lngLat.lat])
  })
}

watch(
  () => props.routeCoords,
  () => {
    updateRouteLayer()
    fitToContent()
  },
)

watch(
  () => props.routeGeoJson,
  () => {
    updateRouteLayer()
    fitToContent()
  },
  { deep: true },
)

watch(() => props.trafficControls, () => updateTrafficControlsLayer())

watch(() => props.liveTrackCoords, () => updateLiveTrackLayer(), { deep: true })

watch(() => props.liveReports, () => updateLiveReportsMarkers(), { deep: true })

watch(
  () => props.pitch3d,
  () => {
    if (!map || !mapReady.value) return
    flyTransitionUntil = Date.now() + 380
    const followActive = props.followUser && following.value && effectivePosition.value
    map.easeTo({
      ...(followActive && effectivePosition.value
        ? {
            center: [effectivePosition.value.longitude, effectivePosition.value.latitude] as [number, number],
            bearing: resolveEffectiveHeading(effectivePosition.value) ?? map.getBearing(),
          }
        : {}),
      pitch: activeFollowPitch.value,
      padding: props.followUser && following.value ? computeNavPadding() : { top: 0, bottom: 0, left: 0, right: 0 },
      duration: 360,
    })
  },
)

watch(() => props.stops, () => {
  updateStopMarkers()
  fitToContent()
}, { deep: true })

watch(() => props.avoidZones, () => updateAvoidZonesLayer(), { deep: true })
watch(() => [props.draftVertices, props.draftColor], () => updateDraftPolygon(), { deep: true })
watch(effectivePosition, () => updateUserPuck(), { deep: true })
watch(() => compass.heading.value, () => {
  updateUserCone()
  syncFollowBearingFromCompass()
})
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
      if (map) {
        widenRoadLayers(map)
        applyGameStyleEnhancements(map)
      }
      updateRouteLayer()
      updateLiveTrackLayer()
      updateAvoidZonesLayer()
      updateDraftPolygon()
      updateTrafficControlsLayer()
      updateStopMarkers()
      updateLiveReportsMarkers()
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
  if (compassEaseTimer !== null) {
    clearTimeout(compassEaseTimer)
    compassEaseTimer = null
  }
  if (tunnelExitTimer !== null) {
    clearTimeout(tunnelExitTimer)
    tunnelExitTimer = null
  }
  compass.stop()
  void gps.clearWatch()
  for (const m of stopMarkers) m.remove()
  for (const m of reportMarkers) m.remove()
  if (userMarker) userMarker.remove()
  if (zonePopup) zonePopup.remove()
  if (reportPopup) reportPopup.remove()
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
  resetNorth,
  zoomIn,
  zoomOut,
})
</script>

<template>
  <div class="trip-map-wrap" :style="{ height }">
    <div ref="containerRef" class="trip-map-canvas" />
    <div v-if="drawingMode" class="draw-banner">
      Touchez la carte pour placer les sommets de la zone à éviter
    </div>
    <div v-if="interactive && !hideSideControls" class="map-controls" :class="{ 'map-controls-dark': dark }">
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
  top: 12px;
  left: 12px;
  right: 60px;
  padding: 8px 12px;
  border-radius: var(--radius-control);
  background: var(--surface);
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
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 500;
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

:deep(.tm-user-puck-game) {
  width: 44px;
  height: 44px;
}

:deep(.tm-user-cone-game) {
  position: relative;
  top: 0;
  width: 40px;
  height: 40px;
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  transform-origin: 50% 50%;
  z-index: 2;
  filter: drop-shadow(0 4px 6px rgba(18, 17, 15, 0.38));
}

:deep(.tm-game-arrow) {
  display: block;
}

:deep(.tm-report-pin) {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 2px solid #fdfbf7;
  color: #fdfbf7;
  box-shadow: 0 2px 8px rgba(18, 17, 15, 0.28);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  cursor: pointer;
}

:deep(.tm-report-popup) {
  min-width: 170px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-family: var(--font-sans);
}

:deep(.tm-report-popup-title) {
  font-size: 13px;
  font-weight: 600;
}

:deep(.tm-report-popup-note) {
  font-size: 12px;
  color: #1f1b16;
  line-height: 1.35;
}

:deep(.tm-report-popup-meta) {
  font-size: 11px;
  color: #5e554a;
}

:deep(.tm-report-popup-del) {
  margin-top: 4px;
  padding: 6px 8px;
  border-radius: var(--radius-chip);
  border: 1px solid rgba(184, 50, 39, 0.3);
  background: #faeae8;
  color: #b83227;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
}
</style>
