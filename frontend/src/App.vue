<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '@/layouts/AppLayout.vue'
import AppToast from '@/components/common/AppToast.vue'
import { setStoredToken } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { useSettingsStore } from '@/stores/settings'
import { isTauri } from '@/utils/platform'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const settings = useSettingsStore()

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
  }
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
