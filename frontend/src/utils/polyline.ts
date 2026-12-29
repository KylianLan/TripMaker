/**
 * Decodes a Valhalla polyline6 encoded string into [lng, lat] pairs (GeoJSON order).
 */
export function decodePolyline6(encoded: string): [number, number][] {
  const coords: [number, number][] = []
  let index = 0
  let lat = 0
  let lng = 0
  const len = encoded.length

  while (index < len) {
    let shift = 0
    let result = 0
    let byte: number
    do {
      byte = encoded.charCodeAt(index++) - 63
      result |= (byte & 0x1f) << shift
      shift += 5
    } while (byte >= 0x20 && index < len)
    const dLat = result & 1 ? ~(result >> 1) : result >> 1
    lat += dLat

    shift = 0
    result = 0
    do {
      byte = encoded.charCodeAt(index++) - 63
      result |= (byte & 0x1f) << shift
      shift += 5
    } while (byte >= 0x20 && index < len)
    const dLng = result & 1 ? ~(result >> 1) : result >> 1
    lng += dLng

    coords.push([lng / 1e6, lat / 1e6])
  }

  return coords
}

const EARTH_RADIUS_M = 6371000

export function toRadians(deg: number): number {
  return (deg * Math.PI) / 180
}

/**
 * Haversine distance in meters between two [lng, lat] or (lat1, lng1, lat2, lng2) points.
 */
export function haversineMeters(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const dLat = toRadians(lat2 - lat1)
  const dLng = toRadians(lng2 - lng1)
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRadians(lat1)) * Math.cos(toRadians(lat2)) * Math.sin(dLng / 2) * Math.sin(dLng / 2)
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
  return EARTH_RADIUS_M * c
}

/**
 * Initial bearing in degrees (0..360) from point 1 to point 2.
 */
export function bearingDegrees(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const phi1 = toRadians(lat1)
  const phi2 = toRadians(lat2)
  const dLambda = toRadians(lng2 - lng1)
  const y = Math.sin(dLambda) * Math.cos(phi2)
  const x =
    Math.cos(phi1) * Math.sin(phi2) - Math.sin(phi1) * Math.cos(phi2) * Math.cos(dLambda)
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360
}

export interface SnapResult {
  index: number
  distanceMeters: number
  snappedCoord: [number, number]
}

/**
 * Projects a GPS fix onto the nearest vertex/segment of a polyline within an index window.
 */
export function snapToPolyline(
  lat: number,
  lng: number,
  coords: [number, number][],
  hintIndex = 0,
  windowRadius = 60,
): SnapResult {
  if (coords.length === 0) {
    return { index: 0, distanceMeters: Infinity, snappedCoord: [lng, lat] }
  }

  const start = hintIndex > 0 ? Math.max(0, hintIndex - 15) : 0
  const end = hintIndex > 0 ? Math.min(coords.length - 1, hintIndex + windowRadius) : coords.length - 1

  let bestDist = Infinity
  let bestIndex = start
  let bestCoord: [number, number] = coords[start]

  const cosLat = Math.cos(toRadians(lat))

  for (let i = start; i < end; i++) {
    const [ax, ay] = coords[i]
    const [bx, by] = coords[i + 1]
    const dx = (bx - ax) * cosLat
    const dy = by - ay
    const lenSq = dx * dx + dy * dy
    let t = 0
    if (lenSq > 0) {
      t = ((lng - ax) * cosLat * dx + (lat - ay) * dy) / lenSq
      t = Math.max(0, Math.min(1, t))
    }
    const px = ax + (bx - ax) * t
    const py = ay + (by - ay) * t
    const d = haversineMeters(lat, lng, py, px)
    if (d < bestDist) {
      bestDist = d
      bestIndex = t > 0.5 ? i + 1 : i
      bestCoord = [px, py]
    }
  }

  // Fallback global search if very far from hint window
  if (bestDist > 200 && (start > 0 || end < coords.length - 1)) {
    return snapToPolyline(lat, lng, coords, 0, coords.length)
  }

  return { index: bestIndex, distanceMeters: bestDist, snappedCoord: bestCoord }
}

/**
 * Cumulative distance table in meters for every vertex in a [lng, lat] polyline.
 */
export function cumulativeDistances(coords: [number, number][]): number[] {
  const out = new Array<number>(coords.length)
  out[0] = 0
  for (let i = 1; i < coords.length; i++) {
    const [lng1, lat1] = coords[i - 1]
    const [lng2, lat2] = coords[i]
    out[i] = out[i - 1] + haversineMeters(lat1, lng1, lat2, lng2)
  }
  return out
}
