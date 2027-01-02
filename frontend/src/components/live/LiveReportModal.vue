<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertTriangle, Clock, Radar, Wrench } from 'lucide-vue-next'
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
  { value: 'slowdown', label: 'Ralentissement', ttl: 'Visible 30 min', color: '#9a6311' },
  { value: 'danger', label: 'Danger', ttl: 'Visible 2 h', color: '#b83227' },
  { value: 'roadworks', label: 'Travaux', ttl: 'Visible 24 h', color: '#a84d1a' },
  { value: 'radar', label: 'Radar', ttl: 'Permanent', color: '#2d5a7b' },
]

const isNoteDisabled = computed(() => selected.value === 'radar')

watch(selected, (val) => {
  if (val === 'radar') {
    note.value = ''
  }
})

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
  emit('submit', { category: selected.value, note: isNoteDisabled.value ? '' : note.value })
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
    <div class="report-body">
      <p class="report-intro">
        Visible par tous les voyageurs de l’instance à votre position actuelle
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
            <Clock v-if="opt.value === 'slowdown'" :size="18" :stroke-width="1.5" />
            <AlertTriangle v-else-if="opt.value === 'danger'" :size="18" :stroke-width="1.5" />
            <Wrench v-else-if="opt.value === 'roadworks'" :size="18" :stroke-width="1.5" />
            <Radar v-else :size="18" :stroke-width="1.5" />
          </span>
          <span class="report-label">{{ opt.label }}</span>
          <span class="report-ttl">{{ opt.ttl }}</span>
        </button>
      </div>

      <div class="field" :class="{ 'is-disabled': isNoteDisabled }">
        <label class="field-label" for="live-report-note">Note (optionnelle)</label>
        <input
          id="live-report-note"
          v-model="note"
          type="text"
          class="input"
          maxlength="160"
          :disabled="isNoteDisabled"
          :placeholder="isNoteDisabled ? 'Indisponible pour les radars' : 'Gravillons, voie bloquée'"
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
  gap: 16px;
}

.report-intro {
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;
}

.report-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.report-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 12px 8px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text);
  text-align: center;
  transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
}

.report-card.active {
  background: var(--surface);
}

.report-icon {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  color: #fdfbf7;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.report-label {
  font-size: 13px;
  font-weight: 500;
}

.report-ttl {
  font-size: 12px;
  color: var(--text-muted);
}

.field.is-disabled .field-label {
  color: var(--text-muted);
  opacity: 0.65;
}

.field.is-disabled .input:disabled {
  background: var(--surface-active);
  color: var(--text-muted);
  border-color: var(--border);
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
