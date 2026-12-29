<script setup lang="ts">
import BrandLogo from '@/components/common/BrandLogo.vue'
</script>

<template>
  <div class="auth-layout">
    <div class="auth-topo" aria-hidden="true" />
    <div class="auth-shell">
      <header class="auth-header">
        <BrandLogo :size="30" />
        <p class="auth-tagline">Itinéraires courts en voiture, moto ou vélo.</p>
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

/* Subtle topographic contour lines — quiet, flat, zero gradients */
.auth-topo {
  position: fixed;
  inset: 0;
  pointer-events: none;
  opacity: 0.4;
  background-image:
    radial-gradient(circle at 18% 22%, transparent 110px, rgba(31, 92, 67, 0.06) 111px, transparent 112px),
    radial-gradient(circle at 18% 22%, transparent 170px, rgba(31, 92, 67, 0.05) 171px, transparent 172px),
    radial-gradient(circle at 84% 78%, transparent 130px, rgba(31, 27, 22, 0.05) 131px, transparent 132px),
    radial-gradient(circle at 84% 78%, transparent 210px, rgba(31, 27, 22, 0.04) 211px, transparent 212px);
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
  padding: 24px 20px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

@media (min-width: 480px) {
  .auth-card {
    padding: 28px 28px;
  }
}
</style>
