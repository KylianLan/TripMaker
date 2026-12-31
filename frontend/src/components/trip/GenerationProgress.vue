<script setup lang="ts">
import { computed } from 'vue'
import { AlertCircle, CheckCircle2, Loader2 } from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import type { GenerationJobStatus } from '@/types'

const props = defineProps<{
  status: GenerationJobStatus
  progress: number
  message: string
  error: string | null
  usingPolling?: boolean
}>()

const emit = defineEmits<{
  cancel: []
  retry: []
  background: []
  goTrips: []
}>()

const steps: { key: GenerationJobStatus; label: string; desc: string }[] = [
  { key: 'queued', label: 'Préparation', desc: 'Prise en compte des contraintes et zones évitées' },
  { key: 'fetching_pois', label: 'Points d’intérêt', desc: 'Recherche de lieux réels autour du trajet' },
  { key: 'llm_selecting', label: 'Sélection des étapes', desc: 'Organisation et rédaction du roadbook' },
  { key: 'routing', label: 'Tracé routier', desc: 'Calcul de la route et des liens GPS' },
]

const order: GenerationJobStatus[] = ['queued', 'fetching_pois', 'llm_selecting', 'routing', 'completed']

const activeIndex = computed(() => {
  const idx = order.indexOf(props.status)
  return idx === -1 ? 0 : idx
})
</script>

<template>
  <div class="progress-card card">
    <div class="progress-head">
      <h2>{{ status === 'failed' ? 'Échec de la génération' : 'Création de l’itinéraire' }}</h2>
      <span class="progress-pct mono">{{ Math.round(progress) }} %</span>
    </div>

    <div class="progress-track" role="progressbar" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
      <div
        class="progress-fill"
        :class="{ failed: status === 'failed' }"
        :style="{ transform: `scaleX(${Math.max(0.04, Math.min(1, progress / 100))})` }"
      />
    </div>

    <p v-if="status !== 'failed'" class="progress-msg">{{ message }}</p>
    <p v-if="usingPolling && status !== 'failed'" class="polling-note">
      Suivi par actualisation régulière
    </p>

    <ol class="steps-list">
      <li
        v-for="(step, idx) in steps"
        :key="step.key"
        class="step-item"
        :class="{
          done: activeIndex > idx || status === 'completed',
          active: activeIndex === idx && status !== 'completed' && status !== 'failed',
          failed: status === 'failed' && activeIndex === idx,
        }"
      >
        <span class="step-marker">
          <CheckCircle2 v-if="activeIndex > idx || status === 'completed'" :size="16" :stroke-width="1.5" />
          <AlertCircle v-else-if="status === 'failed' && activeIndex === idx" :size="16" :stroke-width="1.5" />
          <Loader2 v-else-if="activeIndex === idx" :size="16" :stroke-width="1.5" class="spin" />
          <span v-else class="dot" />
        </span>
        <div class="step-text">
          <span class="step-label">{{ step.label }}</span>
          <span class="step-desc">{{ step.desc }}</span>
        </div>
      </li>
    </ol>

    <div v-if="status === 'failed'" class="banner banner-danger">
      <AlertCircle :size="16" :stroke-width="1.5" />
      <span>{{ error || 'La génération a été interrompue' }}</span>
    </div>

    <p v-else-if="status !== 'completed'" class="bg-hint">
      Vous pouvez quitter cette page, la création continue en arrière-plan dans vos voyages
    </p>

    <div class="progress-actions">
      <template v-if="status === 'failed'">
        <AppButton variant="secondary" @click="emit('goTrips')">
          Retour aux voyages
        </AppButton>
        <AppButton variant="primary" @click="emit('retry')">
          Modifier les paramètres
        </AppButton>
      </template>
      <AppButton v-else variant="secondary" @click="emit('background')">
        Voir dans mes voyages
      </AppButton>
    </div>
  </div>
</template>

<style scoped>
.progress-card {
  padding: 24px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.progress-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}

.progress-pct {
  font-size: 14px;
  font-weight: 600;
  color: var(--accent);
}

.progress-track {
  height: 6px;
  border-radius: 999px;
  background: var(--surface-raised);
  overflow: hidden;
}

.progress-fill {
  width: 100%;
  height: 100%;
  background: var(--accent);
  transform-origin: left;
  transition: transform var(--t-slow) var(--ease);
}

.progress-fill.failed {
  background: var(--danger);
}

.progress-msg {
  font-size: 14px;
  color: var(--text-secondary);
}

.polling-note {
  font-size: 12px;
  color: var(--text-muted);
}

.steps-list {
  list-style: none;
  margin: 4px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.step-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  color: var(--text-muted);
}

.step-item.active {
  color: var(--text);
}

.step-item.done {
  color: var(--success);
}

.step-item.failed {
  color: var(--danger);
}

.step-marker {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-top: 0;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--border-strong);
}

.step-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.step-label {
  font-size: 14px;
  font-weight: 500;
}

.step-desc {
  font-size: 12px;
  color: var(--text-muted);
}

.bg-hint {
  font-size: 13px;
  color: var(--text-muted);
  line-height: 1.4;
}

.progress-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 4px;
}

.spin {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
