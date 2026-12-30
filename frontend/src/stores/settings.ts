import { defineStore } from 'pinia'
import { ref } from 'vue'
import { getCurrentServerOrigin, getServerOverride, probeServerHealth, setServerOverride } from '@/api/client'
import type { ToastMessage } from '@/types'

const VOICE_KEY = 'tm_voice_enabled'
const NOTIF_KEY = 'tm_notifications_enabled'

export const useSettingsStore = defineStore('settings', () => {
  const voiceEnabled = ref(localStorage.getItem(VOICE_KEY) !== 'false')
  const notificationsEnabled = ref(localStorage.getItem(NOTIF_KEY) !== 'false')
  const serverOverride = ref(getServerOverride())
  const activeServerUrl = ref(getCurrentServerOrigin())
  const serverReachable = ref<boolean | null>(null)
  const toasts = ref<ToastMessage[]>([])
  let nextToastId = 1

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
    serverOverride,
    activeServerUrl,
    serverReachable,
    toasts,
    setVoiceEnabled,
    setNotificationsEnabled,
    updateServerUrl,
    testServer,
    notify,
    dismissToast,
  }
})
