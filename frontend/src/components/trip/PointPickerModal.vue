<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Loader2, MapPin } from 'lucide-vue-next'
import AppButton from '@/components/common/AppButton.vue'
import AppModal from '@/components/common/AppModal.vue'
import TripMap from '@/components/map/TripMap.vue'
import { geoApi } from '@/api/geo'
import type { GeoPlace, TripStop } from '@/types'

const props = withDefaults(
  defineProps<{
    open: boolean
    title?: string
    initialPlace?: GeoPlace | null
  }>(),
  {
    title: 'Choisir un point sur la carte',
    initialPlace: null,
  },
)

const emit = defineEmits<{
  close: []
  select: [place: GeoPlace]
}>()

const pickedCoords = ref<[number, number] | null>(null)
const detectedLabel = ref('')
const customName = ref('')
const reversing = ref(false)

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      if (props.initialPlace) {
        pickedCoords.value = [props.initialPlace.longitude, props.initialPlace.latitude]
        detectedLabel.value = props.initialPlace.label
        customName.value = ''
      } else {
        pickedCoords.value = null
        detectedLabel.value = ''
        customName.value = ''
      }
      reversing.value = false
    }
  },
)

const previewStops = computed<TripStop[]>(() => {
  if (!pickedCoords.value) return []
  return [
    {
      id: -1,
      position: 1,
      name: customName.value.trim() || detectedLabel.value || 'Point sélectionné',
      category: 'custom',
      latitude: pickedCoords.value[1],
      longitude: pickedCoords.value[0],
      suggested_duration_minutes: 30,
    },
  ]
})

async function onMapClick(lngLat: [number, number]): Promise<void> {
  pickedCoords.value = lngLat
  const [lng, lat] = lngLat
  const fallbackLabel = `Point (${lat.toFixed(4)}, ${lng.toFixed(4)})`
  detectedLabel.value = fallbackLabel
  reversing.value = true
  try {
    const rev = await geoApi.reverse(lat, lng)
    // Only overwrite if user hasn't picked a newer coordinate meanwhile
    if (pickedCoords.value && pickedCoords.value[0] === lng && pickedCoords.value[1] === lat && rev.label) {
      detectedLabel.value = rev.label
    }
  } catch {
    // Keep coordinate fallback label
  } finally {
    reversing.value = false
  }
}

function handleConfirm(): void {
  if (!pickedCoords.value) return
  const [lng, lat] = pickedCoords.value
  const fallbackCoords = `Point (${lat.toFixed(4)}, ${lng.toFixed(4)})`
  emit('select', {
    label: customName.value.trim() || detectedLabel.value || fallbackCoords,
    latitude: lat,
    longitude: lng,
  })
}
</script>

<template>
  <AppModal :open="open" :title="title" width="560px" @close="emit('close')">
    <div class="picker-body">
      <p class="picker-hint">Touchez la carte pour placer le point de passage souhaité</p>
      <TripMap
        height="320px"
        :stops="previewStops"
        :tilt-on-center="false"
        @map-click="onMapClick"
      />

      <div v-if="pickedCoords" class="field">
        <label class="field-label" for="picker-label">
          Nom du point (optionnel)
          <Loader2 v-if="reversing" :size="16" :stroke-width="1.5" class="spin inline-spin" />
        </label>
        <input
          id="picker-label"
          v-model="customName"
          type="text"
          class="input"
          maxlength="120"
          :placeholder="detectedLabel || 'Ex. Belvédère, pause café...'"
        />
        <span class="field-hint mono">
          <MapPin :size="16" :stroke-width="1.5" class="inline-pin" />
          <template v-if="detectedLabel">{{ detectedLabel }} · </template>
          {{ pickedCoords[1].toFixed(5) }}, {{ pickedCoords[0].toFixed(5) }}
        </span>
      </div>
    </div>

    <template #footer>
      <AppButton variant="ghost" @click="emit('close')">Annuler</AppButton>
      <AppButton variant="primary" :disabled="!pickedCoords" @click="handleConfirm">
        Ajouter ce point
      </AppButton>
    </template>
  </AppModal>
</template>

<style scoped>
.picker-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.picker-hint {
  font-size: 13px;
  color: var(--text-secondary);
}

.inline-spin {
  display: inline-block;
  margin-left: 8px;
  vertical-align: middle;
}

.inline-pin {
  display: inline-block;
  margin-right: 4px;
  vertical-align: -1px;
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
