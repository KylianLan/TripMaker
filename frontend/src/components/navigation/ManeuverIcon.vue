<script setup lang="ts">
import { computed } from 'vue'
import {
  ArrowUp,
  CornerUpLeft,
  CornerUpRight,
  Flag,
  Merge,
  RotateCcw,
  Split,
  Undo2,
} from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    type?: number
    size?: number
  }>(),
  {
    type: 0,
    size: 28,
  },
)

// Valhalla maneuver type codes:
// 1-3 start, 4-6 destination, 9-10 slight/right, 11 sharp right, 12-13 u-turn,
// 14 sharp left, 15-16 left/slight left, 18-24 ramps/exits/merges, 26-27 roundabout
const iconComponent = computed(() => {
  switch (props.type) {
    case 4:
    case 5:
    case 6:
      return Flag
    case 9:
    case 10:
    case 11:
    case 18:
    case 20:
    case 23:
      return CornerUpRight
    case 14:
    case 15:
    case 16:
    case 19:
    case 21:
    case 24:
      return CornerUpLeft
    case 12:
    case 13:
      return Undo2
    case 22:
      return Merge
    case 25:
      return Split
    case 26:
    case 27:
      return RotateCcw
    default:
      return ArrowUp
  }
})
</script>

<template>
  <component :is="iconComponent" :size="size" :stroke-width="1.75" />
</template>
