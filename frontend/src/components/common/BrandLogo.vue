<script setup lang="ts">
withDefaults(
  defineProps<{
    size?: number
    showText?: boolean
    tone?: 'light' | 'dark'
  }>(),
  {
    size: 28,
    showText: true,
    tone: 'light',
  },
)
</script>

<template>
  <span class="brand" :class="`brand-${tone}`">
    <svg
      :width="size"
      :height="size"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
    >
      <rect
        width="32"
        height="32"
        rx="8"
        :fill="tone === 'dark' ? '#4fb384' : '#1f5c43'"
      />
      <path
        d="M9 22.5C9 19.5 13 18.5 16 16C19 13.5 23 12.5 23 9.5"
        :stroke="tone === 'dark' ? '#12110f' : '#fdfbf7'"
        stroke-width="2"
        stroke-linecap="round"
      />
      <circle
        cx="9"
        cy="22.5"
        r="2.6"
        :fill="tone === 'dark' ? '#12110f' : '#fdfbf7'"
      />
      <circle
        cx="23"
        cy="9.5"
        r="2.6"
        :fill="tone === 'dark' ? '#1c1a18' : '#f7f4ee'"
        :stroke="tone === 'dark' ? '#12110f' : '#fdfbf7'"
        stroke-width="1.2"
      />
    </svg>
    <span v-if="showText" class="brand-name">TripMaker</span>
  </span>
</template>

<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  user-select: none;
}

.brand-name {
  font-size: 16px;
  font-weight: 600;
  letter-spacing: -0.015em;
  line-height: 1;
}

.brand-light .brand-name {
  color: var(--text);
}

.brand-dark .brand-name {
  color: var(--nav-text);
}
</style>
