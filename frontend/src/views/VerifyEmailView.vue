<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AlertCircle, CheckCircle2, Mail } from 'lucide-vue-next'
import AuthLayout from '@/layouts/AuthLayout.vue'
import AppButton from '@/components/common/AppButton.vue'
import { verifyEmailSchema } from '@/schemas/auth'
import { useAuthStore } from '@/stores/auth'
import { useSettingsStore } from '@/stores/settings'
import { extractApiError } from '@/utils/errors'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const settings = useSettingsStore()

const tokenInput = ref('')
const verified = ref(false)
const resending = ref(false)
const checking = ref(false)
const error = ref<string | null>(null)

async function handleVerify(): Promise<void> {
  error.value = null
  const parsed = verifyEmailSchema.safeParse({ token: tokenInput.value })
  if (!parsed.success) {
    error.value = parsed.error.issues[0]?.message ?? 'Jeton invalide.'
    return
  }

  try {
    await auth.verifyEmail(parsed.data.token)
    verified.value = true
    settings.notify('Adresse e-mail confirmée.', 'success')
    if (auth.isAuthenticated) {
      setTimeout(() => void router.replace('/'), 600)
    } else {
      setTimeout(() => void router.replace('/login'), 900)
    }
  } catch (err) {
    error.value = extractApiError(err, 'Jeton invalide ou expiré.').message
  }
}

async function handleResend(): Promise<void> {
  resending.value = true
  error.value = null
  try {
    await auth.resendVerification()
    settings.notify('Un nouveau courriel de validation a été envoyé.', 'success')
  } catch (err) {
    error.value = extractApiError(err, 'Impossible de renvoyer le courriel.').message
  } finally {
    resending.value = false
  }
}

async function handleCheckStatus(): Promise<void> {
  checking.value = true
  error.value = null
  try {
    if (!auth.isAuthenticated) {
      void router.push('/login')
      return
    }
    await auth.fetchMe()
    if (auth.isVerified) {
      settings.notify('Compte actif.', 'success')
      void router.replace('/')
    } else {
      settings.notify('Adresse e-mail toujours en attente de validation.', 'info')
    }
  } catch (err) {
    error.value = extractApiError(err, 'Vérification impossible.').message
  } finally {
    checking.value = false
  }
}

async function handleLogout(): Promise<void> {
  await auth.logout()
  void router.replace('/login')
}

onMounted(() => {
  const queryToken = route.query.token
  if (typeof queryToken === 'string' && queryToken.length > 0) {
    tokenInput.value = queryToken
    void handleVerify()
  }
})
</script>

<template>
  <AuthLayout>
    <div class="verify-icon">
      <CheckCircle2 v-if="verified" :size="24" :stroke-width="1.5" class="icon-success" />
      <Mail v-else :size="24" :stroke-width="1.5" />
    </div>

    <div class="auth-heading">
      <h1>{{ verified ? 'Compte activé' : 'Valider votre adresse e-mail' }}</h1>
      <p class="secondary">
        <template v-if="verified">
          Votre adresse est confirmée. Redirection en cours.
        </template>
        <template v-else>
          Un courriel de confirmation a été envoyé
          <strong v-if="auth.pendingVerifyEmail || auth.user?.email">
            à {{ auth.pendingVerifyEmail || auth.user?.email }}
          </strong>.
          Ouvrez le lien reçu ou collez le jeton ci-dessous.
        </template>
      </p>
    </div>

    <div v-if="error" class="banner banner-danger">
      <AlertCircle :size="16" :stroke-width="1.5" />
      <span>{{ error }}</span>
    </div>

    <form v-if="!verified" class="form" @submit.prevent="handleVerify">
      <div class="field">
        <label class="field-label" for="verify-token">Jeton de validation</label>
        <input
          id="verify-token"
          v-model="tokenInput"
          type="text"
          class="input tabular"
          placeholder="Coller le jeton reçu par courriel"
          autocomplete="off"
        />
      </div>

      <AppButton type="submit" variant="primary" block :loading="auth.loading">
        Valider mon adresse
      </AppButton>
    </form>

    <div v-if="!verified" class="actions">
      <AppButton variant="secondary" block :loading="resending" @click="handleResend">
        Renvoyer le courriel
      </AppButton>
      <AppButton variant="ghost" block :loading="checking" @click="handleCheckStatus">
        Vérifier le statut
      </AppButton>
      <AppButton variant="ghost" block @click="handleLogout">
        Retour à la connexion
      </AppButton>
    </div>
  </AuthLayout>
</template>

<style scoped>
.verify-icon {
  width: 48px;
  height: 48px;
  border-radius: var(--radius-control);
  background: var(--accent-soft);
  color: var(--accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.icon-success {
  color: var(--success);
}

.auth-heading {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.auth-heading p {
  font-size: 13.5px;
  line-height: 1.45;
}

.form,
.actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
</style>
