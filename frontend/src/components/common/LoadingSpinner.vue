<script setup lang="ts">
import { Loader2 } from 'lucide-vue-next'

withDefaults(
  defineProps<{
    label?: string
    size?: number
  }>(),
  {
    label: 'Chargement...',
    size: 20,
  },
)
</script>

<template>
  <div class="loading-state" role="status">
    <Loader2 :size="size" :stroke-width="1.5" class="spin" />
    <span v-if="label">{{ label }}</span>
  </div>
</template>

<style scoped>
.loading-state {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 20px;
  color: var(--text-secondary);
  font-size: 14px;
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
