<script setup lang="ts">
import { LocateFixed, Pause, Play, Square, Volume2, VolumeX, X } from 'lucide-vue-next'
import ManeuverIcon from './ManeuverIcon.vue'
import { useNavigationStore } from '@/stores/navigation'
import { useSettingsStore } from '@/stores/settings'
import { formatDistance, formatDuration, formatEta } from '@/utils/format'

withDefaults(
  defineProps<{
    showRecenter?: boolean
    dark?: boolean
  }>(),
  {
    showRecenter: false,
    dark: true,
  },
)

const emit = defineEmits<{
  startSim: []
  togglePause: []
  setSpeed: [speed: 1 | 5 | 10]
  stop: []
  recenter: []
}>()

const nav = useNavigationStore()
const settings = useSettingsStore()

const speeds: (1 | 5 | 10)[] = [1, 5, 10]
</script>

<template>
  <!-- Top maneuver banner (Google Maps style) -->
  <header class="hud-top" :class="{ 'hud-light': !dark }">
    <div class="maneuver-card">
      <div class="maneuver-icon">
        <ManeuverIcon :type="nav.currentManeuver?.type" :size="30" />
      </div>
      <div class="maneuver-body">
        <div class="maneuver-dist tabular">
          {{ formatDistance(nav.distanceToNextManeuver) }}
        </div>
        <div class="maneuver-instruction">
          {{
            nav.currentManeuver?.instruction ||
            (nav.currentManeuver?.street_names?.join(', ') || 'Suivez l’itinéraire')
          }}
        </div>
      </div>
      <button
        type="button"
        class="hud-close"
        aria-label="Quitter le guidage"
        @click="emit('stop')"
      >
        <X :size="20" :stroke-width="1.5" />
      </button>
    </div>

    <div v-if="nav.offRoute || nav.rerouting" class="hud-alert">
      {{ nav.rerouting ? 'Recalcul de l’itinéraire en cours...' : 'Hors itinéraire — retour sur la trace' }}
    </div>
  </header>

  <!-- Bottom stats & simulation bar (Google Maps style) -->
  <footer class="hud-bottom" :class="{ 'hud-light': !dark }">
    <Transition name="slide-up">
      <div v-if="showRecenter" class="recenter-row">
        <button type="button" class="recenter-pill" @click="emit('recenter')">
          <LocateFixed :size="16" :stroke-width="1.75" />
          <span>Recentrer</span>
        </button>
      </div>
    </Transition>

    <div class="hud-panel">
      <div class="stats-row">
        <div class="stat">
          <span class="stat-val tabular">{{ formatDistance(nav.remainingDistanceMeters) }}</span>
          <span class="stat-lbl">restants</span>
        </div>
        <div class="stat">
          <span class="stat-val tabular">{{ formatDuration(nav.remainingDurationSeconds) }}</span>
          <span class="stat-lbl">durée</span>
        </div>
        <div class="stat">
          <span class="stat-val tabular">{{ formatEta(nav.remainingDurationSeconds) }}</span>
          <span class="stat-lbl">arrivée</span>
        </div>
        <button
          type="button"
          class="hud-icon-btn"
          :class="{ muted: !settings.voiceEnabled }"
          :aria-label="settings.voiceEnabled ? 'Couper la voix' : 'Activer la voix'"
          @click="settings.setVoiceEnabled(!settings.voiceEnabled)"
        >
          <Volume2 v-if="settings.voiceEnabled" :size="18" :stroke-width="1.5" />
          <VolumeX v-else :size="18" :stroke-width="1.5" />
        </button>
      </div>

      <div class="controls-row">
        <template v-if="nav.isSimulating">
          <button type="button" class="ctrl-btn" @click="emit('togglePause')">
            <Play v-if="nav.isPaused" :size="16" :stroke-width="1.5" />
            <Pause v-else :size="16" :stroke-width="1.5" />
            {{ nav.isPaused ? 'Reprendre' : 'Pause' }}
          </button>
          <div class="speed-group" role="group" aria-label="Vitesse de simulation">
            <button
              v-for="sp in speeds"
              :key="sp"
              type="button"
              class="speed-btn tabular"
              :class="{ active: nav.simulationSpeed === sp }"
              @click="emit('setSpeed', sp)"
            >
              {{ sp }}x
            </button>
          </div>
          <button type="button" class="ctrl-btn ctrl-danger" @click="emit('stop')">
            <Square :size="14" :stroke-width="1.5" />
            Arrêter
          </button>
        </template>
        <template v-else>
          <button type="button" class="ctrl-btn ctrl-accent" @click="emit('startSim')">
            <Play :size="15" :stroke-width="1.5" />
            Simuler le trajet
          </button>
          <button type="button" class="ctrl-btn ctrl-danger" @click="emit('stop')">
            <Square :size="14" :stroke-width="1.5" />
            Arrêter
          </button>
        </template>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.hud-top {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 20;
  padding: calc(12px + var(--safe-top)) 12px 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  pointer-events: none;
}

.maneuver-card {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 14px;
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  padding: 14px 16px;
  border-radius: 16px;
  background: #174532;
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #f4f7f5;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
  transition: background-color 280ms var(--ease), color 280ms var(--ease);
}

.hud-light .maneuver-card {
  background: #1f5c43;
  border-color: rgba(255, 255, 255, 0.18);
  color: #ffffff;
  box-shadow: 0 6px 20px rgba(31, 27, 22, 0.2);
}

.maneuver-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.14);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.maneuver-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.maneuver-dist {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.08;
  letter-spacing: -0.02em;
  color: #ffffff;
}

.maneuver-instruction {
  font-size: 14px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.9);
  line-height: 1.3;
}

.hud-close {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  border: none;
  background: rgba(255, 255, 255, 0.14);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

@media (hover: hover) and (pointer: fine) {
  .hud-close:hover {
    background: rgba(255, 255, 255, 0.24);
  }
}

.hud-alert {
  pointer-events: auto;
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  padding: 8px 14px;
  border-radius: var(--radius-control);
  background: var(--nav-warning);
  color: #12110f;
  font-size: 13px;
  font-weight: 600;
  text-align: center;
}

.hud-bottom {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 20;
  padding: 0 12px calc(12px + var(--safe-bottom));
  pointer-events: none;
}

.recenter-row {
  max-width: 640px;
  width: 100%;
  margin: 0 auto 10px;
  display: flex;
  justify-content: flex-end;
}

.recenter-pill {
  pointer-events: auto;
  min-height: 42px;
  padding: 0 16px;
  border-radius: 999px;
  background: var(--nav-card);
  border: 1px solid rgba(79, 179, 132, 0.45);
  color: var(--nav-accent);
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.35);
  transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}

.hud-light .recenter-pill {
  background: var(--surface);
  border-color: rgba(31, 92, 67, 0.25);
  color: var(--accent);
  box-shadow: 0 4px 14px rgba(31, 27, 22, 0.16);
}

.recenter-pill:active {
  background: var(--nav-raised);
}

.hud-light .recenter-pill:active {
  background: var(--surface-raised);
}

@media (hover: hover) and (pointer: fine) {
  .recenter-pill:hover {
    background: var(--nav-raised);
  }
  .hud-light .recenter-pill:hover {
    background: var(--surface-raised);
  }
}

.hud-panel {
  pointer-events: auto;
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  padding: 14px 16px;
  border-radius: 20px;
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.32);
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: background-color 280ms var(--ease), border-color 280ms var(--ease);
}

.hud-light .hud-panel {
  background: var(--surface);
  border-color: var(--border);
  box-shadow: 0 8px 24px rgba(31, 27, 22, 0.14);
}

.stats-row {
  display: flex;
  align-items: center;
  gap: 18px;
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.stat-val {
  font-size: 18px;
  font-weight: 700;
  color: var(--nav-text);
}

.hud-light .stat-val {
  color: var(--text);
}

.stat-lbl {
  font-size: 11px;
  color: var(--nav-muted);
}

.hud-light .stat-lbl {
  color: var(--text-muted);
}

.hud-icon-btn {
  margin-left: auto;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: 1px solid var(--nav-border);
  background: var(--nav-raised);
  color: var(--nav-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.hud-light .hud-icon-btn {
  border-color: var(--border);
  background: var(--surface-raised);
  color: var(--accent);
}

.hud-icon-btn.muted {
  color: var(--nav-muted);
}

.hud-light .hud-icon-btn.muted {
  color: var(--text-muted);
}

.controls-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ctrl-btn {
  flex: 1;
  min-height: 42px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid var(--nav-border);
  background: var(--nav-raised);
  color: var(--nav-text);
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}

.hud-light .ctrl-btn {
  border-color: var(--border);
  background: var(--surface-raised);
  color: var(--text);
}

.ctrl-accent {
  background: var(--nav-accent-soft);
  border-color: rgba(79, 179, 132, 0.32);
  color: var(--nav-accent);
}

.hud-light .ctrl-accent {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--accent-text);
}

.ctrl-danger {
  color: var(--nav-danger);
  border-color: rgba(224, 97, 85, 0.3);
}

.hud-light .ctrl-danger {
  color: var(--danger);
  background: var(--danger-soft);
  border-color: rgba(184, 50, 39, 0.22);
}

.speed-group {
  display: inline-flex;
  border-radius: 999px;
  border: 1px solid var(--nav-border);
  overflow: hidden;
}

.hud-light .speed-group {
  border-color: var(--border);
}

.speed-btn {
  min-width: 40px;
  height: 40px;
  border: none;
  background: var(--nav-raised);
  color: var(--nav-muted);
  font-size: 13px;
  font-weight: 600;
}

.hud-light .speed-btn {
  background: var(--surface-raised);
  color: var(--text-secondary);
}

.speed-btn.active {
  background: var(--nav-accent);
  color: var(--nav-bg);
}

.hud-light .speed-btn.active {
  background: var(--accent);
  color: var(--accent-text);
}
</style>
