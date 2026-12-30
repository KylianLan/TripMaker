<script setup lang="ts">
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-vue-next'
import { useSettingsStore } from '@/stores/settings'

const settings = useSettingsStore()
</script>

<template>
  <Teleport to="body">
    <div class="toast-stack" aria-live="polite">
      <TransitionGroup name="slide-up">
        <div
          v-for="toast in settings.toasts"
          :key="toast.id"
          class="toast"
          :class="`toast-${toast.kind}`"
          role="status"
        >
          <CheckCircle2 v-if="toast.kind === 'success'" :size="16" :stroke-width="1.5" />
          <AlertTriangle v-else-if="toast.kind === 'warning'" :size="16" :stroke-width="1.5" />
          <AlertCircle v-else-if="toast.kind === 'danger'" :size="16" :stroke-width="1.5" />
          <Info v-else :size="16" :stroke-width="1.5" />
          <span class="toast-text">{{ toast.message }}</span>
          <button
            type="button"
            class="toast-close"
            aria-label="Fermer"
            @click="settings.dismissToast(toast.id)"
          >
            <X :size="14" :stroke-width="1.5" />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.toast-stack {
  position: fixed;
  left: 16px;
  right: 16px;
  bottom: calc(var(--tabbar-h) + var(--safe-bottom) + 12px);
  z-index: 200;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  pointer-events: none;
}

@media (min-width: 901px) {
  .toast-stack {
    left: auto;
    right: 24px;
    bottom: 24px;
    align-items: flex-end;
  }
}

.toast {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  max-width: 420px;
  padding: 10px 12px;
  border-radius: var(--radius-control);
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--border-strong);
  box-shadow: var(--shadow-float);
  font-size: 13px;
}

.toast-success {
  background: var(--success-soft);
  color: var(--success);
  border-color: rgba(31, 110, 67, 0.22);
}

.toast-warning {
  background: var(--warning-soft);
  color: var(--warning);
  border-color: rgba(154, 99, 17, 0.22);
}

.toast-danger {
  background: var(--danger-soft);
  color: var(--danger);
  border-color: rgba(184, 50, 39, 0.22);
}

.toast-text {
  line-height: 1.35;
}

.toast-close {
  border: none;
  background: transparent;
  color: currentColor;
  opacity: 0.7;
  padding: 4px;
  display: inline-flex;
}

@media (hover: hover) and (pointer: fine) {
  .toast-close:hover {
    opacity: 1;
  }
}
</style>
