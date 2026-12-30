<script setup lang="ts">
import { Bike, Car, Minus, Plus } from 'lucide-vue-next'
import type { TransportMode } from '@/types'

const props = withDefaults(
  defineProps<{
    modelValue: TransportMode
    carCapacity?: number
    showCapacity?: boolean
  }>(),
  {
    carCapacity: 5,
    showCapacity: true,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: TransportMode]
  'update:carCapacity': [value: number]
}>()

const options: { value: TransportMode; label: string; meta: string }[] = [
  { value: 'car', label: 'Voiture', meta: '1 à 9 pers.' },
  { value: 'motorcycle', label: 'Moto', meta: '2 pers. max' },
  { value: 'bike', label: 'Vélo', meta: 'Illimité' },
]

function stepCapacity(delta: number): void {
  const next = Math.max(1, Math.min(9, (props.carCapacity ?? 5) + delta))
  emit('update:carCapacity', next)
}
</script>

<template>
  <div class="vehicle-selector">
    <div class="mode-grid" role="radiogroup" aria-label="Mode de transport">
      <button
        v-for="opt in options"
        :key="opt.value"
        type="button"
        role="radio"
        :aria-checked="modelValue === opt.value"
        class="mode-card toggle-squash"
        :class="{ active: modelValue === opt.value }"
        @click="emit('update:modelValue', opt.value)"
      >
        <Car v-if="opt.value === 'car'" :size="18" :stroke-width="1.5" />
        <svg
          v-else-if="opt.value === 'motorcycle'"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <circle cx="5.5" cy="16.5" r="3" />
          <circle cx="18.5" cy="16.5" r="3" />
          <path d="M8.5 16.5h4.5l2.5-5.5h-4L9 13.5" />
          <path d="M13 8h3l2.5 5.5" />
        </svg>
        <Bike v-else :size="18" :stroke-width="1.5" />
        <span class="mode-label">{{ opt.label }}</span>
        <span class="mode-meta tabular">{{ opt.meta }}</span>
      </button>
    </div>

    <div v-if="showCapacity" class="capacity-row">
      <template v-if="modelValue === 'car'">
        <div class="capacity-info">
          <span class="capacity-title">Capacité de la voiture</span>
          <span class="capacity-sub">Nombre maximal de voyageurs, conducteur inclus</span>
        </div>
        <div class="stepper">
          <button
            type="button"
            class="stepper-btn"
            aria-label="Diminuer la capacité"
            :disabled="carCapacity <= 1"
            @click="stepCapacity(-1)"
          >
            <Minus :size="16" :stroke-width="1.5" />
          </button>
          <span class="stepper-value tabular">{{ carCapacity }}</span>
          <button
            type="button"
            class="stepper-btn"
            aria-label="Augmenter la capacité"
            :disabled="carCapacity >= 9"
            @click="stepCapacity(1)"
          >
            <Plus :size="16" :stroke-width="1.5" />
          </button>
        </div>
      </template>
      <template v-else-if="modelValue === 'motorcycle'">
        <span class="capacity-sub">Capacité fixée à 2 personnes maximum pour une moto.</span>
      </template>
      <template v-else>
        <span class="capacity-sub">Aucune limite de participants pour une sortie à vélo.</span>
      </template>
    </div>
  </div>
</template>

<style scoped>
.vehicle-selector {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.mode-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.mode-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding: 12px;
  min-height: 76px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
  text-align: left;
  transition:
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease),
    color var(--t-fast) var(--ease);
}

@media (hover: hover) and (pointer: fine) {
  .mode-card:hover {
    border-color: var(--border-strong);
    color: var(--text);
  }
}

.mode-card.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.mode-label {
  font-size: 14px;
  font-weight: 500;
  color: var(--text);
  margin-top: 2px;
}

.mode-card.active .mode-label {
  color: var(--accent);
}

.mode-meta {
  font-size: 12px;
  color: var(--text-muted);
}

.capacity-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  border: 1px solid var(--border);
  min-height: 48px;
}

.capacity-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.capacity-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--text);
}

.capacity-sub {
  font-size: 12px;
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
  background: var(--surface);
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .stepper-btn:hover:not(:disabled) {
    background: var(--accent-soft);
    border-color: var(--accent);
    color: var(--accent);
  }
}

.stepper-value {
  min-width: 24px;
  text-align: center;
  font-size: 15px;
  font-weight: 600;
}
</style>
