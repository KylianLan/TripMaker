import { createApp } from 'vue'
import { createPinia } from 'pinia'
import '@/assets/styles/tokens.css'
import '@/assets/styles/base.css'
import App from './App.vue'
import router from './router'
import { registerAuthHandlers, resolveApiBaseUrl } from './api/client'
import { useAuthStore } from './stores/auth'
import { useSettingsStore } from './stores/settings'

async function bootstrap(): Promise<void> {
  const app = createApp(App)
  const pinia = createPinia()
  app.use(pinia)

  const auth = useAuthStore()
  const settings = useSettingsStore()

  registerAuthHandlers({
    onUnauthorized: () => {
      auth.clearSession()
      if (router.currentRoute.value.path !== '/login') {
        settings.notify('Votre session a expiré. Veuillez vous reconnecter.', 'warning')
        void router.replace('/login')
      }
    },
    onUnverified: () => {
      if (router.currentRoute.value.path !== '/verify-email') {
        void router.replace('/verify-email')
      }
    },
  })

  const resolvedUrl = await resolveApiBaseUrl()
  settings.activeServerUrl = settings.serverOverride || resolvedUrl

  app.use(router)
  app.mount('#app')
}

void bootstrap()
