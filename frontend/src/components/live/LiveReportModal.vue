<script setup lang="ts">
import { ref, watch } from 'vue'
import { AlertTriangle, Clock, Wrench } from 'lucide-vue-next'
import AppModal from '@/components/common/AppModal.vue'
import AppButton from '@/components/common/AppButton.vue'
import type { LiveReportCategory } from '@/types'

const props = withDefaults(
  defineProps<{
    open: boolean
    dark?: boolean
    submitting?: boolean
  }>(),
  {
    dark: true,
    submitting: false,
  },
)

const emit = defineEmits<{
  close: []
  submit: [payload: { category: LiveReportCategory; note: string }]
}>()

const selected = ref<LiveReportCategory>('danger')
const note = ref('')

const options: {
  value: LiveReportCategory
  label: string
  ttl: string
  color: string
}[] = [
  { value: 'slowdown', label: 'Ralentissement', ttl: 'Visible 30 min', color: '#d97706' },
  { value: 'danger', label: 'Danger', ttl: 'Visible 2 h', color: '#dc2626' },
  { value: 'roadworks', label: 'Travaux', ttl: 'Visible 24 h', color: '#ea580c' },
]

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      selected.value = 'danger'
      note.value = ''
    }
  },
)

function handleSubmit(): void {
  emit('submit', { category: selected.value, note: note.value })
}
</script>

<template>
  <AppModal
    :open="open"
    :dark="dark"
    width="440px"
    title="Signaler sur la route"
    @close="emit('close')"
  >
    <div :class="['report-body', { 'live-dark-scope': dark }]">
      <p class="report-intro">
        Visible par tous les utilisateurs de l’instance à votre position actuelle.
      </p>

      <div class="report-grid" role="radiogroup" aria-label="Type de signalement">
        <button
          v-for="opt in options"
          :key="opt.value"
          type="button"
          role="radio"
          :aria-checked="selected === opt.value"
          class="report-card"
          :class="{ active: selected === opt.value }"
          :style="selected === opt.value ? { borderColor: opt.color } : undefined"
          @click="selected = opt.value"
        >
          <span class="report-icon" :style="{ background: opt.color }">
            <Clock v-if="opt.value === 'slowdown'" :size="18" :stroke-width="2" />
            <AlertTriangle v-else-if="opt.value === 'danger'" :size="18" :stroke-width="2" />
            <Wrench v-else :size="18" :stroke-width="2" />
          </span>
          <span class="report-label">{{ opt.label }}</span>
          <span class="report-ttl">{{ opt.ttl }}</span>
        </button>
      </div>

      <div class="field">
        <label class="field-label" for="live-report-note">Note (optionnelle)</label>
        <input
          id="live-report-note"
          v-model="note"
          type="text"
          class="input"
          maxlength="160"
          placeholder="Ex : gravillons, voie droite bloquée…"
        />
      </div>
    </div>

    <template #footer>
      <AppButton :variant="dark ? 'nav' : 'secondary'" @click="emit('close')">
        Annuler
      </AppButton>
      <AppButton variant="primary" :loading="submitting" @click="handleSubmit">
        Publier le signalement
      </AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.report-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.live-dark-scope {
  --surface: var(--nav-card);
  --surface-raised: var(--nav-raised);
  --text: var(--nav-text);
  --text-secondary: var(--nav-secondary);
  --text-muted: var(--nav-muted);
  --border: var(--nav-border);
  --border-strong: rgba(239, 233, 222, 0.22);
}

.report-intro {
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;
}

.report-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.report-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 12px 8px;
  border-radius: 12px;
  border: 2px solid var(--border);
  background: var(--surface-raised);
  color: var(--text);
  text-align: center;
}

.report-card.active {
  background: rgba(255, 255, 255, 0.08);
}

.report-icon {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.report-label {
  font-size: 12px;
  font-weight: 600;
}

.report-ttl {
  font-size: 11px;
  color: var(--text-muted);
}
</style>
