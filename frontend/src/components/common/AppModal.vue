<script setup lang="ts">
import { onUnmounted, watch } from 'vue'
import { X } from 'lucide-vue-next'
import { lockScroll, unlockScroll } from '@/utils/scrollLock'

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    dark?: boolean
    width?: string
  }>(),
  {
    dark: undefined,
    width: '480px',
  },
)

const emit = defineEmits<{
  close: []
}>()

let locked = false

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen && !locked) {
      locked = true
      lockScroll()
    } else if (!isOpen && locked) {
      locked = false
      unlockScroll()
    }
  },
  { immediate: true },
)

onUnmounted(() => {
  if (locked) {
    locked = false
    unlockScroll()
  }
})
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="open"
        class="modal-backdrop"
        :class="{ 'modal-dark': dark === true, 'modal-light': dark === false }"
        @click.self="emit('close')"
      >
        <div
          class="modal-panel"
          :style="{ maxWidth: width }"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
        >
          <header class="modal-header">
            <h3>{{ title }}</h3>
            <button type="button" class="modal-close" aria-label="Fermer" @click="emit('close')">
              <X :size="18" :stroke-width="1.5" />
            </button>
          </header>
          <div class="modal-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="modal-footer">
            <slot name="footer" />
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding: 16px;
  padding-bottom: calc(16px + var(--safe-bottom));
  background: rgba(31, 27, 22, 0.42);
}

@media (min-width: 640px) {
  .modal-backdrop {
    align-items: center;
  }
}

.modal-panel {
  width: 100%;
  max-height: calc(100dvh - var(--safe-top) - var(--safe-bottom) - 32px);
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-panel);
  box-shadow: var(--shadow-float);
  overflow: hidden;
}

.modal-dark .modal-panel {
  --bg: var(--nav-bg);
  --surface: var(--nav-card);
  --surface-raised: var(--nav-raised);
  --surface-active: var(--nav-active);
  --text: var(--nav-text);
  --text-secondary: var(--nav-secondary);
  --text-muted: var(--nav-muted);
  --border: var(--nav-border);
  --border-strong: rgba(239, 233, 222, 0.22);
  --accent: var(--nav-accent);
  --accent-hover: #3ea073;
  --accent-soft: var(--nav-accent-soft);
  --accent-text: var(--nav-bg);
  --danger: var(--nav-danger);
  --danger-soft: rgba(224, 97, 85, 0.14);
  --danger-hover: rgba(224, 97, 85, 0.24);
  --warning: var(--nav-warning);
  --warning-soft: rgba(212, 150, 58, 0.16);
  --switch-thumb: var(--nav-text);
  --switch-thumb-on: var(--nav-bg);
  background: var(--nav-card);
  border-color: var(--nav-border);
  color: var(--nav-text);
}

.modal-light .modal-panel {
  color-scheme: light;
  --bg: #f7f4ee;
  --surface: #fdfbf7;
  --surface-raised: #efe9df;
  --surface-active: #e6dfd3;
  --border: rgba(31, 27, 22, 0.09);
  --border-strong: rgba(31, 27, 22, 0.16);
  --text: #1f1b16;
  --text-secondary: #5e554a;
  --text-muted: #7b7266;
  --accent: #1f5c43;
  --accent-hover: #174734;
  --accent-soft: #e6efe9;
  --accent-text: #fdfbf7;
  --accent-border: rgba(31, 92, 67, 0.16);
  --danger: #b83227;
  --danger-hover: #f4dcd9;
  --danger-soft: #faeae8;
  --danger-border: rgba(184, 50, 39, 0.22);
  --warning: #9a6311;
  --warning-soft: #f8efe0;
  --warning-border: rgba(154, 99, 17, 0.22);
  --success: #1f6e43;
  --success-soft: #e4f1ea;
  --success-border: rgba(31, 110, 67, 0.2);
  --info: #2d5a7b;
  --info-soft: #e7eff5;
  --info-border: rgba(45, 90, 123, 0.2);
  --switch-thumb: #fdfbf7;
  --switch-thumb-on: #fdfbf7;
  background: var(--surface);
  border-color: var(--border-strong);
  color: var(--text);
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
}

.modal-header h3 {
  font-size: 16px;
  font-weight: 500;
}

.modal-dark .modal-header {
  border-bottom-color: var(--nav-border);
}

.modal-close {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-control);
  border: none;
  background: transparent;
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .modal-close:hover {
    background: var(--surface-raised);
    color: var(--text);
  }
}

.modal-dark .modal-close {
  color: var(--nav-muted);
}

@media (hover: hover) and (pointer: fine) {
  .modal-dark .modal-close:hover {
    background: var(--nav-raised);
    color: var(--nav-text);
  }
}

.modal-body {
  padding: 16px;
  overflow-y: auto;
  overscroll-behavior: contain;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.modal-footer {
  padding: 12px 16px;
  border-top: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.modal-dark .modal-footer {
  border-top-color: var(--nav-border);
}
</style>
