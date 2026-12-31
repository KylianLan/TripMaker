<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppModal from '@/components/common/AppModal.vue'
import AppButton from '@/components/common/AppButton.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
import { useLiveStore } from '@/stores/live'
import { dayjs, formatDistance, formatDuration } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    open: boolean
    dark?: boolean
    saving?: boolean
  }>(),
  {
    dark: true,
    saving: false,
  },
)

const emit = defineEmits<{
  close: []
  discard: []
  save: [payload: { title: string; archiveDirectly: boolean }]
}>()

const live = useLiveStore()

const title = ref('')
const archiveDirectly = ref(false)
const confirmDiscard = ref(false)

const needsDiscardConfirm = computed(
  () => live.distanceMeters >= 500 || live.durationSeconds >= 120,
)

function buildDefaultTitle(): string {
  if (live.startLabel && live.endLabel && live.startLabel !== live.endLabel) {
    return `${live.startLabel} → ${live.endLabel}`
  }
  if (live.endLabel) {
    return `Trajet vers ${live.endLabel}`
  }
  return `Balade du ${dayjs().format('D MMM à HH:mm')}`
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      title.value = buildDefaultTitle()
      archiveDirectly.value = false
      confirmDiscard.value = false
    }
  },
)

function handleDiscardClick(): void {
  if (needsDiscardConfirm.value && !confirmDiscard.value) {
    confirmDiscard.value = true
    return
  }
  emit('discard')
}

function handleSave(): void {
  const cleaned = title.value.trim() || buildDefaultTitle()
  emit('save', { title: cleaned, archiveDirectly: archiveDirectly.value })
}
</script>

<template>
  <AppModal
    :open="open"
    :dark="dark"
    width="460px"
    title="Fin de l’enregistrement"
    @close="emit('close')"
  >
    <div :class="['save-body', { 'live-dark-scope': dark }]">
      <div class="stats-grid">
        <div class="stat-card">
          <span class="stat-val mono">{{ formatDistance(live.distanceMeters) }}</span>
          <span class="stat-lbl">distance</span>
        </div>
        <div class="stat-card">
          <span class="stat-val mono">{{ formatDuration(live.durationSeconds) }}</span>
          <span class="stat-lbl">durée</span>
        </div>
        <div class="stat-card">
          <span class="stat-val mono">{{ live.averageSpeedKmh }} km/h</span>
          <span class="stat-lbl">vitesse moy.</span>
        </div>
      </div>

      <div class="field">
        <label class="field-label" for="live-save-title">Titre du trajet</label>
        <input
          id="live-save-title"
          v-model="title"
          type="text"
          class="input"
          maxlength="180"
          placeholder="Ex : Balade des volcans"
        />
      </div>

      <div class="archive-row">
        <div>
          <div class="archive-title">Archiver directement dans mes souvenirs</div>
          <div class="archive-sub">
            Désactivé : apparaît tout de suite dans Voyages. Activé : archivé dans les souvenirs passés.
          </div>
        </div>
        <ToggleSwitch
          v-model="archiveDirectly"
          aria-label="Archiver directement dans mes souvenirs"
        />
      </div>
    </div>

    <template #footer>
      <AppButton
        variant="danger"
        :disabled="saving"
        @click="handleDiscardClick"
      >
        {{ confirmDiscard ? 'Confirmer la suppression' : 'Jeter le trajet' }}
      </AppButton>
      <AppButton
        variant="primary"
        :loading="saving"
        @click="handleSave"
      >
        Enregistrer dans mes voyages
      </AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.save-body {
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
  --accent: var(--nav-accent);
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.stat-card {
  padding: 12px 8px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.stat-val {
  font-size: 16px;
  font-weight: 600;
  color: var(--text);
}

.stat-lbl {
  font-size: 11px;
  color: var(--text-muted);
}

.archive-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
}

.archive-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--text);
}

.archive-sub {
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.35;
}
</style>
