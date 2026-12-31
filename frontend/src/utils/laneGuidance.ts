import type {
  LaneDirection,
  LaneGuidanceItem,
  TransportMode,
  ValhallaEdgeAttr,
  ValhallaManeuver,
} from '@/types'

export interface FlattenedEdgeAttr extends ValhallaEdgeAttr {
  globalBeginIndex: number
  globalEndIndex: number
}

const STANDARD_FRENCH_LIMITS = [30, 50, 70, 80, 90, 110, 130]

const LEFT_DIRECTIONS = new Set<LaneDirection>(['left', 'slight_left', 'uturn_left'])
const RIGHT_DIRECTIONS = new Set<LaneDirection>(['right', 'slight_right', 'uturn_right'])

export function maneuverTypeToDirection(maneuverType?: number): LaneDirection {
  switch (maneuverType) {
    case 15:
    case 16:
      return 'left'
    case 14:
    case 19:
    case 21:
    case 24:
      return 'slight_left'
    case 10:
    case 11:
      return 'right'
    case 9:
    case 18:
    case 20:
    case 23:
      return 'slight_right'
    case 12:
      return 'uturn_right'
    case 13:
      return 'uturn_left'
    default:
      return 'straight'
  }
}

function parseDirectionToken(token: string): LaneDirection | null {
  const t = token.trim().toLowerCase()
  if (!t || t === 'none' || t === 'merge_to_left' || t === 'merge_to_right') return null
  if (t === 'through' || t === 'straight') return 'straight'
  if (t === 'slight_left' || t === 'slight left') return 'slight_left'
  if (t === 'sharp_left' || t === 'sharp left' || t === 'left') return 'left'
  if (t === 'slight_right' || t === 'slight right') return 'slight_right'
  if (t === 'sharp_right' || t === 'sharp right' || t === 'right') return 'right'
  if (t === 'reverse_left' || t === 'uturn_left' || t === 'left_reverse') return 'uturn_left'
  if (t === 'reverse_right' || t === 'uturn_right' || t === 'right_reverse' || t === 'reverse') {
    return 'uturn_right'
  }
  return null
}

// Valhalla turn_lanes bitmask (when encoded as object with directions_mask)
function parseDirectionsMask(mask: number): LaneDirection[] {
  const dirs: LaneDirection[] = []
  if (mask & 1) dirs.push('straight')
  if (mask & 2) dirs.push('slight_right')
  if (mask & 4) dirs.push('right')
  if (mask & 8) dirs.push('right') // sharp_right
  if (mask & 16) dirs.push('uturn_right')
  if (mask & 32) dirs.push('uturn_left')
  if (mask & 64) dirs.push('left') // sharp_left
  if (mask & 128) dirs.push('left')
  if (mask & 256) dirs.push('slight_left')
  return Array.from(new Set(dirs))
}

function parseTurnLaneEntry(raw: unknown): {
  directions: LaneDirection[]
  explicitActive: boolean | null
} {
  if (typeof raw === 'string') {
    const parsed = raw
      .split(/[;|,]/)
      .map(parseDirectionToken)
      .filter((d): d is LaneDirection => d !== null)
    return {
      directions: parsed.length > 0 ? Array.from(new Set(parsed)) : ['straight'],
      explicitActive: null,
    }
  }

  if (raw && typeof raw === 'object') {
    const obj = raw as Record<string, unknown>
    let directions: LaneDirection[] = []

    if (typeof obj.directions_mask === 'number') {
      directions = parseDirectionsMask(obj.directions_mask)
    } else if (Array.isArray(obj.directions)) {
      directions = obj.directions
        .map((d) => (typeof d === 'string' ? parseDirectionToken(d) : null))
        .filter((d): d is LaneDirection => d !== null)
    } else if (typeof obj.indications === 'string') {
      directions = obj.indications
        .split(/[;|,]/)
        .map(parseDirectionToken)
        .filter((d): d is LaneDirection => d !== null)
    }

    let explicitActive: boolean | null = null
    if (typeof obj.active === 'boolean') {
      explicitActive = obj.active
    } else if (obj.state === 'valid' || obj.state === 'active') {
      explicitActive = true
    } else if (obj.state === 'invalid') {
      explicitActive = false
    }

    return {
      directions: directions.length > 0 ? Array.from(new Set(directions)) : ['straight'],
      explicitActive,
    }
  }

  return { directions: ['straight'], explicitActive: null }
}

function matchesTargetDirection(directions: LaneDirection[], target: LaneDirection): boolean {
  if (directions.includes(target)) return true
  if (target === 'slight_left' && directions.includes('left')) return true
  if (target === 'left' && directions.includes('slight_left')) return true
  if (target === 'slight_right' && directions.includes('right')) return true
  if (target === 'right' && directions.includes('slight_right')) return true
  if (target === 'uturn_left' && directions.includes('left')) return true
  if (target === 'uturn_right' && directions.includes('right')) return true
  return false
}

export function computeLaneGuidance(
  edge: FlattenedEdgeAttr | null,
  nextManeuver: ValhallaManeuver | null,
  distanceToNextManeuver: number,
): LaneGuidanceItem[] {
  if (!edge) return []

  const rawDir = maneuverTypeToDirection(nextManeuver?.type)
  const targetDir: LaneDirection = distanceToNextManeuver <= 500 ? rawDir : 'straight'

  if (Array.isArray(edge.tl) && edge.tl.length >= 2) {
    const parsed = edge.tl.slice(0, 6).map(parseTurnLaneEntry)
    const items: LaneGuidanceItem[] = parsed.map(({ directions, explicitActive }) => {
      const matched = matchesTargetDirection(directions, targetDir)
      const active = explicitActive !== null ? explicitActive : matched
      return {
        directions,
        activeDirection: active ? (directions.includes(targetDir) ? targetDir : directions[0]) : null,
        active,
      }
    })

    // Ensure at least one lane is active
    if (!items.some((item) => item.active)) {
      if (LEFT_DIRECTIONS.has(targetDir)) {
        items[0].active = true
        items[0].activeDirection = items[0].directions[0]
      } else if (RIGHT_DIRECTIONS.has(targetDir)) {
        const last = items[items.length - 1]
        last.active = true
        last.activeDirection = last.directions[0]
      } else {
        for (const item of items) {
          if (item.directions.includes('straight')) {
            item.active = true
            item.activeDirection = 'straight'
          }
        }
        if (!items.some((item) => item.active)) {
          for (const item of items) {
            item.active = true
            item.activeDirection = item.directions[0]
          }
        }
      }
    }

    return items
  }

  if (edge.lc && edge.lc >= 2) {
    const n = Math.min(Math.max(edge.lc, 2), 5)
    const items: LaneGuidanceItem[] = []
    if (distanceToNextManeuver <= 450 && LEFT_DIRECTIONS.has(rawDir)) {
      for (let i = 0; i < n; i++) {
        items.push(
          i === 0
            ? { directions: [rawDir], activeDirection: rawDir, active: true }
            : { directions: ['straight'], activeDirection: null, active: false },
        )
      }
      return items
    }
    if (distanceToNextManeuver <= 450 && RIGHT_DIRECTIONS.has(rawDir)) {
      for (let i = 0; i < n; i++) {
        items.push(
          i === n - 1
            ? { directions: [rawDir], activeDirection: rawDir, active: true }
            : { directions: ['straight'], activeDirection: null, active: false },
        )
      }
      return items
    }
    for (let i = 0; i < n; i++) {
      items.push({ directions: ['straight'], activeDirection: 'straight', active: true })
    }
    return items
  }

  return []
}

function snapToFrenchSpeedLimit(kmh: number): number {
  let best = STANDARD_FRENCH_LIMITS[0]
  let bestDiff = Math.abs(kmh - best)
  for (const limit of STANDARD_FRENCH_LIMITS) {
    const diff = Math.abs(kmh - limit)
    if (diff < bestDiff) {
      bestDiff = diff
      best = limit
    }
  }
  return best
}

export function resolveSpeedLimitKmh(
  edge: FlattenedEdgeAttr | null,
  currentManeuver: ValhallaManeuver | null,
  transportMode: TransportMode,
): number | null {
  if (transportMode === 'bike') return null
  if (edge?.sl && edge.sl > 0) {
    return Math.round(edge.sl)
  }
  if (edge?.sp && edge.sp > 0) {
    return snapToFrenchSpeedLimit(edge.sp)
  }
  if (currentManeuver && currentManeuver.time >= 5 && currentManeuver.length >= 0.05) {
    const avgKmh = (currentManeuver.length / currentManeuver.time) * 3600
    if (avgKmh >= 15 && avgKmh <= 160) {
      return snapToFrenchSpeedLimit(avgKmh)
    }
  }
  return null
}
