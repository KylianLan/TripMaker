<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Bell,
  CheckCircle2,
  ChevronRight,
  Eye,
  EyeOff,
  HardDrive,
  History,
  LogOut,
  Minus,
  Plus,
  RefreshCw,
  Server,
  Sparkles,
  Trash2,
  Volume2,
  XCircle,
} from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import ServerConfigModal from '@/components/common/ServerConfigModal.vue'
import { ensureNotificationPermission } from '@/composables/useNotifications'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { profileSchema } from '@/schemas/auth'
import { useAuthStore } from '@/stores/auth'
import { useOfflineStore } from '@/stores/offline'
import { useSettingsStore } from '@/stores/settings'
import type { LlmProvider } from '@/types'
import { extractApiError } from '@/utils/errors'
import { formatDateTime, formatDistance, formatTransportMode } from '@/utils/format'

const router = useRouter()
const auth = useAuthStore()
const settings = useSettingsStore()
const offlineStore = useOfflineStore()
const { listOfflineTrips, removeOfflineTrip, syncOffline } = useOfflineSync()

const name = ref(auth.user?.name ?? '')
const defaultCarCapacity = ref(auth.user?.default_car_capacity ?? 5)
const savingProfile = ref(false)
const profileError = ref<string | null>(null)

const showServerModal = ref(false)
const testingServer = ref(false)
const serverTest = ref<'ok' | 'fail' | null>(null)

const llmProvider = ref<LlmProvider>((auth.user?.llm_provider as LlmProvider) ?? 'ollama')
const llmModel = ref(auth.user?.llm_model ?? '')
const llmBaseUrl = ref(auth.user?.llm_base_url ?? '')
const llmApiKeyInput = ref('')
const showApiKey = ref(false)
const savingLlm = ref(false)
const llmError = ref<string | null>(null)

const llmProviderOptions: { value: LlmProvider; label: string; defaultModel: string; hint?: string }[] = [
  { value: 'ollama', label: 'Ollama local (serveur)', defaultModel: 'qwen2.5:3b' },
  {
    value: 'gemini',
    label: 'Google Gemini',
    defaultModel: 'gemini-2.5-flash',
    hint: 'Clé gratuite disponible sur aistudio.google.com.',
  },
  { value: 'grok', label: 'Grok (xAI)', defaultModel: 'grok-3-mini' },
  { value: 'groq', label: 'Groq', defaultModel: 'llama-3.3-70b-versatile' },
  { value: 'openai', label: 'OpenAI', defaultModel: 'gpt-4o-mini' },
  { value: 'custom', label: 'Autre (compatible OpenAI)', defaultModel: 'gpt-4o-mini' },
]

const selectedLlmMeta = computed(
  () => llmProviderOptions.find((o) => o.value === llmProvider.value) ?? llmProviderOptions[0],
)

watch(
  () => auth.user,
  (u) => {
    if (!u) return
    name.value = u.name
    defaultCarCapacity.value = u.default_car_capacity
    llmProvider.value = (u.llm_provider as LlmProvider) ?? 'ollama'
    llmModel.value = u.llm_model ?? ''
    llmBaseUrl.value = u.llm_base_url ?? ''
  },
)

async function saveLlmSettings(): Promise<void> {
  llmError.value = null
  if (llmProvider.value === 'custom' && !llmBaseUrl.value.trim()) {
    llmError.value = 'Veuillez renseigner une URL de base (https://...).'
    return
  }
  savingLlm.value = true
  try {
    const payload: {
      llm_provider: LlmProvider
      llm_model: string | null
      llm_base_url: string | null
      llm_api_key?: string | null
    } = {
      llm_provider: llmProvider.value,
      llm_model: llmModel.value.trim() || '',
      llm_base_url: llmProvider.value === 'custom' ? llmBaseUrl.value.trim() : '',
    }
    if (llmApiKeyInput.value.trim()) {
      payload.llm_api_key = llmApiKeyInput.value.trim()
    }
    await auth.updateProfile(payload)
    llmApiKeyInput.value = ''
    showApiKey.value = false
    settings.notify('Paramètres IA enregistrés.', 'success')
  } catch (err) {
    llmError.value = extractApiError(err, 'Enregistrement impossible.').message
  } finally {
    savingLlm.value = false
  }
}

async function clearLlmApiKey(): Promise<void> {
  llmError.value = null
  savingLlm.value = true
  try {
    await auth.updateProfile({ llm_api_key: '', llm_provider: 'ollama' })
    llmApiKeyInput.value = ''
    llmProvider.value = 'ollama'
    settings.notify('Clé API supprimée. Retour sur Ollama local.', 'info')
  } catch (err) {
    llmError.value = extractApiError(err, 'Suppression impossible.').message
  } finally {
    savingLlm.value = false
  }
}

function stepCapacity(delta: number): void {
  defaultCarCapacity.value = Math.max(1, Math.min(9, defaultCarCapacity.value + delta))
}

async function saveProfile(): Promise<void> {
  profileError.value = null
  const parsed = profileSchema.safeParse({
    name: name.value,
    default_car_capacity: defaultCarCapacity.value,
  })
  if (!parsed.success) {
    profileError.value = parsed.error.issues[0]?.message ?? 'Valeurs invalides.'
    return
  }

  savingProfile.value = true
  try {
    await auth.updateProfile(parsed.data)
    settings.notify('Profil mis à jour.', 'success')
  } catch (err) {
    profileError.value = extractApiError(err, 'Enregistrement impossible.').message
  } finally {
    savingProfile.value = false
  }
}

async function testConnection(): Promise<void> {
  testingServer.value = true
  serverTest.value = null
  try {
    const ok = await settings.testServer()
    serverTest.value = ok ? 'ok' : 'fail'
  } finally {
    testingServer.value = false
  }
}

async function handleSyncOffline(): Promise<void> {
  try {
    await syncOffline()
    settings.notify('Stockage hors-ligne synchronisé.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Synchronisation impossible.').message, 'warning')
  }
}

async function handleRemoveOffline(id: number): Promise<void> {
  await removeOfflineTrip(id)
  settings.notify('Voyage retiré du stockage local.', 'info')
}

async function toggleNotifications(): Promise<void> {
  const next = !settings.notificationsEnabled
  settings.setNotificationsEnabled(next)
  if (next) {
    const granted = await ensureNotificationPermission()
    if (!granted) {
      settings.notify('Autorisez les notifications dans les réglages du téléphone.', 'warning')
    }
  }
}

async function handleLogout(): Promise<void> {
  await auth.logout()
  void router.replace('/login')
}

onMounted(() => {
  void listOfflineTrips()
})
</script>

<template>
  <div class="profile-page">
    <!-- User profile -->
    <section class="card panel">
      <div class="panel-head">
        <h2>Mon compte</h2>
        <span class="muted">{{ auth.user?.email }}</span>
      </div>

      <form class="form" novalidate @submit.prevent="saveProfile">
        <div class="field">
          <label class="field-label" for="prof-name">Nom affiché</label>
          <input id="prof-name" v-model="name" type="text" class="input" maxlength="100" />
        </div>

        <div class="capacity-row">
          <div>
            <div class="row-title">Capacité voiture par défaut</div>
            <div class="row-sub">Appliquée aux nouveaux roadtrips en voiture</div>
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

        <span v-if="profileError" class="field-error">{{ profileError }}</span>

        <AppButton type="submit" variant="primary" :loading="savingProfile">
          Enregistrer le profil
        </AppButton>
      </form>
    </section>

    <!-- Voice & guidance -->
    <section class="card panel">
      <h2>Guidage</h2>
      <div class="setting-row">
        <div class="setting-left">
          <Volume2 :size="18" :stroke-width="1.5" class="setting-icon" />
          <div>
            <div class="row-title">Annonces vocales</div>
            <div class="row-sub">Instructions en français pendant la navigation</div>
          </div>
        </div>
        <button
          type="button"
          class="tm-switch"
          :class="{ on: settings.voiceEnabled }"
          role="switch"
          :aria-checked="settings.voiceEnabled"
          @click="settings.setVoiceEnabled(!settings.voiceEnabled)"
        >
          <span class="tm-switch-thumb" />
        </button>
      </div>
      <div class="setting-row">
        <div class="setting-left">
          <Bell :size="18" :stroke-width="1.5" class="setting-icon" />
          <div>
            <div class="row-title">Notifications téléphone</div>
            <div class="row-sub">Alerte quand un voyage est prêt ou disponible dans l’historique</div>
          </div>
        </div>
        <button
          type="button"
          class="tm-switch"
          :class="{ on: settings.notificationsEnabled }"
          role="switch"
          :aria-checked="settings.notificationsEnabled"
          @click="toggleNotifications"
        >
          <span class="tm-switch-thumb" />
        </button>
      </div>
    </section>

    <!-- AI provider configuration -->
    <section class="card panel">
      <div class="panel-head">
        <div class="setting-left">
          <Sparkles :size="18" :stroke-width="1.5" class="setting-icon" />
          <h2>Intelligence artificielle</h2>
        </div>
        <span v-if="auth.user?.has_llm_api_key" class="status-ok">
          <CheckCircle2 :size="15" :stroke-width="1.5" />
          Clé enregistrée
        </span>
      </div>

      <form class="form" novalidate @submit.prevent="saveLlmSettings">
        <div class="field">
          <label class="field-label" for="prof-llm-provider">Fournisseur IA</label>
          <select id="prof-llm-provider" v-model="llmProvider" class="input">
            <option v-for="opt in llmProviderOptions" :key="opt.value" :value="opt.value">
              {{ opt.label }}
            </option>
          </select>
          <span v-if="selectedLlmMeta.hint" class="field-hint">{{ selectedLlmMeta.hint }}</span>
        </div>

        <template v-if="llmProvider !== 'ollama'">
          <div class="field">
            <label class="field-label" for="prof-llm-key">Clé API</label>
            <div class="key-input-wrap">
              <input
                id="prof-llm-key"
                v-model="llmApiKeyInput"
                :type="showApiKey ? 'text' : 'password'"
                class="input key-input"
                autocomplete="off"
                :placeholder="
                  auth.user?.llm_api_key_hint
                    ? `Actuelle : ${auth.user.llm_api_key_hint} (laisser vide pour conserver)`
                    : 'Collez votre clé API...'
                "
              />
              <button
                type="button"
                class="key-toggle"
                :aria-label="showApiKey ? 'Masquer la clé' : 'Afficher la clé'"
                @click="showApiKey = !showApiKey"
              >
                <EyeOff v-if="showApiKey" :size="16" :stroke-width="1.5" />
                <Eye v-else :size="16" :stroke-width="1.5" />
              </button>
            </div>
          </div>

          <div class="field">
            <label class="field-label" for="prof-llm-model">Modèle (optionnel)</label>
            <input
              id="prof-llm-model"
              v-model="llmModel"
              type="text"
              class="input"
              maxlength="120"
              :placeholder="selectedLlmMeta.defaultModel"
            />
          </div>

          <div v-if="llmProvider === 'custom'" class="field">
            <label class="field-label" for="prof-llm-url">URL de base (compatible OpenAI)</label>
            <input
              id="prof-llm-url"
              v-model="llmBaseUrl"
              type="url"
              class="input"
              maxlength="255"
              placeholder="https://api.exemple.com/v1"
            />
          </div>
        </template>

        <span v-if="llmError" class="field-error">{{ llmError }}</span>

        <div class="btn-row">
          <AppButton type="submit" variant="primary" :loading="savingLlm">
            Enregistrer l’IA
          </AppButton>
          <AppButton
            v-if="auth.user?.has_llm_api_key"
            type="button"
            variant="danger"
            :loading="savingLlm"
            @click="clearLlmApiKey"
          >
            Supprimer la clé
          </AppButton>
        </div>
      </form>
    </section>

    <!-- Server configuration -->
    <section class="card panel">
      <div class="panel-head">
        <h2>Serveur API</h2>
        <span v-if="serverTest === 'ok'" class="status-ok">
          <CheckCircle2 :size="15" :stroke-width="1.5" />
          En ligne
        </span>
        <span v-else-if="serverTest === 'fail'" class="status-fail">
          <XCircle :size="15" :stroke-width="1.5" />
          Injoignable
        </span>
      </div>
      <div class="setting-row">
        <div class="setting-left">
          <Server :size="18" :stroke-width="1.5" class="setting-icon" />
          <div class="min-0">
            <div class="row-title tabular">
              {{ settings.activeServerUrl || 'Origine courante (/api/v1)' }}
            </div>
            <div class="row-sub">Adresse de synchronisation des voyages</div>
          </div>
        </div>
      </div>
      <div class="btn-row">
        <AppButton variant="secondary" size="sm" :loading="testingServer" @click="testConnection">
          Tester
        </AppButton>
        <AppButton variant="secondary" size="sm" @click="showServerModal = true">
          Configurer l’URL
        </AppButton>
      </div>
    </section>

    <!-- Offline trips manager -->
    <section class="card panel">
      <div class="panel-head">
        <div class="setting-left">
          <HardDrive :size="18" :stroke-width="1.5" class="setting-icon" />
          <h2>Voyages hors-ligne</h2>
        </div>
        <AppButton
          variant="secondary"
          size="sm"
          :loading="offlineStore.syncing"
          @click="handleSyncOffline"
        >
          <RefreshCw :size="14" :stroke-width="1.5" />
          Synchroniser
        </AppButton>
      </div>
      <p v-if="offlineStore.lastSyncAt" class="row-sub tabular">
        Dernière synchronisation : {{ formatDateTime(offlineStore.lastSyncAt) }}
      </p>

      <p v-if="offlineStore.cachedTrips.length === 0" class="muted-note">
        Aucun voyage enregistré localement.
      </p>
      <ul v-else class="offline-list">
        <li v-for="item in offlineStore.cachedTrips" :key="item.id" class="offline-row">
          <RouterLink :to="`/trips/${item.id}`" class="offline-link">
            <span class="row-title">{{ item.title }}</span>
            <span class="row-sub tabular">
              {{ formatTransportMode(item.transport_mode) }}
              · {{ formatDistance(item.total_distance_meters) }}
              <template v-if="item.has_tiles"> · Carte incluse</template>
            </span>
          </RouterLink>
          <button
            type="button"
            class="del-btn"
            aria-label="Supprimer la copie hors-ligne"
            @click="handleRemoveOffline(item.id)"
          >
            <Trash2 :size="15" :stroke-width="1.5" />
          </button>
        </li>
      </ul>
    </section>

    <!-- Links -->
    <RouterLink to="/recap" class="card link-row">
      <span class="setting-left">
        <History :size="18" :stroke-width="1.5" class="setting-icon" />
        <span>
          <span class="row-title block">Souvenirs passés</span>
          <span class="row-sub">Voyages terminés il y a plus d’un mois</span>
        </span>
      </span>
      <ChevronRight :size="17" :stroke-width="1.5" class="muted" />
    </RouterLink>

    <AppButton variant="danger" block @click="handleLogout">
      <LogOut :size="16" :stroke-width="1.5" />
      Se déconnecter
    </AppButton>

    <ServerConfigModal :open="showServerModal" @close="showServerModal = false" />
  </div>
</template>

<style scoped>
.profile-page {
  max-width: 720px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel {
  padding: 18px 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.capacity-row,
.setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.setting-left {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.min-0 {
  min-width: 0;
}

.setting-icon {
  color: var(--text-muted);
  flex-shrink: 0;
}

.row-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--text);
}

.row-title.block {
  display: block;
}

.row-sub {
  font-size: 12px;
  color: var(--text-muted);
}

.muted-note {
  font-size: 13px;
  color: var(--text-muted);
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
  background: var(--surface-raised);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.stepper-val {
  min-width: 24px;
  text-align: center;
  font-size: 15px;
  font-weight: 600;
}

.switch {
  position: relative;
  width: 44px;
  height: 26px;
  border-radius: 999px;
  border: 1px solid var(--border-strong);
  background: var(--surface-raised);
  padding: 2px;
  transition: background-color var(--t-fast) var(--ease);
  flex-shrink: 0;
}

.switch.on {
  background: var(--accent);
  border-color: var(--accent);
}

.switch-thumb {
  display: block;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--surface);
  transition: transform var(--t-fast) var(--ease);
}

.switch.on .switch-thumb {
  transform: translateX(18px);
}

.btn-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.key-input-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.key-input {
  padding-right: 44px;
}

.key-toggle {
  position: absolute;
  right: 6px;
  width: 34px;
  height: 34px;
  border: none;
  border-radius: var(--radius-chip);
  background: transparent;
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .key-toggle:hover {
    color: var(--text);
    background: var(--surface-raised);
  }
}

.status-ok,
.status-fail {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  font-weight: 500;
}

.status-ok {
  color: var(--success);
}

.status-fail {
  color: var(--danger);
}

.offline-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.offline-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.offline-link {
  display: flex;
  flex-direction: column;
  gap: 1px;
  text-decoration: none;
  min-width: 0;
  flex: 1;
}

.del-btn {
  width: 34px;
  height: 34px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .del-btn:hover {
    color: var(--danger);
    background: var(--danger-soft);
  }
}

.link-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px;
  text-decoration: none;
  color: inherit;
}

@media (hover: hover) and (pointer: fine) {
  .link-row:hover {
    border-color: var(--border-strong);
    text-decoration: none;
  }
}
</style>
