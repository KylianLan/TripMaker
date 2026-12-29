<template>
  <div class="nav-layout">
    <slot />
  </div>
</template>

<style scoped>
.nav-layout {
  position: fixed;
  inset: 0;
  background: var(--nav-bg);
  color: var(--nav-text);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
</style>
