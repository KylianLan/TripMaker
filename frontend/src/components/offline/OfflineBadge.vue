<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { Check, Download, Loader2, Trash2 } from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { useOfflineStore } from '@/stores/offline'
import { useSettingsStore } from '@/stores/settings'
import { extractApiError } from '@/utils/errors'

const props = defineProps<{
  tripId: number
}>()

const offlineStore = useOfflineStore()
const settings = useSettingsStore()
const { listOfflineTrips, downloadTrip, removeOfflineTrip } = useOfflineSync()

const cached = computed(() => offlineStore.isCached(props.tripId))
const downloading = computed(() => offlineStore.isDownloading(props.tripId))

onMounted(() => {
  if (offlineStore.cachedTrips.length === 0) {
    void listOfflineTrips()
  }
})

async function handleDownload(): Promise<void> {
  try {
    await downloadTrip(props.tripId)
    settings.notify('Voyage enregistré pour un accès hors-ligne.', 'success')
  } catch (err) {
    settings.notify(extractApiError(err, 'Téléchargement hors-ligne impossible.').message, 'danger')
  }
}

async function handleRemove(): Promise<void> {
  await removeOfflineTrip(props.tripId)
  settings.notify('Copie hors-ligne supprimée.', 'info')
}
</script>

<template>
  <div class="offline-control">
    <template v-if="cached">
      <span class="chip chip-success">
        <Check :size="13" :stroke-width="1.5" />
        Hors-ligne
      </span>
      <button
        type="button"
        class="remove-btn"
        title="Retirer la copie hors-ligne"
        aria-label="Retirer la copie hors-ligne"
        @click="handleRemove"
      >
        <Trash2 :size="14" :stroke-width="1.5" />
      </button>
    </template>
    <AppButton
      v-else
      variant="secondary"
      size="sm"
      :disabled="downloading"
      @click="handleDownload"
    >
      <Loader2 v-if="downloading" :size="14" :stroke-width="1.5" class="spin" />
      <Download v-else :size="14" :stroke-width="1.5" />
      Hors-ligne
    </AppButton>
  </div>
</template>

<style scoped>
.offline-control {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.remove-btn {
  width: 30px;
  height: 30px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .remove-btn:hover {
    color: var(--danger);
    background: var(--danger-soft);
    border-color: rgba(184, 50, 39, 0.2);
  }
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
