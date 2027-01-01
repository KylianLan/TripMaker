import { onUnmounted, ref } from 'vue'

interface WebkitOrientationEvent extends DeviceOrientationEvent {
  webkitCompassHeading?: number
}

function normalizeDegrees(deg: number): number {
  return ((deg % 360) + 360) % 360
}

function shortestAngleDelta(from: number, to: number): number {
  let delta = normalizeDegrees(to) - normalizeDegrees(from)
  if (delta > 180) delta -= 360
  if (delta < -180) delta += 360
  return delta
}

function getScreenOrientationAngle(): number {
  if (typeof window === 'undefined') return 0
  const angle = window.screen?.orientation?.angle
  if (typeof angle === 'number' && !Number.isNaN(angle)) {
    return angle
  }
  const legacy = (window as unknown as { orientation?: number }).orientation
  return typeof legacy === 'number' && !Number.isNaN(legacy) ? legacy : 0
}

export function useCompass() {
  const heading = ref<number | null>(null)
  let listening = false
  let usingAbsoluteEvent = false
  let smoothed: number | null = null

  function applyHeading(rawHeading: number): void {
    const target = normalizeDegrees(rawHeading)
    if (smoothed === null) {
      smoothed = target
      heading.value = target
      return
    }
    const delta = shortestAngleDelta(smoothed, target)
    if (Math.abs(delta) < 1.5) return
    smoothed = normalizeDegrees(smoothed + delta * 0.25)
    heading.value = smoothed
  }

  function extractHeading(event: WebkitOrientationEvent, isAbsoluteSource: boolean): number | null {
    if (typeof event.webkitCompassHeading === 'number' && !Number.isNaN(event.webkitCompassHeading)) {
      return event.webkitCompassHeading
    }
    if ((isAbsoluteSource || event.absolute === true) && typeof event.alpha === 'number' && !Number.isNaN(event.alpha)) {
      const screenAngle = getScreenOrientationAngle()
      return normalizeDegrees(360 - event.alpha + screenAngle)
    }
    return null
  }

  const handleAbsolute = (event: Event): void => {
    const deg = extractHeading(event as WebkitOrientationEvent, true)
    if (deg !== null) {
      usingAbsoluteEvent = true
      applyHeading(deg)
    }
  }

  const handleOrientation = (event: Event): void => {
    if (usingAbsoluteEvent) return
    const deg = extractHeading(event as WebkitOrientationEvent, false)
    if (deg !== null) {
      applyHeading(deg)
    }
  }

  function start(): void {
    if (listening || typeof window === 'undefined' || !('DeviceOrientationEvent' in window)) return
    listening = true
    usingAbsoluteEvent = false
    window.addEventListener('deviceorientationabsolute', handleAbsolute, true)
    window.addEventListener('deviceorientation', handleOrientation, true)
  }

  function stop(): void {
    if (!listening || typeof window === 'undefined') return
    listening = false
    window.removeEventListener('deviceorientationabsolute', handleAbsolute, true)
    window.removeEventListener('deviceorientation', handleOrientation, true)
  }

  async function requestPermission(): Promise<void> {
    if (typeof window === 'undefined' || !('DeviceOrientationEvent' in window)) return
    const ctor = DeviceOrientationEvent as unknown as {
      requestPermission?: () => Promise<'granted' | 'denied'>
    }
    if (typeof ctor.requestPermission === 'function') {
      try {
        const result = await ctor.requestPermission()
        if (result === 'granted') {
          start()
        }
      } catch {
        // Ignore permission errors on unsupported or denied contexts
      }
      return
    }
    start()
  }

  onUnmounted(() => {
    stop()
  })

  return {
    heading,
    start,
    stop,
    requestPermission,
  }
}
