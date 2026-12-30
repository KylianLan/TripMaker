<script setup lang="ts">
import { ref, watch } from 'vue'
import { Loader2, LocateFixed, MapPin } from 'lucide-vue-next'
import { geoApi } from '@/api/geo'
import { useGps } from '@/composables/useGps'
import { useSettingsStore } from '@/stores/settings'
import type { GeoPlace } from '@/types'

const props = withDefaults(
  defineProps<{
    modelValue: GeoPlace | null
    label: string
    placeholder?: string
    allowGps?: boolean
    disabled?: boolean
    id?: string
  }>(),
  {
    placeholder: 'Rechercher une ville ou un lieu...',
    allowGps: true,
    disabled: false,
    id: undefined,
  },
)

const emit = defineEmits<{
  'update:modelValue': [place: GeoPlace | null]
}>()

const settings = useSettingsStore()
const gps = useGps()

const query = ref(props.modelValue?.label ?? '')
const results = ref<GeoPlace[]>([])
const open = ref(false)
const searching = ref(false)
const locating = ref(false)

let debounceTimer: number | null = null

watch(
  () => props.modelValue,
  (val) => {
    if (val && val.label !== query.value) {
      query.value = val.label
    } else if (!val && query.value) {
      query.value = ''
    }
  },
)

function onInput(event: Event): void {
  const value = (event.target as HTMLInputElement).value
  query.value = value
  if (!value.trim()) {
    results.value = []
    open.value = false
    emit('update:modelValue', null)
    return
  }

  if (debounceTimer !== null) clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(async () => {
    if (value.trim().length < 2) {
      results.value = []
      return
    }
    searching.value = true
    try {
      results.value = await geoApi.autocomplete(value.trim())
      open.value = results.value.length > 0
    } catch {
      results.value = []
      open.value = false
    } finally {
      searching.value = false
    }
  }, 300)
}

function selectPlace(place: GeoPlace): void {
  query.value = place.label
  open.value = false
  results.value = []
  emit('update:modelValue', place)
}

async function useMyPosition(): Promise<void> {
  locating.value = true
  try {
    const coords = await gps.getCurrentPosition()
    let label = `Ma position (${coords.latitude.toFixed(4)}, ${coords.longitude.toFixed(4)})`
    try {
      const rev = await geoApi.reverse(coords.latitude, coords.longitude)
      if (rev.label) label = rev.label
    } catch {
      // Fallback to coordinates label
    }
    selectPlace({
      label,
      latitude: coords.latitude,
      longitude: coords.longitude,
    })
  } catch (err) {
    settings.notify(err instanceof Error ? err.message : 'Position GPS indisponible.', 'warning')
  } finally {
    locating.value = false
  }
}

function handleBlur(): void {
  setTimeout(() => {
    open.value = false
  }, 180)
}
</script>

<template>
  <div class="field autocomplete">
    <label class="field-label" :for="id">{{ label }}</label>
    <div class="input-row">
      <div class="input-wrap">
        <MapPin :size="16" :stroke-width="1.5" class="input-icon" />
        <input
          :id="id"
          :value="query"
          type="text"
          class="input with-icon"
          :placeholder="placeholder"
          :disabled="disabled"
          autocomplete="off"
          @input="onInput"
          @focus="open = results.length > 0"
          @blur="handleBlur"
        />
        <Loader2 v-if="searching" :size="15" :stroke-width="1.5" class="input-spinner spin" />
      </div>
      <button
        v-if="allowGps"
        type="button"
        class="gps-btn"
        :disabled="disabled || locating"
        title="Utiliser ma position"
        aria-label="Utiliser ma position"
        @click="useMyPosition"
      >
        <Loader2 v-if="locating" :size="16" :stroke-width="1.5" class="spin" />
        <LocateFixed v-else :size="16" :stroke-width="1.5" />
      </button>
    </div>

    <ul v-if="open && results.length > 0" class="dropdown" role="listbox">
      <li v-for="(place, idx) in results" :key="`${place.latitude}-${place.longitude}-${idx}`">
        <button
          type="button"
          class="dropdown-item"
          @mousedown.prevent="selectPlace(place)"
        >
          <MapPin :size="14" :stroke-width="1.5" class="item-icon" />
          <span class="item-text">
            <span class="item-label">{{ place.label }}</span>
            <span v-if="place.region || place.country" class="item-meta">
              {{ [place.region, place.country].filter(Boolean).join(', ') }}
            </span>
          </span>
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.autocomplete {
  position: relative;
}

.input-row {
  display: flex;
  gap: 8px;
}

.input-wrap {
  position: relative;
  flex: 1;
  min-width: 0;
}

.input-icon {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-muted);
  pointer-events: none;
}

.with-icon {
  padding-left: 36px;
  padding-right: 34px;
}

.input-spinner {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-muted);
}

.gps-btn {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .gps-btn:hover:not(:disabled) {
    border-color: var(--accent);
    color: var(--accent);
    background: var(--accent-soft);
  }
}

.dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  z-index: 50;
  list-style: none;
  margin: 0;
  padding: 6px;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-float);
  max-height: 240px;
  overflow-y: auto;
}

.dropdown-item {
  width: 100%;
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px;
  border: none;
  border-radius: var(--radius-chip);
  background: transparent;
  text-align: left;
  color: var(--text);
}

@media (hover: hover) and (pointer: fine) {
  .dropdown-item:hover {
    background: var(--surface-raised);
  }
}

.item-icon {
  margin-top: 2px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.item-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.item-label {
  font-size: 13px;
  font-weight: 500;
}

.item-meta {
  font-size: 12px;
  color: var(--text-muted);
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
