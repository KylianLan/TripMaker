import maplibregl, { type StyleSpecification } from 'maplibre-gl'
import { PMTiles, Protocol, type Source as PmtilesSource } from 'pmtiles'
import { layers, namedFlavor } from '@protomaps/basemaps'
import type { GeoJsonPolygon } from '@/types'

const OPENFREEMAP_LIGHT = 'https://tiles.openfreemap.org/styles/liberty'
const OPENFREEMAP_DARK = 'https://tiles.openfreemap.org/styles/dark'

let protocolRegistered = false
let pmtilesProtocol: Protocol | null = null

export function ensurePmtilesProtocol(): Protocol {
  if (!pmtilesProtocol) {
    pmtilesProtocol = new Protocol()
  }
  if (!protocolRegistered) {
    maplibregl.addProtocol('pmtiles', pmtilesProtocol.tile)
    protocolRegistered = true
  }
  return pmtilesProtocol
}

function resolveGlyphsUrl(): string {
  try {
    return new URL('fonts/{fontstack}/{range}.pbf', window.location.href).href
  } catch {
    return './fonts/{fontstack}/{range}.pbf'
  }
}

export function createBlankStyle(dark = false): StyleSpecification {
  return {
    version: 8,
    name: dark ? 'TripMaker Blank Dark' : 'TripMaker Blank Light',
    glyphs: resolveGlyphsUrl(),
    sources: {},
    layers: [
      {
        id: 'background',
        type: 'background',
        paint: {
          'background-color': dark ? '#161513' : '#f2ede3',
        },
      },
    ],
  }
}

export function createOfflinePmtilesStyle(
  sourceKey: string,
  buffer: ArrayBuffer,
  dark = false,
): { style: StyleSpecification; cleanup: () => void } {
  const protocol = ensurePmtilesProtocol()

  const memorySource: PmtilesSource = {
    getKey: () => sourceKey,
    async getBytes(offset: number, length: number) {
      const slice = buffer.slice(offset, offset + length)
      return { data: slice }
    },
  }

  const archive = new PMTiles(memorySource)
  protocol.add(archive)

  const flavor = namedFlavor(dark ? 'dark' : 'light')
  const style: StyleSpecification = {
    version: 8,
    glyphs: resolveGlyphsUrl(),
    sources: {
      protomaps: {
        type: 'vector',
        url: `pmtiles://${sourceKey}`,
        attribution: 'OpenStreetMap',
      },
    },
    layers: layers('protomaps', flavor, { lang: 'fr' }) as StyleSpecification['layers'],
  }

  return {
    style,
    cleanup: () => {
      try {
        protocol.tiles.delete(sourceKey)
      } catch {
        // ignore
      }
    },
  }
}

export async function resolveMapStyle(options: {
  dark?: boolean
  offlineTilesBuffer?: ArrayBuffer | null
  offlineSourceKey?: string
}): Promise<{ style: string | StyleSpecification; isOffline: boolean; cleanup: () => void }> {
  const dark = Boolean(options.dark)

  if (options.offlineTilesBuffer && options.offlineTilesBuffer.byteLength > 0) {
    const key = options.offlineSourceKey || `tripmaker-offline-${Date.now()}`
    const { style, cleanup } = createOfflinePmtilesStyle(key, options.offlineTilesBuffer, dark)
    return { style, isOffline: true, cleanup }
  }

  if (typeof navigator !== 'undefined' && !navigator.onLine) {
    return { style: createBlankStyle(dark), isOffline: true, cleanup: () => {} }
  }

  return {
    style: dark ? OPENFREEMAP_DARK : OPENFREEMAP_LIGHT,
    isOffline: false,
    cleanup: () => {},
  }
}

export function verticesToClosedPolygon(vertices: [number, number][]): GeoJsonPolygon | null {
  if (vertices.length < 3) return null
  const first = vertices[0]
  const last = vertices[vertices.length - 1]
  const ring =
    first[0] === last[0] && first[1] === last[1] ? [...vertices] : [...vertices, [first[0], first[1]]]
  return {
    type: 'Polygon',
    coordinates: [ring],
  }
}

export function polygonCentroid(polygon: GeoJsonPolygon): [number, number] | null {
  const ring = polygon.coordinates?.[0]
  if (!ring || ring.length === 0) return null
  const count = ring.length > 1 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]
    ? ring.length - 1
    : ring.length
  let sumLng = 0
  let sumLat = 0
  for (let i = 0; i < count; i++) {
    sumLng += ring[i][0]
    sumLat += ring[i][1]
  }
  return [sumLng / count, sumLat / count]
}

export function computeRouteBounds(coords: [number, number][]): maplibregl.LngLatBounds | null {
  if (!coords || coords.length === 0) return null
  const bounds = new maplibregl.LngLatBounds(coords[0], coords[0])
  for (let i = 1; i < coords.length; i++) {
    bounds.extend(coords[i])
  }
  return bounds
}

export { maplibregl }
