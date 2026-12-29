export function isTauri(): boolean {
  if (typeof window === 'undefined') return false
  return '__TAURI_INTERNALS__' in window
}

export function isAndroid(): boolean {
  if (typeof window === 'undefined') return false
  if (window.TripMakerAndroid) return true
  return /android/i.test(navigator.userAgent)
}

export function isIOS(): boolean {
  if (typeof navigator === 'undefined') return false
  return /iphone|ipad|ipod/i.test(navigator.userAgent)
}

export function isMobileViewport(): boolean {
  if (typeof window === 'undefined') return false
  return window.matchMedia('(max-width: 900px)').matches
}

export function getDeviceName(): string {
  if (isTauri() && isAndroid()) return 'Android Tauri'
  if (isTauri() && isIOS()) return 'iOS Tauri'
  if (isTauri()) return 'Desktop Tauri'
  if (isAndroid()) return 'Android Web'
  if (isIOS()) return 'iOS Web'
  const ua = typeof navigator !== 'undefined' ? navigator.userAgent : ''
  if (/firefox/i.test(ua)) return 'Firefox Web'
  if (/chrome/i.test(ua)) return 'Chrome Web'
  if (/safari/i.test(ua)) return 'Safari Web'
  return 'Navigateur Web'
}
