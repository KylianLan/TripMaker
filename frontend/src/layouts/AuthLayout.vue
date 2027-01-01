<script setup lang="ts">
import BrandLogo from '@/components/common/BrandLogo.vue'
</script>

<template>
  <div class="auth-layout">
    <svg
      class="auth-topo"
      viewBox="0 0 1440 900"
      preserveAspectRatio="xMidYMid slice"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M-80 210 C120 120, 290 260, 440 180 C590 100, 640 -20, 760 -60"
        stroke="var(--accent)"
        stroke-opacity="0.08"
        stroke-width="1"
      />
      <path
        d="M-100 310 C150 180, 350 340, 520 220 C680 110, 780 40, 920 -40"
        stroke="var(--accent)"
        stroke-opacity="0.08"
        stroke-width="1"
      />
      <path
        d="M780 940 C940 780, 1080 860, 1260 690 C1380 570, 1460 520, 1540 460"
        stroke="var(--text)"
        stroke-opacity="0.06"
        stroke-width="1"
      />
      <path
        d="M640 960 C860 720, 1020 790, 1210 610 C1350 470, 1440 410, 1540 340"
        stroke="var(--text)"
        stroke-opacity="0.06"
        stroke-width="1"
      />
    </svg>
    <div class="auth-shell">
      <header class="auth-header">
        <BrandLogo :size="30" />
        <p class="auth-tagline">Itinéraires courts en voiture, moto ou vélo</p>
      </header>
      <main class="auth-card card">
        <slot />
      </main>
    </div>
  </div>
</template>

<style scoped>
.auth-layout {
  position: relative;
  min-height: 100dvh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: calc(24px + var(--safe-top)) 16px calc(24px + var(--safe-bottom));
  background: var(--bg);
}

/* Subtle topographic contour lines */
.auth-topo {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.auth-shell {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 420px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.auth-header {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  text-align: center;
}

.auth-tagline {
  font-size: 13px;
  color: var(--text-secondary);
}

.auth-card {
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

@media (min-width: 480px) {
  .auth-card {
    padding: 32px;
  }
}
</style>
