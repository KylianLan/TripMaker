/**
 * Pure astronomical solar elevation calculation (NOAA approximation).
 * Returns sun altitude angle in degrees above the horizon (negative = below horizon).
 */
export function computeSolarElevationDegrees(
  lat: number,
  lng: number,
  date: Date = new Date(),
): number {
  const rad = Math.PI / 180
  const startOfYear = Date.UTC(date.getUTCFullYear(), 0, 1)
  const dayOfYear = Math.floor((date.getTime() - startOfYear) / 86400000) + 1
  const hoursUtc = date.getUTCHours() + date.getUTCMinutes() / 60 + date.getUTCSeconds() / 3600

  // Fractional year (radians)
  const gamma = ((2 * Math.PI) / 365) * (dayOfYear - 1 + (hoursUtc - 12) / 24)

  // Equation of time (minutes)
  const eqtime =
    229.18 *
    (0.000075 +
      0.001868 * Math.cos(gamma) -
      0.032077 * Math.sin(gamma) -
      0.014615 * Math.cos(2 * gamma) -
      0.040849 * Math.sin(2 * gamma))

  // Solar declination angle (radians)
  const decl =
    0.006918 -
    0.399912 * Math.cos(gamma) +
    0.070257 * Math.sin(gamma) -
    0.006758 * Math.cos(2 * gamma) +
    0.000907 * Math.sin(2 * gamma) -
    0.002697 * Math.cos(3 * gamma) +
    0.00148 * Math.sin(3 * gamma)

  const timeOffset = eqtime + 4 * lng
  const trueSolarTime = hoursUtc * 60 + timeOffset
  const hourAngleDeg = trueSolarTime / 4 - 180
  const hourAngle = hourAngleDeg * rad
  const latRad = lat * rad

  const cosZenith =
    Math.sin(latRad) * Math.sin(decl) +
    Math.cos(latRad) * Math.cos(decl) * Math.cos(hourAngle)
  const clamped = Math.max(-1, Math.min(1, cosZenith))
  const zenithDeg = Math.acos(clamped) / rad
  return 90 - zenithDeg
}

/**
 * Returns true when the sun is below -1.0° (around civil dusk / sunset -> sunrise).
 */
export function isNightAt(lat: number, lng: number, date: Date = new Date()): boolean {
  return computeSolarElevationDegrees(lat, lng, date) < -1.0
}

const TUNNEL_KEYWORDS = [
  'tunnel',
  'souterrain',
  'passage inférieur',
  'passage inferieur',
  'tranchée couverte',
  'tranchee couverte',
  'viaduc couvert',
]

export function isManeuverInTunnel(instruction?: string, streetNames?: string[]): boolean {
  const haystack = [instruction ?? '', ...(streetNames ?? [])].join(' ').toLowerCase()
  if (!haystack.trim()) return false
  return TUNNEL_KEYWORDS.some((kw) => haystack.includes(kw))
}

export function isFeatureTunnelOrUnderpass(
  layerId: string,
  props: Record<string, unknown> | undefined | null,
): boolean {
  if (!props) return false
  const lid = layerId.toLowerCase()
  const isTransportLayer =
    lid.includes('road') ||
    lid.includes('transport') ||
    lid.includes('highway') ||
    lid.includes('tunnel') ||
    lid.includes('bridge') ||
    lid.includes('motorway') ||
    lid.includes('trunk') ||
    lid.includes('street') ||
    lid.includes('path')

  if (!isTransportLayer) return false

  if (lid.includes('tunnel')) return true

  const brunnel = String(props.brunnel ?? '').toLowerCase()
  if (brunnel === 'tunnel') return true

  const structure = String(props.structure ?? '').toLowerCase()
  if (structure === 'tunnel') return true

  const tunnel = props.tunnel
  if (tunnel === 1 || tunnel === true || String(tunnel ?? '').toLowerCase() === 'yes') {
    return true
  }

  const covered = String(props.covered ?? '').toLowerCase()
  if (covered === 'yes' || covered === 'arcade') return true

  const layer = props.layer
  if (typeof layer === 'number' && layer < 0) return true
  if (typeof layer === 'string' && layer.trim() !== '' && Number(layer) < 0) return true

  return false
}
