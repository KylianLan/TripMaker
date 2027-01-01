import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { getCurrentServerOrigin, getServerOverride, probeServerHealth, setServerOverride } from '@/api/client'
import { setSystemBarsDark } from '@/native/android'
import type { ToastMessage } from '@/types'

export type ThemeMode = 'light' | 'dark' | 'system'

const VOICE_KEY = 'tm_voice_enabled'
const NOTIF_KEY = 'tm_notifications_enabled'
const THEME_KEY = 'tm_theme_mode'

function readStoredThemeMode(): ThemeMode {
  try {
    const raw = localStorage.getItem(THEME_KEY)
    if (raw === 'light' || raw === 'dark' || raw === 'system') {
      return raw
    }
  } catch {
    // ignore
  }
  return 'system'
}

function applyTheme(resolved: 'light' | 'dark'): void {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = resolved
    const meta = document.querySelector('meta[name="theme-color"]')
    if (meta) {
      meta.setAttribute('content', resolved === 'dark' ? '#12110f' : '#f7f4ee')
    }
  }
  setSystemBarsDark(resolved === 'dark')
}

export const useSettingsStore = defineStore('settings', () => {
  const voiceEnabled = ref(localStorage.getItem(VOICE_KEY) !== 'false')
  const notificationsEnabled = ref(localStorage.getItem(NOTIF_KEY) !== 'false')
  const themeMode = ref<ThemeMode>(readStoredThemeMode())
  const mediaQuery =
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(prefers-color-scheme: dark)')
      : null
  const systemPrefersDark = ref<boolean>(mediaQuery ? mediaQuery.matches : false)

  if (mediaQuery) {
    const handleMediaChange = (event: MediaQueryListEvent): void => {
      systemPrefersDark.value = event.matches
    }
    if (typeof mediaQuery.addEventListener === 'function') {
      mediaQuery.addEventListener('change', handleMediaChange)
    } else if (typeof mediaQuery.addListener === 'function') {
      mediaQuery.addListener(handleMediaChange)
    }
  }

  const resolvedTheme = computed<'light' | 'dark'>(() => {
    if (themeMode.value === 'system') {
      return systemPrefersDark.value ? 'dark' : 'light'
    }
    return themeMode.value
  })
  const isDarkTheme = computed<boolean>(() => resolvedTheme.value === 'dark')

  watch(
    resolvedTheme,
    (resolved) => {
      applyTheme(resolved)
    },
    { immediate: true },
  )

  const serverOverride = ref(getServerOverride())
  const activeServerUrl = ref(getCurrentServerOrigin())
  const serverReachable = ref<boolean | null>(null)
  const toasts = ref<ToastMessage[]>([])
  let nextToastId = 1

  function setThemeMode(mode: ThemeMode): void {
    themeMode.value = mode
    try {
      localStorage.setItem(THEME_KEY, mode)
    } catch {
      // ignore
    }
  }

  function setVoiceEnabled(enabled: boolean): void {
    voiceEnabled.value = enabled
    try {
      localStorage.setItem(VOICE_KEY, enabled ? 'true' : 'false')
    } catch {
      // ignore
    }
  }

  function setNotificationsEnabled(enabled: boolean): void {
    notificationsEnabled.value = enabled
    try {
      localStorage.setItem(NOTIF_KEY, enabled ? 'true' : 'false')
    } catch {
      // ignore
    }
  }

  function updateServerUrl(url: string): void {
    setServerOverride(url)
    serverOverride.value = getServerOverride()
    activeServerUrl.value = getCurrentServerOrigin()
  }

  async function testServer(url?: string): Promise<boolean> {
    const target = url !== undefined ? url : activeServerUrl.value
    const ok = await probeServerHealth(target, 3000)
    serverReachable.value = ok
    return ok
  }

  function notify(message: string, kind: ToastMessage['kind'] = 'info', durationMs = 3600): void {
    const id = nextToastId++
    toasts.value.push({ id, message, kind })
    if (durationMs > 0) {
      setTimeout(() => dismissToast(id), durationMs)
    }
  }

  function dismissToast(id: number): void {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }

  return {
    voiceEnabled,
    notificationsEnabled,
    themeMode,
    resolvedTheme,
    isDarkTheme,
    serverOverride,
    activeServerUrl,
    serverReachable,
    toasts,
    setThemeMode,
    setVoiceEnabled,
    setNotificationsEnabled,
    updateServerUrl,
    testServer,
    notify,
    dismissToast,
  }
})
