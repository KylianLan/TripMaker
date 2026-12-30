<script setup lang="ts">
import { ref, watch } from 'vue'
import { CheckCircle2, XCircle } from 'lucide-vue-next'
import AppModal from './AppModal.vue'
import AppButton from './AppButton.vue'
import { useSettingsStore } from '@/stores/settings'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  close: []
}>()

const settings = useSettingsStore()
const auth = useAuthStore()

const urlInput = ref(settings.serverOverride || settings.activeServerUrl)
const testing = ref(false)
const testResult = ref<'ok' | 'fail' | null>(null)

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      urlInput.value = settings.serverOverride || settings.activeServerUrl
      testResult.value = null
    }
  },
)

async function handleTest(): Promise<void> {
  testing.value = true
  testResult.value = null
  try {
    const ok = await settings.testServer(urlInput.value)
    testResult.value = ok ? 'ok' : 'fail'
  } finally {
    testing.value = false
  }
}

async function handleSave(): Promise<void> {
  settings.updateServerUrl(urlInput.value)
  await auth.loadConfig()
  settings.notify('Adresse du serveur enregistrée.', 'success')
  emit('close')
}
</script>

<template>
  <AppModal :open="open" title="Serveur API" @close="emit('close')">
    <div class="field">
      <label class="field-label" for="server-url-input">URL du serveur TripMaker</label>
      <input
        id="server-url-input"
        v-model="urlInput"
        type="url"
        class="input tabular"
        placeholder="https://tripmaker.photofilter.fr"
        autocomplete="url"
      />
      <p class="field-hint">
        Sur mobile, renseignez l’URL complète (ex. <span class="tabular">https://tripmaker.photofilter.fr</span>). Laisser vide uniquement sur la version web (<span class="tabular">/api/v1</span>).
      </p>
    </div>

    <div class="test-row">
      <AppButton variant="secondary" size="sm" :loading="testing" @click="handleTest">
        Tester la connexion
      </AppButton>
      <span v-if="testResult === 'ok'" class="test-ok">
        <CheckCircle2 :size="16" :stroke-width="1.5" />
        Serveur accessible
      </span>
      <span v-else-if="testResult === 'fail'" class="test-fail">
        <XCircle :size="16" :stroke-width="1.5" />
        Serveur injoignable
      </span>
    </div>

    <template #footer>
      <AppButton variant="ghost" @click="emit('close')">Annuler</AppButton>
      <AppButton variant="primary" @click="handleSave">Enregistrer</AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.test-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.test-ok,
.test-fail {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
}

.test-ok {
  color: var(--success);
}

.test-fail {
  color: var(--danger);
}
</style>
