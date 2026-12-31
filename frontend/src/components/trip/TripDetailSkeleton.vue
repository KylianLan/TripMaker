<script setup lang="ts">
import type { GenerationJobStatus } from '@/types'

defineProps<{
  stage?: GenerationJobStatus
}>()
</script>

<template>
  <div class="detail-skeleton" aria-hidden="true">
    <div class="skel-main">
      <!-- Map skeleton -->
      <div class="skel-map tm-skeleton" :class="{ 'is-emphasis': stage === 'fetching_pois' || stage === 'routing' }">
        <span class="skel-pin pin-1" />
        <span class="skel-pin pin-2" />
        <span class="skel-pin pin-3" />
      </div>

      <!-- Summary card skeleton -->
      <div class="card skel-card" :class="{ 'is-emphasis': stage === 'llm_selecting' }">
        <div class="skel-line title tm-skeleton" />
        <div class="skel-line sub tm-skeleton" />
        <div class="skel-line text tm-skeleton" />
        <div class="skel-line text short tm-skeleton" />

        <div class="skel-chips">
          <div class="skel-chip tm-skeleton" />
          <div class="skel-chip wide tm-skeleton" />
          <div class="skel-chip tm-skeleton" />
        </div>

        <div class="skel-btns">
          <div class="skel-btn tm-skeleton" />
          <div class="skel-btn tm-skeleton" />
        </div>
      </div>
    </div>

    <!-- Roadbook stops skeleton -->
    <div class="skel-roadbook">
      <div class="skel-head">
        <div class="skel-line head-label tm-skeleton" />
        <div class="skel-line head-count tm-skeleton" />
      </div>
      <div
        v-for="i in 3"
        :key="i"
        class="card skel-stop"
        :class="{ 'is-emphasis': stage === 'llm_selecting' }"
      >
        <div class="skel-stop-badge tm-skeleton" />
        <div class="skel-stop-body">
          <div class="skel-line stop-title tm-skeleton" />
          <div class="skel-line stop-sub tm-skeleton" />
          <div class="skel-line text tm-skeleton" />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.detail-skeleton {
  display: grid;
  grid-template-columns: 1fr;
  gap: 20px;
}

@media (min-width: 1024px) {
  .detail-skeleton {
    grid-template-columns: 1.15fr 0.85fr;
    align-items: start;
  }
}

.skel-main,
.skel-roadbook {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.skel-map {
  position: relative;
  height: 320px;
  border-radius: var(--radius-card);
  border: 1px solid var(--border);
  transition: border-color 280ms var(--ease);
}

.skel-pin {
  position: absolute;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--surface);
  border: 2px solid var(--border-strong);
  opacity: 0.72;
}

.pin-1 {
  top: 32%;
  left: 28%;
}

.pin-2 {
  top: 56%;
  left: 58%;
}

.pin-3 {
  top: 28%;
  left: 72%;
}

.skel-card {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: border-color 280ms var(--ease);
}

.is-emphasis {
  border-color: rgba(31, 92, 67, 0.35);
}

.skel-line {
  height: 14px;
  border-radius: var(--radius-chip);
}

.skel-line.title {
  height: 24px;
  width: 72%;
}

.skel-line.sub {
  height: 14px;
  width: 48%;
}

.skel-line.text {
  width: 96%;
}

.skel-line.text.short {
  width: 68%;
}

.skel-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 4px;
}

.skel-chip {
  height: 28px;
  width: 76px;
  border-radius: var(--radius-chip);
}

.skel-chip.wide {
  width: 112px;
}

.skel-btns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  padding-top: 4px;
}

.skel-btn {
  height: 44px;
  border-radius: var(--radius-control);
}

.skel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-left: 48px;
}

.skel-line.head-label {
  height: 18px;
  width: 130px;
}

.skel-line.head-count {
  height: 14px;
  width: 60px;
}

.skel-stop {
  padding: 16px;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  transition: border-color 280ms var(--ease);
}

.skel-stop-badge {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  flex-shrink: 0;
}

.skel-stop-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.skel-line.stop-title {
  height: 16px;
  width: 58%;
}

.skel-line.stop-sub {
  height: 12px;
  width: 34%;
}
</style>
