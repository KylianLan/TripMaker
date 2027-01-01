<script setup lang="ts">
import { computed } from 'vue'
import {
  AlertTriangle,
  ArrowLeft,
  Circle,
  LocateFixed,
  Navigation,
  Pause,
  Play,
  Route,
  Search,
  Square,
  Volume2,
  VolumeX,
  WifiOff,
  X,
} from 'lucide-vue-next'
import ManeuverIcon from '@/components/navigation/ManeuverIcon.vue'
import LaneGuidanceBar from '@/components/navigation/LaneGuidanceBar.vue'
import { useLiveStore } from '@/stores/live'
import { useNavigationStore } from '@/stores/navigation'
import { useSettingsStore } from '@/stores/settings'
import { formatDistance, formatDuration, formatEta } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    dark?: boolean
    is3d?: boolean
    bearing?: number
    isGuiding?: boolean
    showRecenter?: boolean
    isOffline?: boolean
    destinationLabel?: string | null
  }>(),
  {
    dark: true,
    is3d: true,
    bearing: 0,
    isGuiding: false,
    showRecenter: false,
    isOffline: false,
    destinationLabel: null,
  },
)

const emit = defineEmits<{
  back: []
  toggle3d: []
  resetNorth: []
  recenter: []
  openRoute: []
  exitRoute: []
  openReport: []
  startRecord: []
  pauseRecord: []
  resumeRecord: []
  stopRecord: []
  startSim: []
  toggleSimPause: []
  setSimSpeed: [speed: 1 | 5 | 10]
}>()

const live = useLiveStore()
const nav = useNavigationStore()
const settings = useSettingsStore()

const speeds: (1 | 5 | 10)[] = [1, 5, 10]

const isRecordingActive = computed(
  () => live.status === 'recording' || live.status === 'paused',
)

const formattedTimer = computed(() => {
  const totalSec = live.durationSeconds
  const hours = Math.floor(totalSec / 3600)
  const mins = Math.floor((totalSec % 3600) / 60)
  const secs = totalSec % 60
  if (hours > 0) {
    return `${hours}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
})
</script>

<template>
  <!-- Top HUD -->
  <header class="live-top" :class="{ 'live-light': !dark }">
    <div v-if="isGuiding" class="guiding-stack">
      <div class="maneuver-card" :class="{ 'has-lanes': nav.activeLanes.length >= 2 }">
        <div class="maneuver-icon">
          <ManeuverIcon :type="nav.currentManeuver?.type" :size="28" />
        </div>
        <div class="maneuver-body">
          <div class="maneuver-dist mono">
            {{ formatDistance(nav.distanceToNextManeuver) }}
          </div>
          <div class="maneuver-instruction">
            {{
              nav.currentManeuver?.instruction ||
              nav.currentManeuver?.street_names?.join(', ') ||
              'Suivez l’itinéraire'
            }}
          </div>
        </div>
        <button
          type="button"
          class="hud-square-btn"
          aria-label="Quitter l’itinéraire"
          title="Quitter l’itinéraire"
          @click="emit('exitRoute')"
        >
          <X :size="18" :stroke-width="1.5" />
        </button>
      </div>

      <LaneGuidanceBar
        v-if="nav.activeLanes.length >= 2"
        :lanes="nav.activeLanes"
        :dark="dark"
      />

      <div v-if="nav.offRoute || nav.rerouting" class="hud-alert">
        {{ nav.rerouting ? 'Recalcul de l’itinéraire' : 'Hors itinéraire — recalcul' }}
      </div>

      <div class="tool-strip">
        <button
          type="button"
          class="tool-pill"
          aria-label="Retour au menu"
          title="Retour"
          @click="emit('back')"
        >
          <ArrowLeft :size="16" :stroke-width="1.5" />
        </button>
        <div class="tool-spacer" />
        <button
          type="button"
          class="tool-pill"
          :class="{ muted: !settings.voiceEnabled }"
          :aria-label="settings.voiceEnabled ? 'Couper la voix' : 'Activer la voix'"
          @click="settings.setVoiceEnabled(!settings.voiceEnabled)"
        >
          <Volume2 v-if="settings.voiceEnabled" :size="16" :stroke-width="1.5" />
          <VolumeX v-else :size="16" :stroke-width="1.5" />
        </button>
        <button
          type="button"
          class="tool-pill mono"
          :aria-label="is3d ? 'Passer en vue 2D' : 'Passer en vue 3D'"
          @click="emit('toggle3d')"
        >
          {{ is3d ? '3D' : '2D' }}
        </button>
        <button
          type="button"
          class="tool-pill compass-pill"
          aria-label="Orienter vers le nord"
          title="Nord en haut"
          @click="emit('resetNorth')"
        >
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            class="compass-needle"
            :style="{ transform: `rotate(${-bearing}deg)` }"
            aria-hidden="true"
          >
            <polygon points="12,3 15.5,12 12,10.5 8.5,12" fill="#d93829" />
            <polygon points="12,21 15.5,12 12,13.5 8.5,12" :fill="dark ? '#a39a8e' : '#7b7266'" />
          </svg>
        </button>
      </div>
    </div>

    <div v-else class="roam-top-row">
      <button
        type="button"
        class="roam-icon-btn"
        aria-label="Retour"
        title="Retour"
        @click="emit('back')"
      >
        <ArrowLeft :size="18" :stroke-width="1.5" />
      </button>

      <button type="button" class="search-trigger" @click="emit('openRoute')">
        <Search :size="16" :stroke-width="1.5" class="search-icon" />
        <span class="search-label">
          {{ destinationLabel || 'Choisir un itinéraire' }}
        </span>
      </button>

      <button
        type="button"
        class="roam-icon-btn mode-pill mono"
        :class="{ active: is3d }"
        :aria-label="is3d ? 'Passer en vue 2D' : 'Passer en vue 3D'"
        @click="emit('toggle3d')"
      >
        {{ is3d ? '3D' : '2D' }}
      </button>

      <button
        type="button"
        class="roam-icon-btn compass-btn"
        aria-label="Orienter vers le nord"
        title="Nord en haut"
        @click="emit('resetNorth')"
      >
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          class="compass-needle"
          :style="{ transform: `rotate(${-bearing}deg)` }"
          aria-hidden="true"
        >
          <polygon points="12,3 15.5,12 12,10.5 8.5,12" fill="#d93829" />
          <polygon points="12,21 15.5,12 12,13.5 8.5,12" :fill="dark ? '#a39a8e' : '#7b7266'" />
        </svg>
      </button>
    </div>

    <div v-if="isOffline || live.totalPendingSync > 0" class="status-pills">
      <span v-if="isOffline" class="status-pill is-offline">
        <WifiOff :size="14" :stroke-width="1.5" />
        Hors-ligne — trace enregistrée localement
      </span>
      <span v-else-if="live.totalPendingSync > 0" class="status-pill is-sync mono">
        {{ live.totalPendingSync }} en attente de synchro
      </span>
    </div>
  </header>

  <!-- Bottom Telemetry & Actions HUD -->
  <footer class="live-bottom" :class="{ 'live-light': !dark }">
    <div class="floating-row">
      <div class="speed-cluster" aria-label="Vitesse actuelle et limitation">
        <div
          v-if="nav.speedLimitKmh !== null"
          class="speed-limit-sign mono"
          :aria-label="`Limitation ${nav.speedLimitKmh} km/h`"
        >
          {{ nav.speedLimitKmh }}
        </div>
        <div
          class="speed-gauge"
          :class="{
            'is-over':
              nav.speedLimitKmh !== null && nav.currentSpeedKmh > nav.speedLimitKmh + 3,
          }"
        >
          <span class="speed-val mono">{{ nav.currentSpeedKmh }}</span>
          <span class="speed-unit">km/h</span>
        </div>
      </div>

      <Transition name="slide-up">
        <button
          v-if="showRecenter"
          type="button"
          class="recenter-pill"
          @click="emit('recenter')"
        >
          <LocateFixed :size="16" :stroke-width="1.5" />
          <span>Recentrer</span>
        </button>
      </Transition>
    </div>

    <div class="dock">
      <!-- Live recording telemetry strip -->
      <div v-if="isRecordingActive" class="rec-strip">
        <div class="rec-badge" :class="{ paused: live.status === 'paused' }">
          <span class="rec-dot" aria-hidden="true" />
          <span>{{ live.status === 'paused' ? 'En pause' : 'Enregistrement' }}</span>
        </div>
        <span class="rec-metric mono">{{ formattedTimer }}</span>
        <span class="rec-sep">·</span>
        <span class="rec-metric mono">{{ formatDistance(live.distanceMeters) }}</span>
        <span class="rec-sep">·</span>
        <span class="rec-metric mono">{{ live.averageSpeedKmh }} km/h</span>
      </div>

      <!-- Guiding ETA strip -->
      <div v-if="isGuiding" class="guide-strip">
        <div class="guide-stats">
          <span class="guide-val mono">{{ formatDistance(nav.remainingDistanceMeters) }}</span>
          <span class="guide-sep">·</span>
          <span class="guide-val mono">{{ formatDuration(nav.remainingDurationSeconds) }}</span>
          <span class="guide-sep">·</span>
          <span class="guide-eta mono">arr. {{ formatEta(nav.remainingDurationSeconds) }}</span>
        </div>
        <div v-if="nav.isSimulating" class="sim-inline">
          <button
            type="button"
            class="sim-chip"
            :aria-label="nav.isPaused ? 'Reprendre simulation' : 'Pause simulation'"
            @click="emit('toggleSimPause')"
          >
            <Play v-if="nav.isPaused" :size="14" :stroke-width="1.5" />
            <Pause v-else :size="14" :stroke-width="1.5" />
          </button>
          <button
            v-for="sp in speeds"
            :key="sp"
            type="button"
            class="sim-chip mono"
            :class="{ active: nav.simulationSpeed === sp }"
            @click="emit('setSimSpeed', sp)"
          >
            {{ sp }}x
          </button>
        </div>
        <button
          v-else
          type="button"
          class="sim-launch-chip"
          @click="emit('startSim')"
        >
          <Play :size="14" :stroke-width="1.5" />
          Simuler
        </button>
      </div>

      <!-- Primary tactile actions -->
      <div class="actions-row">
        <template v-if="!isRecordingActive">
          <button
            type="button"
            class="dock-btn dock-rec"
            @click="emit('startRecord')"
          >
            <Circle :size="16" :stroke-width="1.5" fill="currentColor" />
            <span>Enregistrer</span>
          </button>
        </template>
        <template v-else>
          <button
            type="button"
            class="dock-btn"
            @click="live.status === 'recording' ? emit('pauseRecord') : emit('resumeRecord')"
          >
            <Pause v-if="live.status === 'recording'" :size="16" :stroke-width="1.5" />
            <Play v-else :size="16" :stroke-width="1.5" />
            <span>{{ live.status === 'recording' ? 'Pause' : 'Reprendre' }}</span>
          </button>
          <button
            type="button"
            class="dock-btn dock-stop"
            @click="emit('stopRecord')"
          >
            <Square :size="16" :stroke-width="1.5" fill="currentColor" />
            <span>Stop</span>
          </button>
        </template>

        <button
          type="button"
          class="dock-btn"
          :class="{ 'dock-accent': isGuiding }"
          @click="emit('openRoute')"
        >
          <Navigation v-if="isGuiding" :size="16" :stroke-width="1.5" />
          <Route v-else :size="16" :stroke-width="1.5" />
          <span>Itinéraire</span>
        </button>

        <button
          type="button"
          class="dock-btn dock-report"
          aria-label="Signaler sur la route"
          @click="emit('openReport')"
        >
          <AlertTriangle :size="16" :stroke-width="1.5" />
          <span>Signaler</span>
        </button>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.live-top {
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

.roam-top-row {
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 8px;
  pointer-events: auto;
}

.roam-icon-btn {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  border-radius: var(--radius-card);
  border: 1px solid var(--nav-border);
  background: var(--nav-card);
  color: var(--nav-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-hud-dark);
  font-size: 13px;
  font-weight: 500;
  transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}

.roam-icon-btn.active {
  background: var(--nav-raised);
  border-color: rgba(79, 179, 132, 0.45);
  color: var(--nav-accent);
}

.live-light .roam-icon-btn {
  background: var(--surface);
  border-color: var(--border);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.live-light .roam-icon-btn.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.search-trigger {
  flex: 1;
  min-width: 0;
  height: 44px;
  padding: 0 12px;
  border-radius: var(--radius-card);
  border: 1px solid var(--nav-border);
  background: var(--nav-card);
  color: var(--nav-text);
  display: flex;
  align-items: center;
  gap: 8px;
  text-align: left;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
}

.live-light .search-trigger {
  background: var(--surface);
  border-color: var(--border);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.search-icon {
  color: var(--nav-accent);
  flex-shrink: 0;
}

.live-light .search-icon {
  color: var(--accent);
}

.search-label {
  font-size: 14px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--nav-secondary);
}

.live-light .search-label {
  color: var(--text-secondary);
}

.compass-needle {
  transition: transform 120ms linear;
}

/* Guiding top stack */
.guiding-stack {
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.maneuver-card {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-radius: var(--radius-panel);
  background: var(--nav-banner);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #f4f7f5;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color 280ms var(--ease), color 280ms var(--ease);
}

.maneuver-card.has-lanes {
  border-radius: var(--radius-panel) var(--radius-panel) 0 0;
  box-shadow: none;
}

.live-light .maneuver-card {
  background: var(--accent);
  border-color: rgba(255, 255, 255, 0.18);
  color: #ffffff;
  box-shadow: var(--shadow-hud-light);
}

.maneuver-icon {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-control);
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
  font-size: 24px;
  font-weight: 600;
  line-height: 1.08;
  color: #ffffff;
}

.maneuver-instruction {
  font-size: 14px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.9);
  line-height: 1.3;
}

.hud-square-btn {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-control);
  border: none;
  background: rgba(255, 255, 255, 0.14);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

@media (hover: hover) and (pointer: fine) {
  .hud-square-btn:hover {
    background: rgba(255, 255, 255, 0.24);
  }
}

.hud-alert {
  pointer-events: auto;
  padding: 8px 16px;
  border-radius: var(--radius-control);
  background: var(--nav-warning);
  color: #12110f;
  font-size: 13px;
  font-weight: 600;
  text-align: center;
}

.tool-strip {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 8px;
}

.tool-spacer {
  flex: 1;
}

.tool-pill {
  height: 36px;
  min-width: 36px;
  padding: 0 12px;
  border-radius: var(--radius-control);
  border: 1px solid var(--nav-border);
  background: var(--nav-card);
  color: var(--nav-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 500;
  box-shadow: var(--shadow-hud-dark);
}

.tool-pill.muted {
  color: var(--nav-muted);
}

.live-light .tool-pill {
  background: var(--surface);
  border-color: var(--border);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.live-light .tool-pill.muted {
  color: var(--text-muted);
}

.status-pills {
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  justify-content: center;
}

.status-pill {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 28px;
  padding: 0 12px;
  border-radius: var(--radius-chip);
  font-size: 12px;
  font-weight: 500;
}

.status-pill.is-offline {
  background: var(--nav-warning);
  color: #12110f;
}

.live-light .status-pill.is-offline {
  background: var(--warning-soft);
  border: 1px solid rgba(154, 99, 17, 0.24);
  color: var(--warning);
}

.status-pill.is-sync {
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  color: var(--nav-secondary);
}

.live-light .status-pill.is-sync {
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text-secondary);
}

/* Bottom HUD */
.live-bottom {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 20;
  padding: 0 12px calc(12px + var(--safe-bottom));
  pointer-events: none;
}

.floating-row {
  max-width: 640px;
  width: 100%;
  margin: 0 auto 12px;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}

.speed-cluster {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.speed-limit-sign {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: #ffffff;
  border: 4px solid var(--nav-speed-sign);
  color: #12110f;
  font-size: 16px;
  font-weight: 600;
  line-height: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-hud-dark);
  flex-shrink: 0;
}

.speed-gauge {
  min-width: 56px;
  height: 48px;
  padding: 0 12px;
  border-radius: var(--radius-card);
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  color: var(--nav-text);
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color 220ms var(--ease), border-color 220ms var(--ease), color 220ms var(--ease);
}

.live-light .speed-gauge {
  background: var(--surface);
  border-color: var(--border);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.speed-gauge.is-over {
  background: var(--nav-speed-over);
  border-color: var(--nav-speed-sign);
  color: #ffffff;
}

.speed-val {
  font-size: 18px;
  font-weight: 600;
  line-height: 1;
}

.speed-unit {
  font-size: 11px;
  font-weight: 400;
  line-height: 1.1;
  opacity: 0.78;
}

.recenter-pill {
  pointer-events: auto;
  min-height: 40px;
  padding: 0 16px;
  border-radius: var(--radius-control);
  border: 1px solid rgba(79, 179, 132, 0.45);
  background: var(--nav-card);
  color: var(--nav-accent);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}

.live-light .recenter-pill {
  background: var(--surface);
  border-color: rgba(31, 92, 67, 0.25);
  color: var(--accent);
  box-shadow: var(--shadow-hud-light);
}

.recenter-pill:active {
  background: var(--nav-raised);
}

.live-light .recenter-pill:active {
  background: var(--surface-raised);
}

@media (hover: hover) and (pointer: fine) {
  .recenter-pill:hover {
    background: var(--nav-raised);
  }
  .live-light .recenter-pill:hover {
    background: var(--surface-raised);
  }
}

.dock {
  pointer-events: auto;
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  padding: 12px;
  border-radius: var(--radius-panel);
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  box-shadow: var(--shadow-hud-dark);
  display: flex;
  flex-direction: column;
  gap: 8px;
  transition: background-color 280ms var(--ease), border-color 280ms var(--ease);
}

.live-light .dock {
  background: var(--surface);
  border-color: var(--border);
  box-shadow: var(--shadow-hud-light);
}

.rec-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: var(--radius-control);
  background: var(--nav-raised);
  border: 1px solid var(--nav-border);
  color: var(--nav-text);
  font-size: 13px;
  font-weight: 500;
}

.live-light .rec-strip {
  background: var(--surface-raised);
  border-color: var(--border);
  color: var(--text);
}

.rec-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 500;
  color: var(--nav-danger);
}

.live-light .rec-badge {
  color: var(--danger);
}

.rec-badge.paused {
  color: var(--nav-warning);
}

.live-light .rec-badge.paused {
  color: var(--warning);
}

.rec-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
  animation: rec-blink 1.4s ease-in-out infinite;
}

.rec-badge.paused .rec-dot {
  animation: none;
}

@keyframes rec-blink {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.3;
  }
}

.rec-sep,
.guide-sep {
  opacity: 0.45;
}

.guide-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px;
  color: var(--nav-text);
  font-size: 13px;
}

.live-light .guide-strip {
  color: var(--text);
}

.guide-stats {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.guide-val {
  font-weight: 500;
}

.guide-eta {
  color: var(--nav-accent);
  font-weight: 500;
}

.live-light .guide-eta {
  color: var(--accent);
}

.sim-inline {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.sim-chip,
.sim-launch-chip {
  height: 28px;
  padding: 0 8px;
  border-radius: var(--radius-chip);
  border: 1px solid var(--nav-border);
  background: var(--nav-raised);
  color: var(--nav-secondary);
  font-size: 12px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.sim-chip.active {
  background: var(--nav-accent);
  border-color: var(--nav-accent);
  color: var(--nav-bg);
}

.live-light .sim-chip,
.live-light .sim-launch-chip {
  border-color: var(--border);
  background: var(--surface-raised);
  color: var(--text-secondary);
}

.live-light .sim-chip.active {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--accent-text);
}

.actions-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.dock-btn {
  flex: 1;
  min-width: 0;
  height: 44px;
  padding: 0 12px;
  border-radius: var(--radius-control);
  border: 1px solid var(--nav-border);
  background: var(--nav-raised);
  color: var(--nav-text);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  white-space: nowrap;
  transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}

.live-light .dock-btn {
  border-color: var(--border);
  background: var(--surface-raised);
  color: var(--text);
}

.dock-btn:active {
  background: var(--nav-active);
}

.live-light .dock-btn:active {
  background: var(--surface-active);
}

@media (hover: hover) and (pointer: fine) {
  .dock-btn:hover {
    background: var(--nav-active);
  }
  .live-light .dock-btn:hover {
    background: var(--surface-active);
  }
}

.dock-rec {
  background: var(--nav-accent);
  border-color: var(--nav-accent);
  color: var(--nav-bg);
}

.live-light .dock-rec {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--accent-text);
}

.dock-stop {
  background: rgba(224, 97, 85, 0.14);
  border-color: rgba(224, 97, 85, 0.3);
  color: var(--nav-danger);
}

.live-light .dock-stop {
  background: var(--danger-soft);
  border-color: rgba(184, 50, 39, 0.22);
  color: var(--danger);
}

.dock-accent {
  background: var(--nav-accent-soft);
  border-color: rgba(79, 179, 132, 0.32);
  color: var(--nav-accent);
}

.live-light .dock-accent {
  background: var(--accent-soft);
  border-color: rgba(31, 92, 67, 0.22);
  color: var(--accent);
}
</style>
