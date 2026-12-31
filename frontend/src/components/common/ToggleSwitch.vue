<script setup lang="ts">
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    ariaLabel?: string
    disabled?: boolean
  }>(),
  {
    ariaLabel: undefined,
    disabled: false,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const hasToggled = ref(false)

function toggle(): void {
  if (props.disabled) return
  hasToggled.value = true
  emit('update:modelValue', !props.modelValue)
}
</script>

<template>
  <button
    type="button"
    class="tm-switch"
    :class="{ on: modelValue, 'has-toggled': hasToggled }"
    role="switch"
    :aria-checked="modelValue"
    :aria-label="ariaLabel"
    :disabled="disabled"
    @click="toggle"
  >
    <span class="tm-switch-thumb" />
  </button>
</template>
