<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  Bell,
  CheckCircle2,
  Eye,
  EyeOff,
  Monitor,
  Moon,
  RefreshCw,
  Server,
  Sun,
  Trash2,
  Volume2,
  XCircle,
} from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import ServerConfigModal from '@/components/common/ServerConfigModal.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
import { ensureNotificationPermission } from '@/composables/useNotifications'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { useAuthStore } from '@/stores/auth'
import { useOfflineStore } from '@/stores/offline'
import { type ThemeMode, useSettingsStore } from '@/stores/settings'
import type { LlmProvider } from '@/types'
import { extractApiError } from '@/utils/errors'
import { formatDateTime, formatDistance, formatTransportMode } from '@/utils/format'

const auth = useAuthStore()
const settings = useSettingsStore()
const offlineStore = useOfflineStore()
const { listOfflineTrips, removeOfflineTrip, syncOffline } = useOfflineSync()

const themeOptions: { value: ThemeMode; label: string; icon: typeof Sun }[] = [
  { value: 'light', label: 'Mode clair', icon: Sun },
  { value: 'dark', label: 'Mode sombre', icon: Moon },
  { value: 'system', label: 'Système', icon: Monitor },
]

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
    hint: 'Clé gratuite disponible sur aistudio.google.com',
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
    llmProvider.value = (u.llm_provider as LlmProvider) ?? 'ollama'
    llmModel.value = u.llm_model ?? ''
    llmBaseUrl.value = u.llm_base_url ?? ''
  },
)

async function saveLlmSettings(): Promise<void> {
  llmError.value = null
  if (llmProvider.value === 'custom' && !llmBaseUrl.value.trim()) {
    llmError.value = 'Veuillez renseigner une URL de base (https://...)'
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
    settings.notify('Paramètres IA enregistrés', 'success')
  } catch (err) {
    llmError.value = extractApiError(err, 'Enregistrement impossible').message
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
    llmError.value = extractApiError(err, 'Suppression impossible').message
  } finally {
    savingLlm.value = false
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
    settings.notify('Stockage hors-ligne synchronisé', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Synchronisation impossible').message, 'warning')
  }
}

async function handleRemoveOffline(id: number): Promise<void> {
  await removeOfflineTrip(id)
  settings.notify('Voyage retiré du stockage local', 'info')
}

async function toggleNotifications(): Promise<void> {
  const next = !settings.notificationsEnabled
  settings.setNotificationsEnabled(next)
  if (next) {
    const granted = await ensureNotificationPermission()
    if (!granted) {
      settings.notify('Autorisez les notifications dans les réglages du téléphone', 'warning')
    }
  }
}

onMounted(() => {
  void listOfflineTrips()
})
</script>

<template>
  <div class="settings-page">
    <!-- Appearance / Theme -->
    <section class="card panel">
      <div>
        <h2>Apparence</h2>
        <p class="row-sub appearance-sub">
          Appliqué uniquement à l’interface de l’application (les cartes conservent leur propre thème).
        </p>
      </div>
      <div class="theme-group" role="radiogroup" aria-label="Thème de l’application">
        <button
          v-for="opt in themeOptions"
          :key="opt.value"
          type="button"
          class="theme-option"
          :class="{ active: settings.themeMode === opt.value }"
          role="radio"
          :aria-checked="settings.themeMode === opt.value"
          @click="settings.setThemeMode(opt.value)"
        >
          <component :is="opt.icon" :size="16" :stroke-width="1.5" />
          <span>{{ opt.label }}</span>
        </button>
      </div>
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
        <ToggleSwitch
          :model-value="settings.voiceEnabled"
          aria-label="Annonces vocales"
          @update:model-value="settings.setVoiceEnabled($event)"
        />
      </div>
      <div class="setting-row">
        <div class="setting-left">
          <Bell :size="18" :stroke-width="1.5" class="setting-icon" />
          <div>
            <div class="row-title">Notifications téléphone</div>
            <div class="row-sub">Alerte quand un voyage est prêt ou disponible dans l’historique</div>
          </div>
        </div>
        <ToggleSwitch
          :model-value="settings.notificationsEnabled"
          aria-label="Notifications téléphone"
          @update:model-value="toggleNotifications"
        />
      </div>
    </section>

    <!-- AI provider configuration -->
    <section class="card panel">
      <div class="panel-head">
        <h2>Intelligence artificielle</h2>
        <span v-if="auth.user?.has_llm_api_key" class="status-ok">
          <CheckCircle2 :size="16" :stroke-width="1.5" />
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
                    : 'Clé API'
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
          <CheckCircle2 :size="16" :stroke-width="1.5" />
          En ligne
        </span>
        <span v-else-if="serverTest === 'fail'" class="status-fail">
          <XCircle :size="16" :stroke-width="1.5" />
          Injoignable
        </span>
      </div>
      <div class="setting-row">
        <div class="setting-left">
          <Server :size="18" :stroke-width="1.5" class="setting-icon" />
          <div class="min-0">
            <div class="row-title mono">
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
        <h2>Voyages hors-ligne</h2>
        <AppButton
          variant="secondary"
          size="sm"
          :loading="offlineStore.syncing"
          @click="handleSyncOffline"
        >
          <RefreshCw :size="16" :stroke-width="1.5" />
          Synchroniser
        </AppButton>
      </div>
      <p v-if="offlineStore.lastSyncAt" class="row-sub mono">
        Dernière synchronisation : {{ formatDateTime(offlineStore.lastSyncAt) }}
      </p>

      <p v-if="offlineStore.cachedTrips.length === 0" class="muted-note">
        Aucun voyage enregistré localement
      </p>
      <ul v-else class="offline-list">
        <li v-for="item in offlineStore.cachedTrips" :key="item.id" class="offline-row">
          <RouterLink :to="`/trips/${item.id}`" class="offline-link">
            <span class="row-title">{{ item.title }}</span>
            <span class="row-sub mono">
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
            <Trash2 :size="16" :stroke-width="1.5" />
          </button>
        </li>
      </ul>
    </section>

    <ServerConfigModal :open="showServerModal" @close="showServerModal = false" />
  </div>
</template>

<style scoped>
.settings-page {
  max-width: 720px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

@media (min-width: 640px) {
  .panel {
    padding: 20px;
  }
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.appearance-sub {
  margin-top: 4px;
}

.theme-group {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

@media (max-width: 479px) {
  .theme-group {
    grid-template-columns: 1fr;
  }
}

.theme-option {
  min-height: 44px;
  padding: 0 12px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  font-size: 14px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  transition:
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease),
    color var(--t-fast) var(--ease);
}

@media (hover: hover) and (pointer: fine) {
  .theme-option:hover:not(.active) {
    border-color: var(--border-strong);
    color: var(--text);
  }
}

.theme-option.active {
  background: var(--accent-soft);
  color: var(--accent);
  border-color: var(--accent-border);
}

.form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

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

.row-sub {
  font-size: 12px;
  color: var(--text-muted);
}

.muted-note {
  font-size: 13px;
  color: var(--text-muted);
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
  right: 4px;
  width: 36px;
  height: 36px;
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
  gap: 8px;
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
  gap: 12px;
  padding: 12px;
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
  width: 36px;
  height: 36px;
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
</style>
