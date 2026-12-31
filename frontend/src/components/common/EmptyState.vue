<script setup lang="ts">
defineProps<{
  title: string
  description?: string
}>()
</script>

<template>
  <div class="empty-state">
    <div v-if="$slots.icon" class="empty-icon">
      <slot name="icon" />
    </div>
    <h3>{{ title }}</h3>
    <p v-if="description" class="empty-desc">{{ description }}</p>
    <div v-if="$slots.action" class="empty-action">
      <slot name="action" />
    </div>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
  padding: 32px 20px;
  border-radius: var(--radius-card);
  background: var(--surface);
  border: 1px dashed var(--border-strong);
}

.empty-state h3 {
  font-weight: 500;
}

.empty-icon {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-control);
  background: var(--surface-raised);
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 4px;
}

.empty-desc {
  font-size: 13px;
  color: var(--text-secondary);
  max-width: 340px;
}

.empty-action {
  margin-top: 8px;
}
</style>
