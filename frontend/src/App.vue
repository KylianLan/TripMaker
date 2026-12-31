<script setup lang="ts">
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '@/layouts/AppLayout.vue'
import AppToast from '@/components/common/AppToast.vue'
import { setStoredToken } from '@/api/client'
import {
  checkNewHistoryTrips,
  ensureNotificationPermission,
  notifyTripGenerated,
} from '@/composables/useNotifications'
import { useAuthStore } from '@/stores/auth'
import { useLiveStore } from '@/stores/live'
import { useSettingsStore } from '@/stores/settings'
import { useTripsStore } from '@/stores/trips'
import { isTauri } from '@/utils/platform'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const liveStore = useLiveStore()
const settings = useSettingsStore()
const tripsStore = useTripsStore()

let lastHistoryCheckAt = 0
let globalPollTimer: number | null = null
let knownActiveJobs = new Map<string, string>()
let appUnmounted = false

async function runHistoryCheck(force = false): Promise<void> {
  if (!auth.isAuthenticated || !auth.isVerified || !settings.notificationsEnabled) return
  const now = Date.now()
  if (!force && now - lastHistoryCheckAt < 5 * 60 * 1000) return
  lastHistoryCheckAt = now
  await checkNewHistoryTrips()
}

function scheduleGlobalJobPoll(): void {
  if (globalPollTimer !== null) {
    clearTimeout(globalPollTimer)
    globalPollTimer = null
  }
  if (appUnmounted || !auth.isAuthenticated || !auth.isVerified) return
  if (knownActiveJobs.size === 0) return

  globalPollTimer = window.setTimeout(async () => {
    if (appUnmounted || !auth.isAuthenticated || !auth.isVerified) return
    try {
      const latest = await tripsStore.fetchGenerationJobs()
      const nextActive = new Map<string, string>()
      const failedIds = new Set<string>()
      for (const j of latest) {
        if (j.status === 'failed') {
          failedIds.add(j.job_id)
        } else if (j.status !== 'completed') {
          nextActive.set(j.job_id, j.start_label)
        }
      }

      let anyCompleted = false
      for (const [id, label] of knownActiveJobs.entries()) {
        if (!nextActive.has(id) && !failedIds.has(id)) {
          anyCompleted = true
          void notifyTripGenerated(id, label)
        }
      }
      knownActiveJobs = nextActive

      if (anyCompleted) {
        await tripsStore.fetchTrips().catch(() => undefined)
      }
    } catch {
      // ignore transient network errors
    } finally {
      scheduleGlobalJobPoll()
    }
  }, 6000)
}

watch(
  () => tripsStore.generationJobs,
  (jobs) => {
    const next = new Map<string, string>()
    for (const j of jobs) {
      if (j.status !== 'failed' && j.status !== 'completed') {
        next.set(j.job_id, j.start_label)
      }
    }
    knownActiveJobs = next
    if (next.size > 0 && globalPollTimer === null) {
      scheduleGlobalJobPoll()
    }
  },
  { deep: true },
)

const handleVisibilityChange = (): void => {
  if (document.visibilityState === 'visible') {
    void runHistoryCheck(false)
  }
}

const handleOnline = (): void => {
  if (auth.isAuthenticated && auth.isVerified) {
    void liveStore.flushPendingSync()
  }
}

const layoutMode = computed(() => String(route.meta.layout ?? 'app'))

async function handleDeepLinkUrl(rawUrl: string): Promise<void> {
  try {
    const parsed = new URL(rawUrl)
    if (parsed.protocol !== 'tripmaker:') return
    const target = parsed.host || parsed.pathname.replace(/^\/+/, '')
    const token = parsed.searchParams.get('token')
    if (!token) return

    if (target === 'verify') {
      await router.push({ path: '/verify-email', query: { token } })
    } else if (target === 'auth') {
      auth.token = token
      setStoredToken(token)
      try {
        await auth.fetchMe()
        settings.notify('Connexion réussie.', 'success')
        await router.replace('/')
      } catch {
        settings.notify('Jeton de connexion invalide.', 'danger')
      }
    }
  } catch {
    // ignore malformed deep link
  }
}

onMounted(async () => {
  if (isTauri()) {
    try {
      const deepLink = await import('@tauri-apps/plugin-deep-link')
      await deepLink.onOpenUrl((urls) => {
        for (const u of urls) {
          void handleDeepLinkUrl(u)
        }
      })
    } catch {
      // plugin optional in web / unconfigured hosts
    }
    if (auth.isAuthenticated && settings.notificationsEnabled) {
      void ensureNotificationPermission()
    }
  }
  document.addEventListener('visibilitychange', handleVisibilityChange)
  window.addEventListener('online', handleOnline)
  void liveStore.refreshPendingCounts().then(() => {
    if (auth.isAuthenticated && auth.isVerified && navigator.onLine) {
      void liveStore.flushPendingSync()
    }
  })
  void runHistoryCheck(true)
})

onUnmounted(() => {
  appUnmounted = true
  if (globalPollTimer !== null) {
    clearTimeout(globalPollTimer)
    globalPollTimer = null
  }
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  window.removeEventListener('online', handleOnline)
})
</script>

<template>
  <template v-if="layoutMode === 'auth' || layoutMode === 'nav'">
    <RouterView />
  </template>
  <AppLayout v-else>
    <RouterView />
  </AppLayout>
  <AppToast />
</template>
