<script setup lang="ts">
import { Loader2 } from 'lucide-vue-next'

withDefaults(
  defineProps<{
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'nav'
    size?: 'sm' | 'md' | 'lg'
    type?: 'button' | 'submit' | 'reset'
    loading?: boolean
    disabled?: boolean
    block?: boolean
  }>(),
  {
    variant: 'primary',
    size: 'md',
    type: 'button',
    loading: false,
    disabled: false,
    block: false,
  },
)
</script>

<template>
  <button
    :type="type"
    class="btn"
    :class="[`btn-${variant}`, `btn-${size}`, { 'btn-block': block }]"
    :disabled="disabled || loading"
  >
    <Loader2 v-if="loading" :size="16" :stroke-width="1.5" class="spin" />
    <slot />
  </button>
</template>

<style scoped>
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border-radius: var(--radius-control);
  border: 1px solid transparent;
  font-weight: 500;
  white-space: nowrap;
  transition:
    background-color var(--t-fast) var(--ease),
    border-color var(--t-fast) var(--ease),
    color var(--t-fast) var(--ease),
    transform var(--t-fast) var(--ease);
}

.btn:active:not(:disabled) {
  transform: scale(0.98);
}

.btn-sm {
  min-height: 36px;
  padding: 0 12px;
  font-size: 13px;
}

.btn-md {
  min-height: 44px;
  padding: 0 16px;
  font-size: 14px;
}

.btn-lg {
  min-height: 48px;
  padding: 0 20px;
  font-size: 15px;
}

.btn-block {
  width: 100%;
}

.btn-primary {
  background: var(--accent);
  color: var(--accent-text);
}

.btn-primary:active:not(:disabled) {
  background: var(--accent-hover);
}

@media (hover: hover) and (pointer: fine) {
  .btn-primary:hover:not(:disabled) {
    background: var(--accent-hover);
  }
}

.btn-secondary {
  background: var(--surface-raised);
  color: var(--text);
  border-color: var(--border);
}

.btn-secondary:active:not(:disabled) {
  border-color: var(--border-strong);
  background: var(--surface-active);
}

@media (hover: hover) and (pointer: fine) {
  .btn-secondary:hover:not(:disabled) {
    border-color: var(--border-strong);
    background: var(--surface-active);
  }
}

.btn-ghost {
  background: transparent;
  color: var(--text-secondary);
}

.btn-ghost:active:not(:disabled) {
  background: var(--surface-raised);
  color: var(--text);
}

@media (hover: hover) and (pointer: fine) {
  .btn-ghost:hover:not(:disabled) {
    background: var(--surface-raised);
    color: var(--text);
  }
}

.btn-danger {
  background: var(--danger-soft);
  color: var(--danger);
  border-color: rgba(184, 50, 39, 0.22);
}

.btn-danger:active:not(:disabled) {
  background: var(--danger-hover);
}

@media (hover: hover) and (pointer: fine) {
  .btn-danger:hover:not(:disabled) {
    background: var(--danger-hover);
  }
}

.btn-nav {
  background: var(--nav-raised);
  color: var(--nav-text);
  border-color: var(--nav-border);
}

.btn-nav:active:not(:disabled) {
  background: var(--nav-active);
}

@media (hover: hover) and (pointer: fine) {
  .btn-nav:hover:not(:disabled) {
    background: var(--nav-active);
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
