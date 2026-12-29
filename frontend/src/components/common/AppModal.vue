<script setup lang="ts">
import { watch } from 'vue'
import { X } from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    dark?: boolean
    width?: string
  }>(),
  {
    dark: false,
    width: '480px',
  },
)

const emit = defineEmits<{
  close: []
}>()

watch(
  () => props.open,
  (isOpen) => {
    document.body.style.overflow = isOpen ? 'hidden' : ''
  },
)
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="open"
        class="modal-backdrop"
        :class="{ 'modal-dark': dark }"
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
  max-height: 88vh;
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-panel);
  box-shadow: var(--shadow-float);
  overflow: hidden;
}

.modal-dark .modal-panel {
  background: var(--nav-card);
  border-color: var(--nav-border);
  color: var(--nav-text);
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border);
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

.modal-close:hover {
  background: var(--surface-raised);
  color: var(--text);
}

.modal-dark .modal-close {
  color: var(--nav-muted);
}

.modal-dark .modal-close:hover {
  background: var(--nav-raised);
  color: var(--nav-text);
}

.modal-body {
  padding: 16px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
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
