import { isAndroid, isTauri } from '@/utils/platform'

export { isAndroid, isTauri }

let wakeLockSentinel: WakeLockSentinel | null = null

function stringToBase64(content: string): string {
  const bytes = new TextEncoder().encode(content)
  let binary = ''
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i])
  }
  return btoa(binary)
}

export function isTtsReady(): boolean {
  if (window.TripMakerAndroid?.isTtsReady) {
    try {
      return window.TripMakerAndroid.isTtsReady()
    } catch {
      return false
    }
  }
  return typeof window !== 'undefined' && 'speechSynthesis' in window
}

export function speak(text: string, lang = 'fr-FR'): void {
  if (!text) return
  if (window.TripMakerAndroid?.speak) {
    try {
      window.TripMakerAndroid.speak(text, lang)
      return
    } catch {
      // Fallback to Web Speech API
    }
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel()
      const utter = new SpeechSynthesisUtterance(text)
      utter.lang = lang
      utter.rate = 1.0
      window.speechSynthesis.speak(utter)
    } catch {
      // Ignore synthesis errors silently
    }
  }
}

export function stopSpeaking(): void {
  if (window.TripMakerAndroid?.stopSpeaking) {
    try {
      window.TripMakerAndroid.stopSpeaking()
      return
    } catch {
      // fallback
    }
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel()
    } catch {
      // ignore
    }
  }
}

export async function setKeepScreenOn(keepOn: boolean): Promise<void> {
  if (window.TripMakerAndroid?.setKeepScreenOn) {
    try {
      window.TripMakerAndroid.setKeepScreenOn(keepOn)
      return
    } catch {
      // fallback
    }
  }
  if (typeof navigator !== 'undefined' && 'wakeLock' in navigator) {
    try {
      if (keepOn) {
        if (!wakeLockSentinel) {
          wakeLockSentinel = await navigator.wakeLock.request('screen')
          wakeLockSentinel.addEventListener('release', () => {
            wakeLockSentinel = null
          })
        }
      } else if (wakeLockSentinel) {
        await wakeLockSentinel.release()
        wakeLockSentinel = null
      }
    } catch {
      // Wake lock denied or unsupported
    }
  }
}

export function setSystemBarsDark(dark: boolean): void {
  if (window.TripMakerAndroid?.setSystemBarsDark) {
    try {
      window.TripMakerAndroid.setSystemBarsDark(dark)
    } catch {
      // ignore
    }
  }
}

export function hasSystemPowerSaveDetection(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.TripMakerAndroid?.isPowerSaveMode === 'function'
  )
}

export function isPowerSaveMode(): boolean {
  if (window.TripMakerAndroid?.isPowerSaveMode) {
    try {
      return window.TripMakerAndroid.isPowerSaveMode()
    } catch {
      return false
    }
  }
  return false
}

export async function openUri(uri: string): Promise<boolean> {
  if (window.TripMakerAndroid?.openUri) {
    try {
      const ok = window.TripMakerAndroid.openUri(uri)
      if (ok) return true
    } catch {
      // fallback
    }
  }
  if (isTauri()) {
    try {
      const opener = await import('@tauri-apps/plugin-opener')
      await opener.openUrl(uri)
      return true
    } catch {
      // fallback
    }
  }
  window.open(uri, '_blank', 'noopener,noreferrer')
  return true
}

function triggerBlobDownload(filename: string, content: string, mimeType: string): void {
  const blob = new Blob([content], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function shareFile(
  filename: string,
  content: string,
  mimeType = 'application/gpx+xml',
): Promise<boolean> {
  if (window.TripMakerAndroid?.shareFile) {
    try {
      return window.TripMakerAndroid.shareFile(filename, stringToBase64(content), mimeType)
    } catch {
      // fallback
    }
  }
  if (typeof navigator !== 'undefined' && 'share' in navigator) {
    try {
      const file = new File([content], filename, { type: mimeType })
      if (navigator.canShare?.({ files: [file] })) {
        await navigator.share({ files: [file], title: filename })
        return true
      }
    } catch {
      // user cancelled or unsupported
    }
  }
  triggerBlobDownload(filename, content, mimeType)
  return true
}

export async function saveToDownloads(
  filename: string,
  content: string,
  mimeType = 'application/gpx+xml',
): Promise<boolean> {
  if (window.TripMakerAndroid?.saveToDownloads) {
    try {
      return window.TripMakerAndroid.saveToDownloads(filename, stringToBase64(content), mimeType)
    } catch {
      // fallback
    }
  }
  triggerBlobDownload(filename, content, mimeType)
  return true
}
