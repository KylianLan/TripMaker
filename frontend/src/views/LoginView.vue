<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { AlertCircle, ChevronDown, Server } from 'lucide-vue-next'
import AuthLayout from '@/layouts/AuthLayout.vue'
import AppButton from '@/components/common/AppButton.vue'
import ServerConfigModal from '@/components/common/ServerConfigModal.vue'
import { loginSchema } from '@/schemas/auth'
import { useAuthStore } from '@/stores/auth'
import { useSettingsStore } from '@/stores/settings'
import { extractApiError } from '@/utils/errors'
import { getDeviceName } from '@/utils/platform'

const router = useRouter()
const auth = useAuthStore()
const settings = useSettingsStore()

const email = ref('')
const password = ref('')
const fieldErrors = ref<{ email?: string; password?: string }>({})
const formError = ref<string | null>(null)
const showAdvanced = ref(false)
const showServerModal = ref(false)

async function handleSubmit(): Promise<void> {
  fieldErrors.value = {}
  formError.value = null

  const parsed = loginSchema.safeParse({ email: email.value, password: password.value })
  if (!parsed.success) {
    for (const issue of parsed.error.issues) {
      const key = issue.path[0] as 'email' | 'password'
      if (!fieldErrors.value[key]) fieldErrors.value[key] = issue.message
    }
    return
  }

  try {
    await auth.login({
      email: parsed.data.email,
      password: parsed.data.password,
      device_name: getDeviceName(),
    })
    if (auth.isVerified) {
      void router.replace('/')
    } else {
      void router.replace('/verify-email')
    }
  } catch (err) {
    const info = extractApiError(err, 'Identifiants incorrects.')
    if (info.isUnverified) {
      auth.pendingVerifyEmail = parsed.data.email
      localStorage.setItem('tm_pending_verify_email', parsed.data.email)
      void router.push('/verify-email')
      return
    }
    formError.value = info.message
  }
}

function handleGoogleInfo(): void {
  settings.notify(
    'Connexion Google configurée via jeton OAuth sur le serveur.',
    'info',
  )
}
</script>

<template>
  <AuthLayout>
    <div class="auth-heading">
      <h1>Connexion</h1>
      <p class="secondary">Retrouvez vos roadtrips et vos itinéraires hors-ligne.</p>
    </div>

    <div v-if="formError" class="banner banner-danger">
      <AlertCircle :size="16" :stroke-width="1.5" />
      <span>{{ formError }}</span>
    </div>

    <form class="form" novalidate @submit.prevent="handleSubmit">
      <div class="field">
        <label class="field-label" for="login-email">Adresse e-mail</label>
        <input
          id="login-email"
          v-model="email"
          type="email"
          class="input"
          :class="{ 'has-error': fieldErrors.email }"
          placeholder="nom@exemple.fr"
          autocomplete="email"
        />
        <span v-if="fieldErrors.email" class="field-error">{{ fieldErrors.email }}</span>
      </div>

      <div class="field">
        <label class="field-label" for="login-password">Mot de passe</label>
        <input
          id="login-password"
          v-model="password"
          type="password"
          class="input"
          :class="{ 'has-error': fieldErrors.password }"
          placeholder="Votre mot de passe"
          autocomplete="current-password"
        />
        <span v-if="fieldErrors.password" class="field-error">{{ fieldErrors.password }}</span>
      </div>

      <AppButton type="submit" variant="primary" size="lg" block :loading="auth.loading">
        Se connecter
      </AppButton>
    </form>

    <template v-if="auth.googleEnabled">
      <div class="or-row"><span>ou</span></div>
      <AppButton variant="secondary" block @click="handleGoogleInfo">
        Continuer avec Google
      </AppButton>
    </template>

    <div class="auth-switch">
      Pas encore de compte ?
      <RouterLink to="/register">Créer un compte</RouterLink>
    </div>

    <div class="advanced">
      <button
        type="button"
        class="advanced-toggle"
        :aria-expanded="showAdvanced"
        @click="showAdvanced = !showAdvanced"
      >
        <span>Paramètres avancés</span>
        <ChevronDown :size="15" :stroke-width="1.5" :class="{ rotated: showAdvanced }" />
      </button>
      <div v-if="showAdvanced" class="advanced-body">
        <div class="server-line">
          <span class="muted tabular">
            {{ settings.activeServerUrl || 'Serveur courant (/api/v1)' }}
          </span>
          <AppButton variant="secondary" size="sm" @click="showServerModal = true">
            <Server :size="14" :stroke-width="1.5" />
            Configurer
          </AppButton>
        </div>
      </div>
    </div>

    <ServerConfigModal :open="showServerModal" @close="showServerModal = false" />
  </AuthLayout>
</template>

<style scoped>
.auth-heading {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.auth-heading p {
  font-size: 13px;
}

.form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.or-row {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 12px;
  color: var(--text-muted);
}

.or-row::before,
.or-row::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--border);
}

.auth-switch {
  text-align: center;
  font-size: 13px;
  color: var(--text-secondary);
}

.auth-switch a {
  font-weight: 500;
}

.advanced {
  border-top: 1px solid var(--border);
  padding-top: 12px;
}

.advanced-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: transparent;
  border: none;
  padding: 4px 0;
  font-size: 13px;
  color: var(--text-muted);
}

.advanced-toggle svg {
  transition: transform var(--t-fast) var(--ease);
}

.advanced-toggle svg.rotated {
  transform: rotate(180deg);
}

.advanced-body {
  padding-top: 10px;
}

.server-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 12px;
}
</style>
