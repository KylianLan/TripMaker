<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { AlertCircle, Minus, Plus } from 'lucide-vue-next'
import AuthLayout from '@/layouts/AuthLayout.vue'
import AppButton from '@/components/common/AppButton.vue'
import { registerSchema } from '@/schemas/auth'
import { useAuthStore } from '@/stores/auth'
import { extractApiError } from '@/utils/errors'

const router = useRouter()
const auth = useAuthStore()

const name = ref('')
const email = ref('')
const password = ref('')
const defaultCarCapacity = ref(5)
const fieldErrors = ref<Record<string, string>>({})
const formError = ref<string | null>(null)

function stepCapacity(delta: number): void {
  defaultCarCapacity.value = Math.max(1, Math.min(9, defaultCarCapacity.value + delta))
}

async function handleSubmit(): Promise<void> {
  fieldErrors.value = {}
  formError.value = null

  const parsed = registerSchema.safeParse({
    name: name.value,
    email: email.value,
    password: password.value,
    default_car_capacity: defaultCarCapacity.value,
  })
  if (!parsed.success) {
    for (const issue of parsed.error.issues) {
      const key = String(issue.path[0] ?? 'form')
      if (!fieldErrors.value[key]) fieldErrors.value[key] = issue.message
    }
    return
  }

  try {
    await auth.register(parsed.data)
    void router.replace('/verify-email')
  } catch (err) {
    formError.value = extractApiError(err, 'Inscription impossible.').message
  }
}
</script>

<template>
  <AuthLayout>
    <div class="auth-heading">
      <h1>Créer un compte</h1>
      <p class="secondary">Un courriel de confirmation activera votre accès.</p>
    </div>

    <div v-if="formError" class="banner banner-danger">
      <AlertCircle :size="16" :stroke-width="1.5" />
      <span>{{ formError }}</span>
    </div>

    <form class="form" novalidate @submit.prevent="handleSubmit">
      <div class="field">
        <label class="field-label" for="reg-name">Nom ou prénom</label>
        <input
          id="reg-name"
          v-model="name"
          type="text"
          class="input"
          :class="{ 'has-error': fieldErrors.name }"
          placeholder="Kylian"
          autocomplete="name"
        />
        <span v-if="fieldErrors.name" class="field-error">{{ fieldErrors.name }}</span>
      </div>

      <div class="field">
        <label class="field-label" for="reg-email">Adresse e-mail</label>
        <input
          id="reg-email"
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
        <label class="field-label" for="reg-password">Mot de passe</label>
        <input
          id="reg-password"
          v-model="password"
          type="password"
          class="input"
          :class="{ 'has-error': fieldErrors.password }"
          placeholder="Au moins 8 caractères"
          autocomplete="new-password"
        />
        <span v-if="fieldErrors.password" class="field-error">{{ fieldErrors.password }}</span>
      </div>

      <div class="capacity-box">
        <div class="capacity-text">
          <span class="field-label">Places de votre voiture</span>
          <span class="field-hint">Utilisé par défaut pour vos voyages en voiture</span>
        </div>
        <div class="stepper">
          <button
            type="button"
            class="stepper-btn"
            aria-label="Diminuer"
            :disabled="defaultCarCapacity <= 1"
            @click="stepCapacity(-1)"
          >
            <Minus :size="15" :stroke-width="1.5" />
          </button>
          <span class="stepper-val tabular">{{ defaultCarCapacity }}</span>
          <button
            type="button"
            class="stepper-btn"
            aria-label="Augmenter"
            :disabled="defaultCarCapacity >= 9"
            @click="stepCapacity(1)"
          >
            <Plus :size="15" :stroke-width="1.5" />
          </button>
        </div>
      </div>

      <AppButton type="submit" variant="primary" size="lg" block :loading="auth.loading">
        Créer mon compte
      </AppButton>
    </form>

    <div class="auth-switch">
      Déjà inscrit ?
      <RouterLink to="/login">Se connecter</RouterLink>
    </div>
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

.capacity-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.capacity-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.stepper {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.stepper-btn {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.stepper-val {
  min-width: 22px;
  text-align: center;
  font-size: 15px;
  font-weight: 600;
}

.auth-switch {
  text-align: center;
  font-size: 13px;
  color: var(--text-secondary);
}

.auth-switch a {
  font-weight: 500;
}
</style>
