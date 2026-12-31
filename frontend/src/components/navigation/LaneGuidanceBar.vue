<script setup lang="ts">
import type { LaneDirection, LaneGuidanceItem } from '@/types'

withDefaults(
  defineProps<{
    lanes: LaneGuidanceItem[]
    dark?: boolean
  }>(),
  {
    dark: true,
  },
)

function isDirActive(lane: LaneGuidanceItem, dir: LaneDirection): boolean {
  if (!lane.active) return false
  if (lane.activeDirection) return lane.activeDirection === dir
  return true
}

function laneLabel(lane: LaneGuidanceItem): string {
  return lane.active ? 'Voie recommandée' : 'Voie à éviter'
}
</script>

<template>
  <div
    class="lane-bar"
    :class="{ 'lane-bar-light': !dark }"
    role="status"
    aria-label="Guidage par voies"
  >
    <div
      v-for="(lane, idx) in lanes"
      :key="idx"
      class="lane-slot"
      :class="{ 'lane-active': lane.active }"
      :aria-label="laneLabel(lane)"
    >
      <svg
        width="28"
        height="28"
        viewBox="0 0 28 28"
        fill="none"
        class="lane-svg"
        aria-hidden="true"
      >
        <g v-for="dir in lane.directions" :key="dir">
          <!-- Straight -->
          <path
            v-if="dir === 'straight'"
            d="M14 23V6M14 6L9.5 10.5M14 6L18.5 10.5"
            :stroke="isDirActive(lane, dir) ? '#ffffff' : 'rgba(255,255,255,0.28)'"
            :stroke-width="isDirActive(lane, dir) ? 2.8 : 2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <!-- Left -->
          <path
            v-else-if="dir === 'left'"
            d="M18 23V13C18 11.343 16.657 10 15 10H6.5M6.5 10L10.5 6M6.5 10L10.5 14"
            :stroke="isDirActive(lane, dir) ? '#ffffff' : 'rgba(255,255,255,0.28)'"
            :stroke-width="isDirActive(lane, dir) ? 2.8 : 2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <!-- Slight left -->
          <path
            v-else-if="dir === 'slight_left'"
            d="M17 23V16C17 14.5 16.4 13.2 15.3 12.1L9.5 6.5M9.5 6.5H14.5M9.5 6.5V11.5"
            :stroke="isDirActive(lane, dir) ? '#ffffff' : 'rgba(255,255,255,0.28)'"
            :stroke-width="isDirActive(lane, dir) ? 2.8 : 2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <!-- Right -->
          <path
            v-else-if="dir === 'right'"
            d="M10 23V13C10 11.343 11.343 10 13 10H21.5M21.5 10L17.5 6M21.5 10L17.5 14"
            :stroke="isDirActive(lane, dir) ? '#ffffff' : 'rgba(255,255,255,0.28)'"
            :stroke-width="isDirActive(lane, dir) ? 2.8 : 2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <!-- Slight right -->
          <path
            v-else-if="dir === 'slight_right'"
            d="M11 23V16C11 14.5 11.6 13.2 12.7 12.1L18.5 6.5M18.5 6.5H13.5M18.5 6.5V11.5"
            :stroke="isDirActive(lane, dir) ? '#ffffff' : 'rgba(255,255,255,0.28)'"
            :stroke-width="isDirActive(lane, dir) ? 2.8 : 2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <!-- U-turn left -->
          <path
            v-else-if="dir === 'uturn_left'"
            d="M19 23V11C19 8.239 16.761 6 14 6C11.239 6 9 8.239 9 11V19M9 19L5.5 15.5M9 19L12.5 15.5"
            :stroke="isDirActive(lane, dir) ? '#ffffff' : 'rgba(255,255,255,0.28)'"
            :stroke-width="isDirActive(lane, dir) ? 2.8 : 2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <!-- U-turn right -->
          <path
            v-else-if="dir === 'uturn_right'"
            d="M9 23V11C9 8.239 11.239 6 14 6C16.761 6 19 8.239 19 11V19M19 19L15.5 15.5M19 19L22.5 15.5"
            :stroke="isDirActive(lane, dir) ? '#ffffff' : 'rgba(255,255,255,0.28)'"
            :stroke-width="isDirActive(lane, dir) ? 2.8 : 2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </g>
      </svg>
    </div>
  </div>
</template>

<style scoped>
.lane-bar {
  pointer-events: auto;
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  padding: 8px 12px;
  border-radius: 0 0 var(--radius-panel) var(--radius-panel);
  background: var(--nav-banner-sub);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color 280ms var(--ease);
}

.lane-bar-light {
  background: var(--nav-banner-light-sub);
  border-color: rgba(255, 255, 255, 0.16);
  box-shadow: var(--shadow-hud-light);
}

.lane-slot {
  width: 44px;
  height: 36px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  position: relative;
}

.lane-slot + .lane-slot::before {
  content: '';
  position: absolute;
  left: 0;
  top: 6px;
  bottom: 6px;
  width: 1px;
  border-left: 1px dashed rgba(255, 255, 255, 0.22);
}

.lane-svg {
  display: block;
}
</style>
